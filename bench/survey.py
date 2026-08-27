"""GDWeb 수상작을 모아 인터랙션 유형으로 분류한다.

목록 페이지에서 수상 사이트 주소를 모으고, 각 사이트를 열어 인터랙션 지표를
재고(probe.py), 유형과 캡처 난이도를 매긴다(classify.py).
가능하면 실제로 두 방식(기존 풀페이지 / 우리 스트립)으로 찍어 실패율까지 붙인다 —
유형별로 "기존 방식이 얼마나 깨지는가"가 이 분류의 쓸모다.

실행:
    PYTHONPATH=src python bench/survey.py --limit 12 --out survey
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urljoin, urlparse

from PIL import Image
from playwright.sync_api import Page

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from wsnap.browser import open_page  # noqa: E402
from wsnap.capture import capture_strips, install_fixed_rule, trim_overlap  # noqa: E402
from wsnap.classify import TYPES, classify, difficulty_band  # noqa: E402
from wsnap.config import CaptureConfig  # noqa: E402
from wsnap.metrics import pixel_variance  # noqa: E402
from wsnap.prepare import freeze_animations, warm_up  # noqa: E402
from wsnap.probe import probe  # noqa: E402

BLANK_VARIANCE_MAX = 10.0  # bench/run.py 와 같은 기준

# 수상 사이트가 아닌 링크들 — 목록·상세 페이지에 늘 섞여 있다
SKIP_HOSTS = (
    "gdweb.co.kr", "facebook.com", "twitter.com", "x.com", "instagram.com",
    "youtube.com", "youtu.be", "linkedin.com", "pinterest.com", "blog.naver.com",
    "naver.me", "kakao.com", "google.com", "adobe.com", "behance.net",
)


def is_candidate(url: str) -> bool:
    try:
        host = urlparse(url).netloc.lower()
    except ValueError:
        return False
    if not host or not url.startswith(("http://", "https://")):
        return False
    return not any(skip in host for skip in SKIP_HOSTS)


def collect(page: Page, list_url: str, limit: int, diag: Path) -> list[dict]:
    """목록 → 상세 → 수상 사이트 주소.

    GDWeb 의 마크업을 모르는 상태로 짜므로, 링크를 전부 덤프해 두고
    패턴이 맞지 않으면 그 덤프를 보고 고칠 수 있게 한다.
    """
    page.goto(list_url, wait_until="load", timeout=60_000)
    page.wait_for_timeout(1500)

    anchors = page.evaluate("""
      [...document.querySelectorAll('a[href]')].map(a => ({
        href: a.href, text: (a.innerText||'').trim().slice(0,60),
        target: a.target || ''
      }))
    """)
    diag.write_text(json.dumps(anchors, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  목록에서 링크 {len(anchors)}개 발견 → {diag.name}")

    # 1) 목록에 외부 링크가 바로 있는 경우
    direct = []
    seen: set[str] = set()
    for a in anchors:
        if is_candidate(a["href"]) and a["href"] not in seen:
            seen.add(a["href"])
            direct.append({"url": a["href"], "title": a["text"], "via": "목록"})

    # 2) 상세 페이지를 거쳐야 하는 경우
    details = []
    for a in anchors:
        h = a["href"]
        if "gdweb.co.kr" in h and ("view" in h.lower() or "str_no=" in h.lower()):
            if h not in seen:
                seen.add(h)
                details.append({"href": h, "text": a["text"]})

    print(f"  외부 링크 {len(direct)}개 · 상세 링크 {len(details)}개")

    sites = list(direct)
    for d in details:
        if len(sites) >= limit:
            break
        try:
            page.goto(d["href"], wait_until="load", timeout=45_000)
            page.wait_for_timeout(700)
            outs = page.evaluate("""
              [...document.querySelectorAll('a[href]')]
                .map(a => ({href:a.href, text:(a.innerText||'').trim().slice(0,60)}))
            """)
            title = page.title().strip()
            for o in outs:
                if is_candidate(o["href"]) and o["href"] not in seen:
                    seen.add(o["href"])
                    sites.append({"url": o["href"], "title": title or d["text"],
                                  "via": "상세"})
                    break
        except Exception as exc:
            print(f"  상세 실패 {d['href'][:60]}: {type(exc).__name__}")
    return sites[:limit]


def _blank_ratio(images: list[Image.Image]) -> tuple[int, int]:
    blank = sum(1 for im in images if pixel_variance(im) < BLANK_VARIANCE_MAX)
    return blank, len(images)


def _slice(img: Image.Image, height: int) -> list[Image.Image]:
    return [img.crop((0, t, img.width, min(t + height, img.height)))
            for t in range(0, img.height, height)]


def inspect(url: str, cfg: CaptureConfig, do_capture: bool) -> dict:
    started = time.monotonic()
    out: dict = {"url": url}
    with open_page(cfg) as page:
        resp = page.goto(url, wait_until="load", timeout=60_000)
        page.wait_for_timeout(800)
        status = resp.status if resp else None
        out["status"] = status
        out["title"] = (page.title() or "")[:120]
        if status and status >= 400:
            raise RuntimeError(f"HTTP {status}")

        out["probe"] = probe(page, cfg.viewport_height)

        if do_capture:
            # 기존 방식 — 로드 직후 풀페이지
            raw = page.screenshot(full_page=True)
            native = _slice(Image.open(io.BytesIO(raw)).convert("RGB"), cfg.strip_height)
            nb, nt = _blank_ratio(native)

            # 우리 방식 — 준비 후 스트립
            freeze_animations(page)
            warm_up(page, cfg.viewport_height, cfg.prepare_timeout_ms)
            install_fixed_rule(page)
            strips = trim_overlap(
                capture_strips(page, cfg.viewport_height, cfg.max_page_height))
            sb, st = _blank_ratio(strips)

            out["capture"] = {
                "native_blank": nb, "native_total": nt,
                "native_ratio": round(nb / nt, 3) if nt else 0.0,
                "strip_blank": sb, "strip_total": st,
                "strip_ratio": round(sb / st, 3) if st else 0.0,
            }
    out["elapsed_s"] = round(time.monotonic() - started, 1)
    return out


def report(rows: list[dict]) -> str:
    ok = [r for r in rows if "verdict" in r]
    lines = ["# 인터랙션 유형 분류", ""]
    lines.append(f"조사한 사이트 {len(rows)}개 · 측정 성공 {len(ok)}개")
    lines.append("")

    groups: dict[str, list[dict]] = {}
    for r in ok:
        groups.setdefault(r["verdict"]["primary"], []).append(r)

    lines.append("## 유형별 요약")
    lines.append("")
    lines.append("| 유형 | 사이트 | 평균 난이도 | 기존 방식 실패율 | 스트립 실패율 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for key, (label, _) in TYPES.items():
        g = groups.get(key, [])
        if not g:
            continue
        diff = sum(r["verdict"]["difficulty"] for r in g) / len(g)
        caps = [r["capture"] for r in g if r.get("capture")]
        nat = (sum(c["native_ratio"] for c in caps) / len(caps)) if caps else None
        strip = (sum(c["strip_ratio"] for c in caps) / len(caps)) if caps else None
        lines.append(
            f"| {label} | {len(g)}개 | {diff:.0f} | "
            f"{f'{nat:.0%}' if nat is not None else '—'} | "
            f"{f'{strip:.0%}' if strip is not None else '—'} |")
    lines.append("")

    for key, (label, why) in TYPES.items():
        g = groups.get(key, [])
        if not g:
            continue
        lines += [f"## {label}", "", why, ""]
        for r in sorted(g, key=lambda x: -x["verdict"]["difficulty"]):
            v, p = r["verdict"], r["probe"]
            c = r.get("capture")
            head = f"### {r.get('title') or urlparse(r['url']).netloc}"
            lines += [head, "", f"`{r['url']}`", ""]
            lines.append(
                f"- 난이도 **{v['difficulty']}** ({difficulty_band(v['difficulty'])}) · "
                f"태그 {', '.join(TYPES[t][0] for t in v['tags'])}")
            lines.append(
                f"- 페이지 {p['doc_height']:,}px (뷰포트 {p['screens']}배) · "
                f"sticky {p['sticky_count']} · fixed {p['fixed_count']}"
                f"(큰 것 {p['fixed_big']}) · 리빌 {p['revealed']}")
            if c:
                lines.append(
                    f"- 기존 방식 **{c['native_ratio']:.0%}** ({c['native_blank']}/{c['native_total']}) → "
                    f"스트립 **{c['strip_ratio']:.0%}** ({c['strip_blank']}/{c['strip_total']})")
            for reason in v["reasons"]:
                lines.append(f"  - {reason}")
            lines.append("")

    failed = [r for r in rows if "error" in r]
    if failed:
        lines += ["## 측정 실패", ""]
        lines += [f"- `{r['url']}` — {r['error']}" for r in failed]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="사이트를 인터랙션 유형으로 분류")
    ap.add_argument("--list-url", required=True, help="수상작 목록 주소")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--out", default="survey", type=Path)
    ap.add_argument("--no-capture", action="store_true", help="실패율 측정을 건너뛴다")
    ap.add_argument("--chromium", default=None)
    ap.add_argument("--proxy", default=None)
    args = ap.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    cfg = CaptureConfig(proxy_server=args.proxy, executable_path=args.chromium)

    print("목록 수집")
    with open_page(cfg) as page:
        sites = collect(page, args.list_url, args.limit, args.out / "anchors.json")
    print(f"  대상 {len(sites)}개")
    for s in sites:
        print(f"    - {s['url']}  ({s['via']})")

    rows: list[dict] = []
    for i, s in enumerate(sites, 1):
        print(f"[{i}/{len(sites)}] {s['url']}")
        try:
            row = inspect(s["url"], cfg, not args.no_capture)
            row["title"] = s.get("title") or row.get("title")
            row["verdict"] = classify(row["probe"]).as_dict()
            v = row["verdict"]
            cap = row.get("capture")
            tail = (f" · 기존 {cap['native_ratio']:.0%} → 스트립 {cap['strip_ratio']:.0%}"
                    if cap else "")
            print(f"    {v['primary_label']} · 난이도 {v['difficulty']}{tail}")
        except Exception as exc:
            row = {"url": s["url"], "title": s.get("title"),
                   "error": f"{type(exc).__name__}: {exc}"[:200]}
            print(f"    실패 — {row['error']}")
            traceback.print_exc(limit=1)
        rows.append(row)

    (args.out / "results.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "report.md").write_text(report(rows), encoding="utf-8")
    print(f"\n{args.out}/results.json · {args.out}/report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
