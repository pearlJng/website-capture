"""실패 구간만 다시 찍는다 (기능 2의 재캡처 단계).

기획안: "이상한 섹션만 그 부분만 다시 찍고, 전체를 캡쳐하지는 않음."

재촬영이 첫 촬영과 달라야 의미가 있다. 같은 조건으로 다시 찍으면 같은 결과가
나온다. 그래서 두 가지를 바꾼다 — 해당 구간으로 스크롤한 뒤 **더 오래 기다리고**,
그 구간에 남아 있는 애니메이션을 한 번 더 끝낸다.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image
from playwright.sync_api import Page

from .capture import Strip
from .metrics import Metrics, measure

RESETTLE_MS = 1_200  # 첫 촬영(SCROLL_SETTLE_MS=400)보다 세 배 더 기다린다


@dataclass
class Retake:
    index: int
    before: Metrics
    after: Metrics
    improved: bool


def _finish_animations(page: Page) -> None:
    page.evaluate(
        "document.getAnimations && document.getAnimations()"
        ".forEach(a => { try { a.finish() } catch (e) {} })"
    )


def recapture(
    page: Page,
    strips: list[Strip],
    images: list[Image.Image],
    failed: list[int],
    viewport_height: int,
) -> list[Retake]:
    """failed 구간을 다시 찍어 더 나아졌을 때만 images 를 교체한다.

    되레 나빠진 재촬영으로 원본을 덮지 않도록, 평평비율이 줄어든 경우에만 받아들인다.
    """
    retakes: list[Retake] = []
    for idx in failed:
        if not (0 <= idx < len(strips)):
            continue
        strip = strips[idx]
        before = measure(images[idx])

        page.evaluate(f"window.scrollTo(0, {strip.scroll_y})")
        page.wait_for_timeout(RESETTLE_MS)
        _finish_animations(page)
        page.evaluate(
            f"window.__wsnap.applyAt({strip.scroll_y}, {viewport_height}, {idx})")
        page.wait_for_timeout(120)

        shot = Image.open(io.BytesIO(page.screenshot(type="png"))).convert("RGB")
        if shot.height != images[idx].height:  # 겹침이 잘려 있던 구간
            shot = shot.crop((0, shot.height - images[idx].height, shot.width, shot.height))

        after = measure(shot)
        improved = after.flat_ratio < before.flat_ratio
        if improved:
            images[idx] = shot
        retakes.append(Retake(index=idx, before=before, after=after, improved=improved))
    return retakes
