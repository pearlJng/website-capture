"""웹 UI 의 화면 한 장. web.py 가 그대로 내보낸다."""

PAGE = r"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>웹사이트 스냅샷</title>
<style>
:root{
  --ground:#F1F3F1; --card:#FFF; --sunk:#E7EAE7; --ink:#14181A; --dim:#5C6763;
  --line:#D2D8D4; --accent:#0F6E4E; --accent-soft:#DCEDE4;
  --warn:#A9531B; --warn-soft:#F6E7DA; --stop:#9E2C22;
  --mono:ui-monospace,SFMono-Regular,Menlo,monospace;
}
@media (prefers-color-scheme:dark){:root{
  --ground:#0D1211; --card:#161C1A; --sunk:#1E2523; --ink:#E3EAE6; --dim:#8E9C97;
  --line:#28312E; --accent:#54C293; --accent-soft:#17332A;
  --warn:#E3A063; --warn-soft:#33251A; --stop:#E07068;
}}
*{box-sizing:border-box}
body{margin:0;background:var(--ground);color:var(--ink);line-height:1.6;
  font:15px/1.6 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif}
.wrap{max-width:940px;margin:0 auto;padding:44px 20px 90px;display:flex;flex-direction:column;gap:26px}
h1{font-size:28px;font-weight:700;letter-spacing:-.02em;margin:0}
.sub{color:var(--dim);font-size:14.5px;margin:6px 0 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:20px}
label{display:block;font-size:12px;font-family:var(--mono);letter-spacing:.08em;
  text-transform:uppercase;color:var(--dim);margin-bottom:7px}
.row{display:flex;gap:10px;flex-wrap:wrap}
input[type=url]{flex:1 1 320px;font:15px var(--mono);padding:11px 13px;border-radius:6px;
  border:1px solid var(--line);background:var(--ground);color:var(--ink)}
input[type=url]:focus{outline:2px solid var(--accent);outline-offset:1px;border-color:transparent}
button{font:600 15px inherit;padding:11px 22px;border-radius:6px;border:1px solid transparent;
  background:var(--accent);color:var(--card);cursor:pointer}
button:hover:not(:disabled){filter:brightness(1.08)}
button:disabled{opacity:.5;cursor:not-allowed}
button.ghost{background:transparent;border-color:var(--line);color:var(--ink)}
.opt{display:flex;align-items:center;gap:8px;margin-top:14px;font-size:13.5px;color:var(--dim)}
.opt input{accent-color:var(--accent);width:16px;height:16px}
.bar{height:6px;background:var(--sunk);border-radius:3px;overflow:hidden;margin:14px 0 10px}
.bar i{display:block;height:100%;background:var(--accent);width:0;transition:width .3s ease}
.stages{display:flex;flex-wrap:wrap;gap:7px;margin-top:12px}
.stage{font:11px var(--mono);letter-spacing:.06em;padding:4px 9px;border-radius:4px;
  background:var(--sunk);color:var(--dim)}
.stage.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
.stage.done{color:var(--accent)}
.msg{font-size:14px;color:var(--dim)}
.stats{display:flex;flex-wrap:wrap;gap:10px}
.stat{flex:1 1 130px;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:13px 15px}
.stat .k{font:10px var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--dim)}
.stat .v{font:600 24px var(--mono);font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.v.go{color:var(--accent)} .v.hold{color:var(--warn)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px}
.sec{border:1px solid var(--line);border-radius:6px;overflow:hidden;background:var(--card);
  display:flex;flex-direction:column}
.sec img{width:100%;display:block;background:#fff;aspect-ratio:16/10;object-fit:cover;object-position:top}
.sec .lab{display:flex;justify-content:space-between;align-items:center;gap:6px;
  padding:7px 9px;font:11px var(--mono);color:var(--dim)}
.tag{font:10px var(--mono);letter-spacing:.05em;padding:2px 6px;border-radius:3px;
  background:var(--sunk);color:var(--dim);white-space:nowrap}
.tag.fail{background:var(--warn-soft);color:var(--stop);font-weight:600}
.tag.retake{background:var(--accent-soft);color:var(--accent)}
.tag.dup{background:var(--sunk)}
select{font:14px inherit;padding:10px 12px;border-radius:6px;border:1px solid var(--line);
  background:var(--ground);color:var(--ink);flex:1 1 240px}
.note{font-size:12.5px;color:var(--dim);border-top:1px solid var(--line);padding-top:12px;margin-top:4px}
.err{background:var(--warn-soft);border:1px solid var(--warn);color:var(--stop);
  border-radius:6px;padding:14px 16px;font-size:14px}
.hide{display:none}
h2{font-size:17px;font-weight:700;margin:0 0 14px}
a{color:var(--accent)}
</style></head><body>
<div class="wrap">
<header>
  <h1>웹사이트 스냅샷</h1>
  <p class="sub">주소를 넣으면 스크롤·인터랙션이 다 반영된 상태로 화면 전체를 찍고,
    원하는 형식으로 내보냅니다.</p>
</header>

<section class="card">
  <label for="url">웹사이트 주소</label>
  <div class="row">
    <input id="url" type="url" placeholder="https://example.com" autocomplete="off">
    <button id="go">스냅샷</button>
  </div>
  <div class="opt">
    <input id="ai" type="checkbox"><label for="ai" style="margin:0;text-transform:none;
      font-family:inherit;font-size:13.5px;letter-spacing:0">AI 판정 사용 — 계산으로 확신하지 못한 구간을 비전 모델이 다시 봅니다 (API 키 필요)</label>
  </div>
</section>

<section id="progress" class="card hide">
  <h2>진행 중</h2>
  <div class="bar"><i id="fill"></i></div>
  <p class="msg" id="msg">시작하는 중</p>
  <div class="stages" id="stages"></div>
</section>

<div id="error" class="err hide"></div>

<section id="result" class="hide" style="display:flex;flex-direction:column;gap:22px">
  <div class="stats" id="stats"></div>
  <div class="card">
    <h2>내보내기</h2>
    <div class="row">
      <select id="fmt">
        <option value="pdf">PDF — 구간 하나가 한 페이지</option>
        <option value="stitched">이어붙인 이미지 한 장</option>
        <option value="zip">구간별 이미지 ZIP</option>
      </select>
      <button id="dl">다운로드</button>
    </div>
    <p class="note" id="dlnote">캡처가 끝난 뒤 형식을 고르고 내려받습니다.</p>
  </div>
  <div>
    <h2>구간 <span id="count" class="tag"></span></h2>
    <div class="grid" id="grid"></div>
  </div>
</section>
</div>

<script>
const STAGES=[["open","브라우저"],["load","로드"],["prepare","렌더링 대기"],
  ["capture","촬영"],["gate","검사"],["vision","AI 판정"],
  ["recapture","재촬영"],["export","출력"]];
let job=null, timer=null;

const $=id=>document.getElementById(id);
const show=(el,on)=>el.classList.toggle('hide',!on);

$('go').onclick=start;
$('url').addEventListener('keydown',e=>{ if(e.key==='Enter') start(); });
$('dl').onclick=download;

async function start(){
  const url=$('url').value.trim();
  if(!url){ $('url').focus(); return; }
  $('go').disabled=true;
  show($('error'),false); show($('result'),false); show($('progress'),true);
  $('grid').innerHTML=''; $('fill').style.width='0';
  renderStages('');
  try{
    const r=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({url,use_ai:$('ai').checked})});
    const d=await r.json();
    if(!r.ok){ fail(d.error||'요청이 거부됐습니다'); return; }
    job=d.id; timer=setInterval(poll,600); poll();
  }catch(e){ fail('서버에 연결하지 못했습니다: '+e.message); }
}

async function poll(){
  if(!job) return;
  try{
    const d=await (await fetch('/api/jobs/'+job)).json();
    $('fill').style.width=Math.round(d.fraction*100)+'%';
    $('msg').textContent=d.message;
    renderStages(d.stage);
    if(d.status==='error'){ clearInterval(timer); fail(d.error); return; }
    if(d.status==='done'){ clearInterval(timer); finish(d); }
  }catch(e){ clearInterval(timer); fail('상태를 읽지 못했습니다: '+e.message); }
}

function renderStages(current){
  const order=STAGES.map(s=>s[0]);
  const at=order.indexOf(current);
  $('stages').innerHTML=STAGES.map(([k,name],i)=>{
    const cls=k===current?'stage on':(at>-1&&i<at?'stage done':'stage');
    return '<span class="'+cls+'">'+name+'</span>';
  }).join('');
}

function fail(message){
  $('go').disabled=false;
  show($('progress'),false);
  $('error').textContent=message;
  show($('error'),true);
}

function finish(d){
  $('go').disabled=false;
  show($('progress'),false); show($('result'),true);
  const m=d.manifest, g=m.gate||{};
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
      '<img loading="lazy" src="/api/jobs/'+job+'/sections/'+s.file+'" alt="구간 '+s.index+'">'+
      '<div class="lab"><span>#'+String(s.index).padStart(2,'0')+'</span>'+
      '<span>'+tags.join(' ')+'</span></div></figure>';
  }).join('');

  $('dlnote').textContent = d.use_ai
    ? 'AI 판정을 사용했습니다. 문제로 표시된 구간은 자동으로 다시 찍었습니다.'
    : 'AI 판정 없이 계산 지표만으로 검사했습니다. 임계값은 라벨링으로 보정하기 전 값입니다.';
}

async function download(){
  if(!job) return;
  $('dl').disabled=true;
  try{
    const r=await fetch('/api/jobs/'+job+'/export',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({format:$('fmt').value})});
    const d=await r.json();
    if(!r.ok){ $('dlnote').textContent='내보내기 실패: '+(d.error||''); return; }
    location.href='/api/jobs/'+job+'/download?f='+encodeURIComponent(d.file);
    $('dlnote').textContent=d.file+' 를 내려받습니다.';
  }catch(e){ $('dlnote').textContent='내보내기 실패: '+e.message; }
  finally{ $('dl').disabled=false; }
}
</script></body></html>
"""
