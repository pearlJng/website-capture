"""벤치마크 결과표 + 라벨링셋 생성.

두 가지를 만든다.
  1) 사이트 × 모드 실패율 표. 0주차 수치와 나란히 놓아 회귀를 바로 보이게 한다.
  2) 라벨링셋 — 사람이 정답을 달 섹션 이미지와 판정 페이지(label.html).

(2)가 지금 가장 급한 산출물이다. 0주차 리포트에는 게이트 임계값만 남고
평평비율을 어떤 블록 크기·어떤 블록 분산 기준으로 쟀는지가 유실됐다
(docs/02-implementation-plan.md 공백 A). 임계값을 다시 튜닝하는 게 아니라
지표 정의부터 라벨과 함께 맞춰야 해서, 라벨링셋이 선행 조건이다.

실행:
    PYTHONPATH=src ./.venv/bin/python bench/report.py
    PYTHONPATH=src ./.venv/bin/python bench/report.py --label-size 60
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from wsnap.metrics import measure  # noqa: E402

# 0주차 실측값 (docs/01-week0-benchmark.md). 재현 여부 비교용.
WEEK0 = {
    "apple_airpods": {"native": 0.63, "scroll": 0.03, "prepared": 0.03, "strip": 0.0},
    "linear": {"native": 0.0, "scroll": 0.0, "prepared": 0.0, "strip": 0.0},
    "stripe": {"native": 0.0, "scroll": 0.0, "prepared": 0.0, "strip": 0.0},
    "toss": {"native": 0.98, "scroll": 0.79, "prepared": 0.79, "strip": 0.0},
    "notion": {"native": 0.0, "scroll": 0.0, "prepared": 0.0, "strip": 0.0},
    "studioxlab": {"native": 0.40, "scroll": 0.22, "prepared": 0.22, "strip": 0.0},
    "poscoflow": {"native": 0.58, "scroll": 0.42, "prepared": 0.50, "strip": 0.0},
}
WEEK0_TOTAL = {"native": 0.612, "scroll": 0.374, "prepared": 0.381, "strip": 0.0}

# 0주차의 구간 수. 페이지가 제대로 열리지 않으면 구간이 몇 개 안 잡히고,
# 그 몇 개가 우연히 안 비면 실패율이 0% 로 찍혀 정상처럼 보인다.
# 실제로 1회차 실측에서 poscoflow 가 1구간만 잡히고도 0% 로 표시됐다.
WEEK0_SECTIONS = {
    "apple_airpods": 30, "linear": 12, "stripe": 15,
    "toss": 56, "notion": 4, "studioxlab": 9, "poscoflow": 12,
}
SECTION_SHORTFALL = 0.5  # 0주차 구간 수의 절반에 못 미치면 측정 자체를 못 믿는다
MODES = ("native", "scroll", "prepared", "strip")
REGRESSION_TOLERANCE = 0.05  # 5%p 넘게 나빠지면 회귀로 본다


def table(results: list[dict]) -> str:
    by = {(r["site"], r["mode"]): r for r in results if "error" not in r}
    sites = sorted({r["site"] for r in results})
    head = f"{'사이트':<16}" + "".join(f"{m:>18}" for m in MODES)
    rule = "-" * 88
    lines = [head, rule]

    totals = {m: [0, 0] for m in MODES}
    regressions: list[str] = []
    invalid: list[str] = []
    for site in sites:
        cells = []
        for m in MODES:
            r = by.get((site, m))
            if not r:
                cells.append(f"{'—':>18}")
                continue
            # 구간 수가 0주차보다 크게 모자라면 페이지가 제대로 안 열린 것이다.
            # 이런 측정의 실패율은 의미가 없으므로 숫자를 내지 않는다.
            expected = WEEK0_SECTIONS.get(site)
            if expected and r["sections"] < expected * SECTION_SHORTFALL:
                cells.append(f"{'무효':>13} ")
                d = r.get("diag") or {}
                why = (
                    f"HTTP {d.get('status')} · 본문 {d.get('text_len')}자"
                    f" · 제목 {d.get('title') or '(없음)'!r}"
                    if d else "진단 정보 없음 (이전 형식의 결과 파일)"
                )
                invalid.append(
                    f"{site}/{m}: 구간 {r['sections']}개 (0주차 {expected}개) — {why}")
                if d.get("final_url") and d["final_url"].rstrip("/") not in (
                    "", None):
                    invalid.append(f"    최종 URL: {d['final_url']}")
                continue
            totals[m][0] += r["blank"]
            totals[m][1] += r["sections"]
            base = WEEK0.get(site, {}).get(m)
            now = r["blank_ratio"]
            if base is None:
                cells.append(f"{now:>10.0%} {'(신규)':>6}")
            else:
                delta = now - base
                flag = "!" if delta > REGRESSION_TOLERANCE else " "
                if delta > REGRESSION_TOLERANCE:
                    regressions.append(f"{site}/{m}: 0주차 {base:.0%} → {now:.0%}")
                cells.append(f"{now:>10.0%} {base:>5.0%}{flag}")
        lines.append(f"{site:<16}" + "".join(cells))

    lines.append(rule)
    # 0주차 총계는 7개 사이트를 전부 잰 경우에만 비교 대상이 된다.
    full_run = set(sites) == set(WEEK0)
    cells = []
    for m in MODES:
        blank, total = totals[m]
        now = blank / total if total else 0.0
        base = f"{WEEK0_TOTAL[m]:>5.0%} " if full_run else f"{'—':>5} "
        cells.append(f"{now:>10.1%} {base}")
    lines.append(f"{'합계':<16}" + "".join(cells))
    if not full_run:
        lines.append("(부분 측정 — 0주차 총계와는 비교하지 않는다)")
    lines.append("")
    lines.append("각 칸: 이번 측정 / 0주차 · ! 는 5%p 초과 악화 · 무효 는 페이지가 안 열린 측정")
    if invalid:
        lines.append("")
        lines.append("측정 무효 (실패율을 신뢰할 수 없음):")
        lines += [f"  - {r}" for r in invalid]
    if regressions:
        lines.append("")
        lines.append("회귀:")
        lines += [f"  - {r}" for r in regressions]
    errors = [r for r in results if "error" in r]
    if errors:
        lines.append("")
        lines.append("측정 실패:")
        lines += [f"  - {r['site']}/{r['mode']}: {r['error']}" for r in errors]
    return "\n".join(lines)


def build_label_set(raw_dir: Path, out_dir: Path, size: int) -> list[dict]:
    """라벨링 대상을 고른다.

    무작위로 뽑으면 명백히 정상인 이미지만 잔뜩 걸린다. 지표를 다시 정의하려면
    경계에 있는 이미지가 필요하므로, 분산 순으로 줄을 세운 뒤 균등 간격으로 뽑아
    쉬운 것부터 애매한 것까지 고르게 담는다.
    """
    files = sorted(raw_dir.glob("*.png"))
    if not files:
        raise SystemExit(f"섹션 이미지가 없습니다: {raw_dir} (먼저 bench/run.py 실행)")

    scored = []
    for p in files:
        m = measure(Image.open(p))
        scored.append({"file": p, "variance": m.variance, "flat_ratio": m.flat_ratio})
    scored.sort(key=lambda s: s["variance"])

    step = max(1, len(scored) // size)
    picked = scored[::step][:size]

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()

    items = []
    for i, s in enumerate(picked):
        dest = out_dir / f"{i:03d}__{s['file'].name}"
        shutil.copy2(s["file"], dest)
        items.append({
            "index": i,
            "file": dest.name,
            "source": s["file"].name,
            "variance": round(s["variance"], 2),
            "flat_ratio": round(s["flat_ratio"], 4),
        })
    (out_dir / "items.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    # 데이터를 페이지에 심는다. fetch 를 쓰면 file:// 에서 CORS 로 막혀
    # 라벨링하는 사람이 로컬 서버를 띄워야 한다. 더블클릭으로 열려야 한다.
    embedded = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    (out_dir / "label.html").write_text(
        LABEL_HTML.replace("__ITEMS__", embedded), encoding="utf-8")
    return items


LABEL_HTML = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>섹션 라벨링</title><style>
 body{margin:0;font:15px/1.6 system-ui,sans-serif;background:#101418;color:#e8edf2}
 header{position:sticky;top:0;background:#101418;padding:14px 20px;display:flex;
   gap:18px;align-items:center;flex-wrap:wrap;border-bottom:1px solid #29323a;z-index:5}
 b{font-variant-numeric:tabular-nums}
 button{font:inherit;padding:7px 16px;border:1px solid #3a444d;background:#1a2129;
   color:#e8edf2;cursor:pointer;border-radius:3px}
 button:hover{border-color:#6aa9ff}
 .ok{border-color:#2f7d52} .bad{border-color:#a33}
 main{padding:20px;display:flex;flex-direction:column;gap:10px;align-items:center}
 img{max-width:min(1100px,96vw);border:1px solid #29323a;background:#fff}
 .meta{font-family:ui-monospace,monospace;font-size:12px;color:#8d9aa6}
 .done{color:#5fc08a}
</style></head><body>
<header>
  <b id="pos">0 / 0</b>
  <button class="ok" onclick="mark('pass')">정상 (1)</button>
  <button class="bad" onclick="mark('fail')">실패 (2)</button>
  <button onclick="back()">이전 (←)</button>
  <button onclick="save()">JSON 내려받기</button>
  <span class="meta" id="stat"></span>
</header>
<main><div class="meta" id="meta"></div><img id="img" alt=""></main>
<script>
const items=__ITEMS__;
let i=0, labels={};
try{ labels=JSON.parse(localStorage.getItem('wsnap_labels')||'{}') }catch(e){}
addEventListener('DOMContentLoaded',show);
function show(){ if(!items.length)return;
  const it=items[i]; document.getElementById('img').src=it.file;
  document.getElementById('pos').textContent=(i+1)+' / '+items.length;
  document.getElementById('meta').textContent=
    it.source+'  ·  variance '+it.variance+'  ·  flat '+it.flat_ratio+
    (labels[it.file]?'  ·  '+labels[it.file]:'');
  const n=Object.keys(labels).length;
  const f=Object.values(labels).filter(v=>v==='fail').length;
  document.getElementById('stat').textContent='라벨 '+n+'/'+items.length+' · 실패 '+f+' · 정상 '+(n-f);
}
function mark(v){ if(!items.length)return; labels[items[i].file]=v;
  try{ localStorage.setItem('wsnap_labels',JSON.stringify(labels)) }catch(e){}
  if(i<items.length-1)i++; show(); }
function back(){ if(i>0)i--; show(); }
function save(){ const rows=items.map(it=>({...it,label:labels[it.file]||null}));
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}));
  a.download='labels.json'; a.click(); }
addEventListener('keydown',e=>{ if(e.key==='1')mark('pass'); if(e.key==='2')mark('fail');
  if(e.key==='ArrowLeft')back(); if(e.key==='ArrowRight'&&i<items.length-1){i++;show()} });
</script></body></html>
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="벤치 결과표 + 라벨링셋 생성")
    ap.add_argument("--results", default=str(ROOT / "bench_results.json"), type=Path)
    ap.add_argument("--raw", default=str(ROOT / "dataset/raw"), type=Path)
    ap.add_argument("--label-dir", default=str(ROOT / "dataset/label"), type=Path)
    ap.add_argument("--label-size", type=int, default=60, help="0이면 라벨링셋을 만들지 않는다")
    args = ap.parse_args(argv)

    if Path(args.results).exists():
        payload = json.loads(Path(args.results).read_text(encoding="utf-8"))
        print(table(payload["results"]))
        print(f"\n실패 판정 기준: 화소 분산 < {payload['blank_variance_max']} (0주차와 동일)")
    else:
        print(f"결과 파일이 없습니다: {args.results} — bench/run.py 를 먼저 실행하세요")

    if args.label_size > 0:
        items = build_label_set(Path(args.raw), Path(args.label_dir), args.label_size)
        v = [i["variance"] for i in items]
        print(f"\n라벨링셋 {len(items)}장 → {args.label_dir}")
        print(f"  분산 범위 {min(v):.1f} ~ {max(v):.1f} (경계 구간이 고르게 담기도록 균등 추출)")
        print(f"  판정 페이지: {Path(args.label_dir) / 'label.html'}")
        print("  파일을 더블클릭해 브라우저로 열고 1(정상)/2(실패) 키로 라벨링하세요. 서버 불필요")
    return 0


if __name__ == "__main__":
    sys.exit(main())
