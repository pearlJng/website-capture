"""스트립 촬영 (기능 1).

발견 3 — 풀페이지 캡처는 sticky 스크롤 사이트에서 원천적으로 불가능하다.
브라우저의 풀페이지 기능을 쓰지 않고, 스크롤 위치마다 뷰포트를 찍어 이어붙인다.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page

from .config import MAX_PAGE_HEIGHT, SCROLL_SETTLE_MS

_RULE_JS = (Path(__file__).parent / "fixed_rule.js").read_text(encoding="utf-8")


@dataclass
class Strip:
    index: int
    scroll_y: int
    height: int
    image: Image.Image = field(repr=False)


def install_fixed_rule(page: Page) -> list[dict]:
    """발견 6 규칙을 페이지에 주입하고 fixed 요소의 소속 섹션 범위를 잰다."""
    page.evaluate(_RULE_JS)
    return page.evaluate("window.__wsnap.measure()")


def capture_strips(page: Page, viewport_height: int, max_height: int = MAX_PAGE_HEIGHT) -> list[Strip]:
    """맨 위부터 뷰포트 단위로 스크롤하며 촬영한다.

    마지막 스트립은 페이지 끝에 맞춰 스크롤되므로 앞 스트립과 겹칠 수 있다.
    겹침 구간은 dedupe가 아니라 실제 스크롤 위치(scroll_y)로 잘라 병합한다.
    """
    page_height = min(page.evaluate("document.documentElement.scrollHeight"), max_height)
    strips: list[Strip] = []
    index = 0
    y = 0
    while y < page_height:
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(SCROLL_SETTLE_MS)
        actual_y = page.evaluate("Math.round(window.scrollY)")
        page.evaluate(
            f"window.__wsnap.applyAt({actual_y}, {viewport_height}, {index})"
        )
        page.wait_for_timeout(60)
        raw = page.screenshot(type="png")
        strips.append(
            Strip(
                index=index,
                scroll_y=actual_y,
                height=viewport_height,
                image=Image.open(io.BytesIO(raw)).convert("RGB"),
            )
        )
        index += 1
        y += viewport_height

        # 스크롤이 더 나아가지 않으면 바닥이거나 스크롤이 잠긴 것이다.
        # 같은 화면을 계속 찍지 않도록 여기서 멈춘다.
        if len(strips) >= 2 and strips[-1].scroll_y <= strips[-2].scroll_y:
            break
    page.evaluate("window.__wsnap.restore()")
    return strips


def trim_overlap(strips: list[Strip]) -> list[Image.Image]:
    """마지막 스트립의 중복 구간을 실제 스크롤 위치 기준으로 잘라낸다.

    Lenis·Locomotive 같은 부드러운 스크롤 라이브러리는 window.scrollTo 를 가로채
    scrollY 가 요청한 값과 다르게, 때로는 뒤로 잡히기도 한다. 그러면 겹침이
    이미지 높이보다 커져 잘라낼 것이 없어진다 — 자르기 전에 범위를 가둔다.
    """
    out: list[Image.Image] = []
    for i, s in enumerate(strips):
        if i == 0:
            out.append(s.image)
            continue
        expected = strips[i - 1].scroll_y + strips[i - 1].height
        overlap = max(0, min(expected - s.scroll_y, s.image.height))
        if overlap == 0:
            out.append(s.image)
        elif overlap >= s.image.height:
            # 스크롤이 나아가지 않았다. 잘라낼 것이 없으므로 원본을 그대로 둔다 —
            # 실제로 같은 장면이면 중복 제거(dedupe)가 잡는다.
            out.append(s.image)
        else:
            out.append(s.image.crop((0, overlap, s.image.width, s.image.height)))
    return out
