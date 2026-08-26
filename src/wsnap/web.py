"""로컬 웹 UI — URL 하나 넣으면 끝나는 화면.

기획안 4주차 "URL 입력 → 진행률 → 다운로드" 를 구현한다.
표준 라이브러리만 쓴다. 프로토타입을 돌려보는 사람이 추가 설치를 하지 않도록.

실행:
    PYTHONPATH=src ./.venv/bin/python -m wsnap.web
"""

from __future__ import annotations

import json
import threading
import traceback
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image

from .config import CaptureConfig
from .export import export_pdf, export_png, export_zip
from .page import PAGE
from .pipeline import run

FORMATS = {
    "pdf": "PDF (구간 하나가 한 페이지)",
    "stitched": "이어붙인 이미지 한 장",
    "zip": "구간별 이미지 ZIP",
    "png": "구간별 이미지 (폴더)",
}


@dataclass
class Job:
    id: str
    url: str
    use_ai: bool
    out_dir: Path
    stage: str = "queued"
    message: str = "대기 중"
    fraction: float = 0.0
    status: str = "running"  # running | done | error
    error: str = ""
    manifest: dict | None = None
    download: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "id": self.id, "url": self.url, "status": self.status,
                "stage": self.stage, "message": self.message,
                "fraction": round(self.fraction, 3), "error": self.error,
                "manifest": self.manifest, "download": self.download,
                "use_ai": self.use_ai,
            }


class Jobs:
    def __init__(self, root: Path):
        self.root = root
        self._items: dict[str, Job] = {}
        self._lock = threading.Lock()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._items.get(job_id)

    def start(self, url: str, use_ai: bool, cfg: CaptureConfig) -> Job:
        job_id = uuid.uuid4().hex[:12]
        job = Job(id=job_id, url=url, use_ai=use_ai, out_dir=self.root / job_id)
        with self._lock:
            self._items[job_id] = job
        threading.Thread(target=self._work, args=(job, cfg), daemon=True).start()
        return job

    @staticmethod
    def _work(job: Job, cfg: CaptureConfig) -> None:
        def progress(stage: str, message: str, fraction: float) -> None:
            with job.lock:
                job.stage, job.message, job.fraction = stage, message, fraction

        try:
            manifest = run(job.url, job.out_dir, cfg, use_ai=job.use_ai, on_progress=progress)
            with job.lock:
                job.manifest, job.status = manifest, "done"
                job.message, job.fraction = "완료", 1.0
        except Exception as exc:
            with job.lock:
                job.status = "error"
                job.error = f"{type(exc).__name__}: {exc}"[:400]
                job.message = "실패"
            traceback.print_exc()


def build_export(job: Job, fmt: str) -> Path:
    """캡처가 끝난 뒤 사용자가 고른 형식으로 변환한다."""
    files = sorted(job.out_dir.glob("section_*.png"))
    if not files:
        raise RuntimeError("변환할 구간 이미지가 없습니다")
    images = [Image.open(p) for p in files]
    if fmt == "pdf":
        return export_pdf(images, job.out_dir / "snapshot.pdf")
    if fmt == "zip":
        return export_zip(images, job.out_dir / "snapshot.zip")
    if fmt == "stitched":
        return export_png(images, job.out_dir, stitched=True)[0]
    return job.out_dir


class Handler(BaseHTTPRequestHandler):
    jobs: Jobs
    cfg: CaptureConfig

    def log_message(self, fmt: str, *args) -> None:  # 콘솔을 조용하게
        pass

    # --- 응답 헬퍼 -------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    # --- 라우팅 ----------------------------------------------------------
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        query = parse_qs(urlparse(self.path).query)

        if path in ("/", "/index.html"):
            return self._send(200, PAGE.encode(), "text/html; charset=utf-8")

        parts = [p for p in path.split("/") if p]
        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "jobs":
            job = self.jobs.get(parts[2])
            if not job:
                return self._json(404, {"error": "그런 작업이 없습니다"})
            if len(parts) == 3:
                return self._json(200, job.snapshot())
            if len(parts) == 5 and parts[3] == "sections":
                f = job.out_dir / Path(parts[4]).name
                if f.suffix == ".png" and f.exists():
                    return self._send(200, f.read_bytes(), "image/png")
                return self._json(404, {"error": "구간 이미지가 없습니다"})
            if len(parts) == 4 and parts[3] == "download":
                name = Path(query.get("f", [""])[0]).name
                f = job.out_dir / name
                if not name or not f.exists():
                    return self._json(404, {"error": "파일이 없습니다"})
                return self._send(
                    200, f.read_bytes(), "application/octet-stream",
                    {"Content-Disposition": f'attachment; filename="{name}"'})
        self._json(404, {"error": "없는 경로"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"error": "잘못된 요청"})

        path = urlparse(self.path).path
        parts = [p for p in path.split("/") if p]

        if path == "/api/jobs":
            url = (payload.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                return self._json(400, {"error": "http:// 또는 https:// 로 시작하는 주소를 넣어주세요"})
            job = self.jobs.start(url, bool(payload.get("use_ai")), self.cfg)
            return self._json(200, job.snapshot())

        if len(parts) == 4 and parts[0] == "api" and parts[1] == "jobs" and parts[3] == "export":
            job = self.jobs.get(parts[2])
            if not job or job.status != "done":
                return self._json(400, {"error": "아직 캡처가 끝나지 않았습니다"})
            fmt = payload.get("format", "pdf")
            if fmt not in FORMATS:
                return self._json(400, {"error": "지원하지 않는 형식"})
            try:
                made = build_export(job, fmt)
            except Exception as exc:
                return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
            if fmt == "png":
                return self._json(200, {"folder": str(made)})
            with job.lock:
                job.download = made.name
            return self._json(200, {"file": made.name})

        self._json(404, {"error": "없는 경로"})


def serve(host: str = "127.0.0.1", port: int = 8000, cfg: CaptureConfig | None = None,
          root: Path | None = None) -> None:
    Handler.jobs = Jobs(root or Path("out"))
    Handler.cfg = cfg or CaptureConfig()
    Handler.jobs.root.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"웹사이트 스냅샷 — http://{host}:{port} 를 브라우저로 여세요 (Ctrl+C 로 종료)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n종료합니다")
    finally:
        server.server_close()


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="wsnap.web", description="웹사이트 스냅샷 로컬 UI")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--out", default="out", type=Path)
    ap.add_argument("--chromium", default=None, help="Chromium 실행 파일 경로 override")
    ap.add_argument("--proxy", default=None)
    args = ap.parse_args(argv)
    serve(args.host, args.port,
          CaptureConfig(proxy_server=args.proxy, executable_path=args.chromium),
          args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
