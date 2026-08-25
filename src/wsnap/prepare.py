"""완전 렌더링 대기 (기능 1).

기획안의 "다 그려질 때까지 기다린 뒤 찍는다"를 구현한다. 0주차에서 기존
솔루션의 실패 원인 대부분이 "다 그려지기 전에 찍는 것"으로 확인됐다.

주의: 애니메이션 정지(발견 1)는 유지하되, position:sticky는 어떤 방식으로도
해제하지 않는다(발견 2).
"""

from __future__ import annotations

import time

from playwright.sync_api import Page

from .config import PREPARE_TIMEOUT_MS, SCROLL_SETTLE_MS

_KILL_ANIMATION_CSS = """
*, *::before, *::after {
  animation-duration: 0s !important;
  animation-delay: 0s !important;
  transition-duration: 0s !important;
  transition-delay: 0s !important;
}
"""


def warm_up(page: Page, viewport_height: int, timeout_ms: int = PREPARE_TIMEOUT_MS) -> dict:
    """맨 위부터 맨 아래까지 훑어 지연 로딩·스크롤 트리거를 미리 발화시킨다.

    반환값은 준비 결과 요약. 기획안의 "이제 찍어도 됩니다" 신호에 해당한다.
    타임아웃(10~15초)을 넘기면 완료를 기다리지 않고 그대로 넘어간다.
    """
    started = time.monotonic()
    deadline = started + timeout_ms / 1000

    page.evaluate("document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading='eager')")

    height = page.evaluate("document.documentElement.scrollHeight")
    y = 0
    passes = 0
    while y < height and time.monotonic() < deadline:
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(SCROLL_SETTLE_MS)
        passes += 1
        y += viewport_height
        height = page.evaluate("document.documentElement.scrollHeight")  # 무한 스크롤 대응

    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(SCROLL_SETTLE_MS)

    timed_out = time.monotonic() >= deadline
    try:
        page.wait_for_load_state("networkidle", timeout=max(500, int(deadline - time.monotonic()) * 1000))
    except Exception:
        timed_out = True

    return {
        "ready": True,           # 타임아웃이어도 촬영은 진행한다(안전장치)
        "timed_out": timed_out,
        "passes": passes,
        "page_height": page.evaluate("document.documentElement.scrollHeight"),
        "elapsed_ms": int((time.monotonic() - started) * 1000),
    }


def freeze_animations(page: Page) -> None:
    """발견 1 — 무해함이 실측으로 확인된 조치. sticky는 건드리지 않는다."""
    page.add_style_tag(content=_KILL_ANIMATION_CSS)
    page.evaluate(
        "document.getAnimations && document.getAnimations().forEach(a => { try { a.finish() } catch (e) {} })"
    )
