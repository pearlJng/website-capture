"""캡처 결과를 그대로 담은 단독 실행 HTML 을 만든다.

프로토타입 화면(web.py)은 서버가 있어야 돌아간다. 이 모듈은 같은 화면에
**실제 캡처 결과를 심어** 서버 없이 열리는 파일 하나로 만든다.
결과를 공유하거나, 브라우저를 띄울 수 없는 곳에서 보여줄 때 쓴다.

실행:
    PYTHONPATH=src python -m wsnap.demo https://example.com -o demo.html
"""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from PIL import Image

from .config import CaptureConfig
from .page import PAGE
from .pipeline import run

THEME_GUARD_FROM = "@media (prefers-color-scheme:dark){:root{"
THEME_GUARD_TO = '@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){'
DARK_TOKENS = """  --warn:#E3A063; --warn-soft:#33251A; --stop:#E07068;
}}"""
DARK_TOKENS_PLUS = """  --warn:#E3A063; --warn-soft:#33251A; --stop:#E07068;
}}
:root[data-theme="dark"]{
  --ground:#0D1211; --card:#161C1A; --sunk:#1E2523; --ink:#E3EAE6; --dim:#8E9C97;
  --line:#28312E; --accent:#54C293; --accent-soft:#17332A;
  --warn:#E3A063; --warn-soft:#33251A; --stop:#E07068;
}"""

BANNER_CSS = """
.demo{background:var(--accent-soft);border:1px solid var(--accent);border-radius:8px;
  padding:14px 17px;font-size:13.5px;line-height:1.65;color:var(--ink)}
.demo b{color:var(--accent)}
.demo code{font:12.5px var(--mono);background:var(--card);padding:2px 6px;border-radius:4px}
"""

BANNER = """
<div class="demo"><b>실제로 찍은 결과입니다.</b>
  아래 <b>스냅샷</b> 버튼을 누르면 실행과 같은 순서로 진행되고, 나오는 구간 이미지는
  이 주소를 실제로 캡처한 것입니다. 다만 이 페이지 안에서는 브라우저를 띄울 수 없어
  새 주소를 찍지는 못합니다 — 진짜 캡처는 <code>python -m wsnap.web</code> 로 돌립니다.</div>
"""


def _embed(path: Path, width: int, quality: int) -> str:
    im = Image.open(path).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _timeline(manifest: dict) -> list:
    """실제 실행 단계를 재생용 타임라인으로 옮긴다."""
    n = len(manifest["sections"])
    fails = sum(1 for s in manifest["sections"] if s["verdict"] == "fail")
    steps = [
        ["open", "브라우저 여는 중", 0.02, 700],
        ["load", "페이지 로드", 0.06, 900],
        ["prepare", "렌더링 대기 — 스크롤로 지연 로딩과 애니메이션을 미리 발화시킵니다",
         0.10, 2600],
        ["capture", f"구간 촬영 — {n}개", 0.30, 3200],
        ["gate", f"검사 — {n}개 구간", 0.62, 900],
    ]
    if manifest.get("ai_used"):
        steps.append(["vision", f"AI 판정 — {manifest['gate']['deferred']}개 구간", 0.68, 1400])
    if fails:
        steps.append(["recapture", f"실패 구간 재촬영 — {fails}개", 0.78, 1200])
    steps += [["export", "출력 변환", 0.88, 700], ["export", "완료", 1.0, 0]]
    return steps


def build_html(manifest: dict, job_dir: Path, width: int = 1000, quality: int = 82) -> str:
    """캡처 결과가 심긴 단독 HTML 을 만든다. 아티팩트로 그대로 올릴 수 있다."""
    data = json.loads(json.dumps(manifest, ensure_ascii=False))
    for section in data["sections"]:
        section["src"] = _embed(job_dir / section["file"], width, quality)

    html = PAGE
    html = html.replace(THEME_GUARD_FROM, THEME_GUARD_TO)
    html = html.replace(DARK_TOKENS, DARK_TOKENS_PLUS)
    html = html.replace(
        '<!doctype html><html lang="ko"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n', "")
    html = html.replace("</head><body>", "").replace("</body></html>", "")
    html = html.replace("a{color:var(--accent)}\n</style>",
                        "a{color:var(--accent)}" + BANNER_CSS + "</style>")
    html = html.replace("</header>\n\n<section class=\"card\">",
                        "</header>\n" + BANNER + "\n<section class=\"card\">")

    script = _DEMO_JS.replace("__MANIFEST__", json.dumps(data, ensure_ascii=False))
    script = script.replace("__TIMELINE__", json.dumps(_timeline(data), ensure_ascii=False))
    return "<title>웹사이트 스냅샷</title>\n" + html[:html.index("<script>")] + script


_DEMO_JS = r"""<script>
const MANIFEST=__MANIFEST__;
const TIMELINE=__TIMELINE__;
const STAGES=[["open","브라우저"],["load","로드"],["prepare","렌더링 대기"],
  ["capture","촬영"],["gate","검사"],["vision","AI 판정"],
  ["recapture","재촬영"],["export","출력"]];

const $=id=>document.getElementById(id);
const show=(el,on)=>el.classList.toggle('hide',!on);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let running=false;

$('go').onclick=start;
$('url').addEventListener('keydown',e=>{ if(e.key==='Enter') start(); });
$('dl').onclick=()=>{ $('dlnote').textContent=
  '이 화면에서는 파일을 내려받을 수 없습니다. 로컬에서 돌리면 고른 형식 그대로 저장됩니다.'; };

async function start(){
  if(running) return;
  running=true; $('go').disabled=true;
  show($('result'),false); show($('progress'),true);
  $('fill').style.width='0'; renderStages('');
  for(const [stage,message,fraction,wait] of TIMELINE){
    $('fill').style.width=Math.round(fraction*100)+'%';
    $('msg').textContent=message; renderStages(stage);
    await sleep(wait);
  }
  finish(); running=false; $('go').disabled=false;
}
function renderStages(current){
  const order=STAGES.map(s=>s[0]); const at=order.indexOf(current);
  $('stages').innerHTML=STAGES.map(([k,name],i)=>{
    const cls=k===current?'stage on':(at>-1&&i<at?'stage done':'stage');
    return '<span class="'+cls+'">'+name+'</span>';
  }).join('');
}
function finish(){
  show($('progress'),false); show($('result'),true);
  const m=MANIFEST, g=m.gate||{};
  const fails=m.sections.filter(s=>s.verdict==='fail').length;
  const retakes=m.sections.filter(s=>s.recaptured).length;
  $('stats').innerHTML=[
    ['구간', m.sections.length, '', '촬영한 화면 수'],
    ['자동 판정', g.auto+' / '+g.total, 'go', '나머지는 AI 위임'],
    ['문제 구간', fails, fails?'hold':'go', retakes+'개 재촬영'],
    ['중복', m.duplicates, m.duplicates?'hold':'go', '같은 장면 반복'],
  ].map(([k,v,cls,n])=>
    '<div class="stat"><div class="k">'+k+'</div><div class="v '+cls+'">'+v+
    '</div><div class="k" style="text-transform:none;letter-spacing:0">'+n+'</div></div>').join('');
  $('count').textContent=m.sections.length+'개';
  $('grid').innerHTML=m.sections.map(s=>{
    const tags=[];
    if(s.verdict==='fail') tags.push('<span class="tag fail">문제</span>');
    if(s.recaptured) tags.push('<span class="tag retake">재촬영</span>');
    if(s.duplicate_of!==null&&s.duplicate_of!==undefined)
      tags.push('<span class="tag dup">중복 '+s.duplicate_of+'</span>');
    if(s.ai&&!s.ai.ok) tags.push('<span class="tag fail">AI: '+s.ai.problem+'</span>');
    return '<figure class="sec" style="margin:0">'+
      '<img loading="lazy" src="'+s.src+'" alt="구간 '+s.index+'">'+
      '<div class="lab"><span>#'+String(s.index).padStart(2,'0')+'</span>'+
      '<span>'+tags.join(' ')+'</span></div></figure>';
  }).join('');
  $('dlnote').textContent = m.ai_used
    ? 'AI 판정을 사용했습니다. 문제로 표시된 구간은 자동으로 다시 찍었습니다.'
    : 'AI 판정 없이 계산 지표만으로 검사했습니다. 임계값은 라벨링으로 보정하기 전 값입니다.';
}
$('url').value=MANIFEST.url;
</script>"""


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="wsnap.demo", description="캡처 결과를 담은 단독 HTML")
    ap.add_argument("url")
    ap.add_argument("-o", "--out", default="demo.html", type=Path)
    ap.add_argument("--work", default="out/demo", type=Path, help="구간 이미지를 둘 폴더")
    ap.add_argument("--width", type=int, default=1000)
    ap.add_argument("--quality", type=int, default=82)
    ap.add_argument("--ai", action="store_true")
    ap.add_argument("--chromium", default=None)
    ap.add_argument("--proxy", default=None)
    args = ap.parse_args(argv)

    cfg = CaptureConfig(proxy_server=args.proxy, executable_path=args.chromium)

    def progress(stage: str, message: str, fraction: float) -> None:
        print(f"  [{fraction:5.0%}] {message}")

    manifest = run(args.url, args.work, cfg, use_ai=args.ai, on_progress=progress)
    html = build_html(manifest, args.work, args.width, args.quality)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")

    fails = sum(1 for s in manifest["sections"] if s["verdict"] == "fail")
    print(f"구간 {len(manifest['sections'])}개 · 문제 {fails}개 · "
          f"중복 {manifest['duplicates']}개")
    print(f"{args.out} ({args.out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
