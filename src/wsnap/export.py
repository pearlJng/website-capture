"""출력 변환 (기능 3).

검사가 끝난 섹션 이미지를 촬영 순서 그대로 이어붙이고, 사용자가 고른 형식으로
내보낸다. IMG는 개별 파일 / ZIP / 이어붙인 한 장, PDF는 섹션 하나가 한 페이지.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from PIL import Image

from .config import JPEG_QUALITY, PDF_DPI


def stitch(images: list[Image.Image]) -> Image.Image:
    """세로로 이어붙여 한 장으로 만든다. 폭은 가장 넓은 이미지에 맞춘다."""
    if not images:
        raise ValueError("이어붙일 이미지가 없습니다")
    width = max(im.width for im in images)
    height = sum(im.height for im in images)
    canvas = Image.new("RGB", (width, height), "white")
    y = 0
    for im in images:
        canvas.paste(im.convert("RGB"), (0, y))
        y += im.height
    return canvas


def export_png(images: list[Image.Image], out_dir: Path, stitched: bool = False) -> list[Path]:
    """개별 PNG로 저장. stitched=True면 이어붙인 한 장만 저장한다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if stitched:
        path = out_dir / "snapshot.png"
        stitch(images).save(path, "PNG")
        return [path]
    paths = []
    for i, im in enumerate(images):
        path = out_dir / f"section_{i:03d}.png"
        im.convert("RGB").save(path, "PNG")
        paths.append(path)
    return paths


def export_zip(images: list[Image.Image], zip_path: Path) -> Path:
    """섹션 이미지를 ZIP 한 덩어리로 묶는다."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = zip_path.parent / f".{zip_path.stem}_tmp"
    paths = export_png(images, tmp_dir)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            zf.write(p, p.name)
    for p in paths:
        p.unlink()
    tmp_dir.rmdir()
    return zip_path


def export_pdf(images: list[Image.Image], pdf_path: Path, dpi: int = PDF_DPI) -> Path:
    """섹션 하나를 한 페이지로 넣는다.

    고해상도 이미지를 그대로 넣으면 용량이 커진다. 화질 손실이 눈에 띄지 않는
    선에서 JPEG로 압축해 삽입한다(기술 검토의 '용량 최적화' 항목).
    """
    if not images:
        raise ValueError("PDF로 만들 이미지가 없습니다")
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pages = [im.convert("RGB") for im in images]
    pages[0].save(
        pdf_path,
        "PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=dpi,
        quality=JPEG_QUALITY,
    )
    return pdf_path
