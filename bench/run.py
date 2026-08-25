"""벤치마크 — 7개 사이트 × 4개 모드를 찍고 구간별 실패율을 잰다.

0주차 실측(docs/01-week0-benchmark.md)을 재현하고, 이후 변경이 회귀를
일으키지 않는지 확인하는 하네스다.

실패(blank) 판정 기준은 **0주차 벤치마크와 동일한 화소 분산 10 미만**을 쓴다.
운영 파이프라인의 게이트(gate.py)와는 일부러 다른 기준이다 — 게이트는
"확신 구간만 자동 판정"하는 보수적 규칙이고, 여기서는 0주차 숫자와 직접
비교할 수 있어야 하기 때문이다. 이 값을 바꾸면 61.2% / 0.0%와 비교가 깨진다.

실행:
    PYTHONPATH=src ./.venv/bin/python bench/run.py
    PYTHONPATH=src ./.venv/bin/python bench/run.py --sites toss,poscoflow
    PYTHONPATH=src ./.venv/bin/python bench/run.py --fixture   # 로컬 픽스처로 하네스 점검
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import http.server
import io
import json
import socketserver
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import yaml
from PIL import Image
from playwright.sync_api import Page

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from wsnap.capture import capture_strips, install_fixed_rule, trim_overlap  # noqa: E402
from wsnap.config import CaptureConfig  # noqa: E402
from wsnap.browser import open_page  # noqa: E402
from wsnap.metrics import pixel_variance  # noqa: E402
from wsnap.prepare import freeze_animations, warm_up  # noqa: E402

BLANK_VARIANCE_MAX = 10.0   # 0주차 벤치마크 기준. 바꾸지 말 것 (위 설명 참조)
MODES = ("native", "scroll", "prepared", "strip")


def slice_strips(img: Image.Image, height: int) -> list[Image.Image]:
    """풀페이지 이미지를 height 단위로 자른다. 마지막 조각은 짧을 수 있다."""
    out = []
    for top in range(0, img.height, height):
        out.append(img.crop((0, top, img.width, min(top + height, img.height))))
    return out


def _full_page(page: Page) -> Image.Image:
    return Image.open(io.BytesIO(page.screenshot(full_page=True))).convert("RGB")


def shoot(page: Page, mode: str, cfg: CaptureConfig) -> list[Image.Image]:
    if mode == "native":
        return slice_strips(_full_page(page), cfg.strip_height)

    if mode == "scroll":
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        page.wait_for_timeout(800)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(400)
        return slice_strips(_full_page(page), cfg.strip_height)

    if mode == "prepared":
        freeze_animations(page)
        warm_up(page, cfg.viewport_height, cfg.prepare_timeout_ms)
        return slice_strips(_full_page(page), cfg.strip_height)

    if mode == "strip":
        freeze_animations(page)
        warm_up(page, cfg.viewport_height, cfg.prepare_timeout_ms)
        install_fixed_rule(page)
        return trim_overlap(capture_strips(page, cfg.viewport_height, cfg.max_page_height))

    raise ValueError(f"알 수 없는 모드: {mode}")


def run_one(name: str, url: str, mode: str, cfg: CaptureConfig, raw_dir: Path) -> dict:
    started = time.monotonic()
    with open_page(cfg) as page:
        resp = page.goto(url, wait_until="load")
        page.wait_for_timeout(500)
        # 페이지가 안 열렸을 때 원인을 추측하지 않도록 응답을 기록해 둔다.
        # 차단 페이지·리다이렉트·에러 페이지는 전부 "구간 1개"로 똑같이 보인다.
        diag = {
            "status": resp.status if resp else None,
            "final_url": page.url[:200],
            "title": (page.title() or "")[:120],
            "text_len": page.evaluate("(document.body && document.body.innerText || '').length"),
        }
        # 404·5xx 는 측정할 페이지가 없다는 뜻이다. 촬영해봐야 에러 페이지 한 장이
        # 나오고, 그 한 장이 안 비면 실패율 0% 로 둔갑한다(발견 11). 여기서 끊는다.
        if diag["status"] and diag["status"] >= 400:
            raise RuntimeError(
                f"HTTP {diag['status']} — {diag['final_url']} (제목 {diag['title']!r}). "
                "URL 이 살아 있는지 확인하세요."
            )
        images = shoot(page, mode, cfg)
        page_height = page.evaluate("document.documentElement.scrollHeight")

    blanks = []
    raw_dir.mkdir(parents=True, exist_ok=True)
    for i, im in enumerate(images):
        v = pixel_variance(im)
        blanks.append(v < BLANK_VARIANCE_MAX)
        im.save(raw_dir / f"{name}__{mode}__{i:03d}.png")

    total = len(images)
    failed = sum(blanks)
    return {
        "site": name,
        "mode": mode,
        "sections": total,
        "blank": failed,
        "blank_ratio": round(failed / total, 4) if total else 0.0,
        "page_height": page_height,
        "elapsed_s": round(time.monotonic() - started, 1),
        "diag": diag,
    }


class _Server(socketserver.TCPServer):
    allow_reuse_address = True


@contextlib.contextmanager
def fixture_server(port: int = 0) -> Iterator[str]:
    """--fixture 용 로컬 서버. 하네스 점검에 외부 네트워크가 필요 없게 한다.

    port=0 이면 빈 포트를 잡는다. 고정 포트는 다른 프로세스와 부딪힌다.
    """
    directory = ROOT / "tests/fixture"
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = _Server(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}/"
    finally:
        httpd.shutdown()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="캡처 방식별 실패율 벤치마크")
    ap.add_argument("--sites", default=None, help="쉼표로 구분한 사이트 이름. 기본은 전부")
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--out", default=str(ROOT / "bench_results.json"), type=Path)
    ap.add_argument("--raw", default=str(ROOT / "dataset/raw"), type=Path)
    ap.add_argument("--proxy", default=None)
    ap.add_argument("--chromium", default=None, help="Chromium 실행 파일 경로 override")
    ap.add_argument("--fixture", action="store_true",
                    help="실사이트 대신 tests/fixture 로 하네스만 점검한다")
    args = ap.parse_args(argv)

    stack = contextlib.ExitStack()
    if args.fixture:
        targets = [{"name": "fixture", "url": stack.enter_context(fixture_server())}]
    else:
        spec = yaml.safe_load((ROOT / "bench/sites.yaml").read_text(encoding="utf-8"))
        targets = spec["sites"]
        if args.sites:
            wanted = {s.strip() for s in args.sites.split(",")}
            targets = [t for t in targets if t["name"] in wanted]

    modes = [m.strip() for m in args.modes.split(",")]
    cfg = CaptureConfig(proxy_server=args.proxy, executable_path=args.chromium)

    rows: list[dict] = []
    with stack:
      for t in targets:
          for mode in modes:
              try:
                  row = run_one(t["name"], t["url"], mode, cfg, Path(args.raw))
              except Exception as exc:  # 한 사이트가 죽어도 나머지는 계속 잰다
                  row = {"site": t["name"], "mode": mode, "error": str(exc)[:200]}
              rows.append(row)
              mark = row.get("error") or (
                  f"{row['blank']}/{row['sections']} ({row['blank_ratio']:.0%}) {row['elapsed_s']}s"
              )
              print(f"  {t['name']:<16} {mode:<9} {mark}")

    payload = {
        "blank_variance_max": BLANK_VARIANCE_MAX,
        "viewport": [cfg.viewport_width, cfg.viewport_height],
        "strip_height": cfg.strip_height,
        "results": rows,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{args.out} 저장 · 구간 이미지 {args.raw}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
