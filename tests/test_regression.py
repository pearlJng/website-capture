"""회귀 테스트 — 0주차 발견 1~7이 다시 깨지지 않는지 확인한다.

외부 사이트에 의존하지 않도록 tests/fixture/index.html 로 재현한다.
실행: PYTHONPATH=src ./.venv/bin/python tests/test_regression.py
"""

from __future__ import annotations

import functools
import http.server
import socketserver
import sys
import tempfile
import threading
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "src"))

from wsnap.config import CaptureConfig  # noqa: E402
from wsnap.dedupe import dhash, find_duplicates, hamming  # noqa: E402
from wsnap.gate import Verdict, decide  # noqa: E402
from wsnap.metrics import measure  # noqa: E402
from wsnap.pipeline import run  # noqa: E402

CHROMIUM = "/opt/pw-browsers/chromium-1194/chrome-linux/chrome"

_failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{'  — ' + detail if detail else ''}")
    if not ok:
        _failures.append(name)


class _Server(socketserver.TCPServer):
    allow_reuse_address = True


def serve(directory: Path) -> _Server:
    """빈 포트를 잡는다. 고정 포트는 동시에 돌리는 다른 프로세스와 부딪힌다."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = _Server(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def test_pure_functions() -> None:
    print("순수 함수")
    blank = Image.new("RGB", (900, 900), "white")
    check("완전히 빈 화면은 실패로 확정된다", decide(measure(blank)) is Verdict.FAIL)

    noisy = Image.effect_noise((900, 900), 60).convert("RGB")
    check("정보가 가득한 화면은 정상으로 확정된다", decide(measure(noisy)) is Verdict.PASS)

    # 발견 8 — 흰 여백 + 검은 띠는 분산이 치솟지만 정보는 없다. 자동 판정하면 안 된다.
    from PIL import ImageDraw

    band = Image.new("RGB", (900, 900), "white")
    ImageDraw.Draw(band).rectangle([0, 0, 900, 120], fill="black")
    m = measure(band)
    check(
        "분산이 높아도 평평하면 AI로 넘긴다 (발견 8)",
        decide(m) is Verdict.DEFER,
        f"variance={m.variance:.0f} flat={m.flat_ratio:.2f}",
    )

    # 발견 7 — 숫자만 다른 두 프레임은 완전일치로는 안 걸리고 유사도로만 걸린다.
    a = Image.new("RGB", (400, 200), "white")
    b = a.copy()
    ImageDraw.Draw(a).text((20, 90), "99 / 985", fill="black")
    ImageDraw.Draw(b).text((20, 90), "100 / 1,000", fill="black")
    ha, hb = dhash(a), dhash(b)
    check("숫자만 다른 중복은 완전일치로 안 걸린다 (발견 7)", ha != hb)
    check("유사도로는 걸린다 (발견 7)", hamming(ha, hb) <= 9, f"hamming={hamming(ha, hb)}")


def test_capture() -> None:
    print("픽스처 캡처")
    httpd = serve(ROOT / "fixture")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            cfg = CaptureConfig(executable_path=CHROMIUM)
            m = run(f"http://127.0.0.1:{httpd.server_address[1]}/", out, cfg)

            check("워밍업이 타임아웃 없이 끝난다", not m["prepare"]["timed_out"],
                  f"{m['prepare']['elapsed_ms']}ms")

            fixed = m["fixed_elements"]
            overlays = [f for f in fixed if f["overlay"]]
            scoped = [f for f in fixed if not f["overlay"]]
            check("전역 네비를 오버레이로 분류한다 (발견 5)", len(overlays) == 1)
            check("fixed 콘텐츠 패널은 제 섹션 범위를 갖는다 (발견 4)",
                  len(scoped) == 1 and scoped[0]["bottom"] - scoped[0]["top"] < 3000,
                  f"{scoped[0]['top']}~{scoped[0]['bottom']}" if scoped else "없음")

            files = sorted(out.glob("section_*.png"))
            tops = []
            for p in files:
                im = Image.open(p).convert("L")
                strip = im.crop((0, 0, im.width, 64))
                tops.append(sum(strip.getdata()) / (strip.width * strip.height))
            check("네비는 첫 스트립에만 찍힌다 (발견 5)",
                  tops[0] < 60 and all(t > 200 for t in tops[1:7] + tops[9:]))

            panel_lo, panel_hi = scoped[0]["top"], scoped[0]["bottom"]
            in_range = [
                i for i, s in enumerate(m["sections"])
                if panel_lo <= s["scroll_y"] < panel_hi
            ]
            check("fixed 패널이 제 구간에 실제로 보인다 (발견 4·6)",
                  bool(in_range) and all(tops[i] < 60 for i in in_range),
                  f"구간 {in_range}")

            fails = [s for s in m["sections"] if s["verdict"] == "fail"]
            check("빈 화면으로 찍힌 스트립이 없다 (발견 1·3)", not fails,
                  f"{len(fails)}건")

            covered = m["sections"][-1]["scroll_y"] + cfg.viewport_height
            check("페이지 끝까지 덮는다", covered >= m["prepare"]["page_height"],
                  f"{covered} >= {m['prepare']['page_height']}")
    finally:
        httpd.shutdown()


def test_csp_site() -> None:
    """CSP 가 인라인 주입을 막는 사이트에서도 파이프라인이 열려야 한다.

    실측에서 poscoflow 가 style-src nonce 를 강제해 add_style_tag 가 죽었고,
    prepared·strip 두 모드가 통째로 측정 실패했다. bypass_csp 로 막은 회귀다.
    """
    print("CSP 사이트")
    httpd = serve(ROOT / "fixture")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            cfg = CaptureConfig(executable_path=CHROMIUM)
            url = f"http://127.0.0.1:{httpd.server_address[1]}/csp.html"
            try:
                m = run(url, out, cfg)
                opened = True
                err = ""
            except Exception as exc:
                opened, err, m = False, str(exc)[:120], None
            check("CSP 페이지에서 파이프라인이 죽지 않는다", opened, err)
            if not m:
                return
            fails = [s for s in m["sections"] if s["verdict"] == "fail"]
            check("CSP 페이지에 빈 스트립이 없다", not fails, f"{len(fails)}건")
            check("페이지가 한 구간으로 쪼그라들지 않는다",
                  len(m["sections"]) >= 3, f"{len(m['sections'])}구간")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    test_pure_functions()
    test_capture()
    test_csp_site()
    print()
    if _failures:
        print(f"실패 {len(_failures)}건: {', '.join(_failures)}")
        sys.exit(1)
    print("전부 통과")
