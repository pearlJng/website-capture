"""전체 흐름 오케스트레이션.

기획안의 자동 흐름 그대로:
  다 나타날 때까지 기다리기 → 찍기 → 검사해서 이상하면 다시 찍기 → 합치기
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .browser import open_page
from .capture import capture_strips, install_fixed_rule, trim_overlap
from .config import CaptureConfig
from .dedupe import dhash, find_duplicates
from .gate import Verdict, decide, summarize
from .metrics import measure
from .prepare import freeze_animations, warm_up


@dataclass
class SectionResult:
    index: int
    scroll_y: int
    metrics: dict
    verdict: str
    duplicate_of: int | None = None


def run(url: str, out_dir: Path, cfg: CaptureConfig | None = None) -> dict:
    """URL 하나를 받아 섹션 이미지와 판정 결과(manifest)를 만든다.

    비전 판정(vision.py)과 재캡처(recapture.py)는 2주차 작업이다. 지금은
    게이트가 defer로 넘긴 구간을 manifest에 그대로 표시해 남긴다.
    """
    cfg = cfg or CaptureConfig()
    out_dir.mkdir(parents=True, exist_ok=True)

    with open_page(cfg) as page:
        page.goto(url, wait_until="domcontentloaded")
        if cfg.disable_animations:
            freeze_animations(page)
        prep = warm_up(page, cfg.viewport_height, cfg.prepare_timeout_ms)
        fixed_items = install_fixed_rule(page)
        strips = capture_strips(page, cfg.viewport_height, cfg.max_page_height)

    images: list[Image.Image] = trim_overlap(strips)
    dupes = find_duplicates([dhash(im) for im in images])

    results: list[SectionResult] = []
    for i, im in enumerate(images):
        m = measure(im)
        v = decide(m)
        results.append(
            SectionResult(
                index=i,
                scroll_y=strips[i].scroll_y,
                metrics=m.as_dict(),
                verdict=v.value,
                duplicate_of=dupes.get(i),
            )
        )
        im.save(out_dir / f"section_{i:03d}.png")

    manifest = {
        "url": url,
        "viewport": [cfg.viewport_width, cfg.viewport_height],
        "prepare": prep,
        "fixed_elements": fixed_items,
        "sections": [r.__dict__ for r in results],
        "gate": summarize([Verdict(r.verdict) for r in results]),
        "duplicates": len(dupes),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
