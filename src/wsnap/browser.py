"""브라우저 기동. 프록시·바이너리 경로가 필요한 환경을 위해 한 곳에 모은다."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator

from playwright.sync_api import Page, sync_playwright

from .config import CaptureConfig


@contextlib.contextmanager
def open_page(cfg: CaptureConfig) -> Iterator[Page]:
    with sync_playwright() as p:
        launch: dict = {"args": ["--hide-scrollbars", *cfg.extra_args]}
        if cfg.executable_path:
            launch["executable_path"] = cfg.executable_path
        if cfg.proxy_server:
            launch["proxy"] = {"server": cfg.proxy_server}
        browser = p.chromium.launch(**launch)
        try:
            context = browser.new_context(
                viewport={"width": cfg.viewport_width, "height": cfg.viewport_height},
                device_scale_factor=1,
                # poscoflow 처럼 style-src 에 nonce 를 강제하는 사이트에서는
                # 애니메이션 정지 CSS 주입이 CSP 에 막혀 파이프라인 전체가 죽는다.
                # 우리는 페이지를 촬영만 하므로 CSP 를 끄고 연다.
                bypass_csp=True,
            )
            page = context.new_page()
            yield page
            context.close()
        finally:
            browser.close()
