"""wsnap CLI — URL 하나로 캡처하고 IMG/PDF로 내보낸다."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image

from .config import CaptureConfig
from .export import export_pdf, export_png, export_zip
from .pipeline import run


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="wsnap", description="웹사이트 스냅샷")
    ap.add_argument("url")
    ap.add_argument("-o", "--out", default="out", type=Path, help="출력 폴더")
    ap.add_argument(
        "-f", "--format", default="pdf", choices=["pdf", "png", "zip", "stitched"]
    )
    ap.add_argument("--ai", action="store_true",
                    help="확신하지 못한 구간을 비전 모델이 다시 본다 (API 키 필요)")
    ap.add_argument("--proxy", default=None, help="프록시가 필요한 환경에서만 지정")
    ap.add_argument("--chromium", default=None, help="Chromium 실행 파일 경로 override")
    args = ap.parse_args(argv)

    cfg = CaptureConfig(proxy_server=args.proxy, executable_path=args.chromium)

    def progress(stage: str, message: str, fraction: float) -> None:
        print(f"  [{fraction:5.0%}] {message}")

    manifest = run(args.url, args.out, cfg, use_ai=args.ai, on_progress=progress)

    files = sorted(args.out.glob("section_*.png"))
    images = [Image.open(p) for p in files]
    if args.format == "pdf":
        made = export_pdf(images, args.out / "snapshot.pdf")
    elif args.format == "zip":
        made = export_zip(images, args.out / "snapshot.zip")
    elif args.format == "stitched":
        made = export_png(images, args.out, stitched=True)[0]
    else:
        made = args.out

    g = manifest["gate"]
    fails = sum(1 for s in manifest["sections"] if s["verdict"] == "fail")
    retakes = sum(1 for s in manifest["sections"] if s["recaptured"])
    print(f"구간 {g['total']}개 · 자동 판정 {g['auto']}개 · AI 위임 {g['deferred']}개")
    print(f"문제 {fails}개 (재촬영 {retakes}개) · 중복 {manifest['duplicates']}개")
    print(f"출력 {made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
