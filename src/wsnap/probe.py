"""사이트의 인터랙션 특성을 측정한다.

캡처 난이도는 "이 사이트가 어떤 방식으로 움직이는가"에서 나온다.
0주차부터 4회차까지 우리를 괴롭힌 것들이 그대로 측정 항목이 된다 —
sticky 스크롤 연출(발견 2·3), fixed 요소(발견 4·5·6), 스크롤 트리거
애니메이션(발견 1), 지연 로딩.

측정은 페이지를 바꾸지 않는다. 캡처 파이프라인과 달리 애니메이션을 멈추거나
fixed 를 숨기지 않는다 — 사이트의 평소 모습을 재야 하기 때문이다.
"""

from __future__ import annotations

from playwright.sync_api import Page

# 페이지 안에서 도는 측정기. 스크롤 전후를 비교해 "움직이는 정도"를 잰다.
PROBE_JS = r"""
(() => {
  const vh = innerHeight, vw = innerWidth;
  const doc = document.documentElement;
  const all = [...document.querySelectorAll('body *')];

  const styleOf = new Map();
  const cs = el => { let s = styleOf.get(el); if (!s) { s = getComputedStyle(el); styleOf.set(el, s); } return s; };

  // --- 고정 계열 ---------------------------------------------------------
  const sticky = [], fixed = [];
  for (const el of all) {
    const p = cs(el).position;
    if (p === 'sticky') sticky.push(el);
    else if (p === 'fixed') fixed.push(el);
  }
  const docH = doc.scrollHeight;

  // sticky 가 붙어 있는 조상 컨테이너의 높이 합 = 화면이 고정된 채 흘러가는 스크롤 길이
  let pinnedLength = 0;
  for (const el of sticky) {
    const parent = el.parentElement;
    if (!parent) continue;
    const h = parent.getBoundingClientRect().height;
    if (h > vh * 1.2) pinnedLength += h;   // 뷰포트보다 한참 긴 컨테이너만
  }

  const bigFixed = fixed.filter(el => {
    const r = el.getBoundingClientRect();
    return r.height > vh * 0.5 && r.width > vw * 0.5;
  });

  // --- 미디어 ------------------------------------------------------------
  const videos = [...document.querySelectorAll('video')];
  const canvases = [...document.querySelectorAll('canvas')];
  let webgl = 0;
  for (const c of canvases) {
    try { if (c.getContext('webgl2') || c.getContext('webgl')) webgl++; } catch (e) {}
  }
  const bgVideo = videos.filter(v => {
    const r = v.getBoundingClientRect();
    return r.width > vw * 0.7 && r.height > vh * 0.5;
  }).length;

  // --- 애니메이션 --------------------------------------------------------
  let cssAnim = 0, cssTrans = 0, hoverRules = 0;
  for (const el of all) {
    const s = cs(el);
    if (s.animationName && s.animationName !== 'none') cssAnim++;
    if (s.transitionDuration && s.transitionDuration !== '0s') cssTrans++;
  }
  for (const sheet of document.styleSheets) {
    let rules; try { rules = sheet.cssRules } catch (e) { continue }
    if (!rules) continue;
    for (const r of rules) {
      if (!r.selectorText || !r.selectorText.includes(':hover')) continue;
      const t = (r.style && r.style.cssText) || '';
      if (/opacity|visibility|display|transform|height|max-height/.test(t)) hoverRules++;
    }
  }
  const wapi = (document.getAnimations ? document.getAnimations().length : 0);

  // --- 라이브러리 --------------------------------------------------------
  const libs = [];
  const has = k => { try { return typeof window[k] !== 'undefined' } catch (e) { return false } };
  if (has('gsap') || has('ScrollTrigger') || has('TweenMax')) libs.push('GSAP');
  if (has('Lenis') || has('lenis')) libs.push('Lenis');
  if (has('LocomotiveScroll')) libs.push('Locomotive');
  if (has('Swiper')) libs.push('Swiper');
  if (has('THREE')) libs.push('three.js');
  if (has('barba')) libs.push('Barba');
  if (document.querySelector('[data-framer-name],[data-projection-id]')) libs.push('Framer');
  if (document.querySelector('[data-scroll],[data-scroll-container]')) libs.push('scroll-attr');
  if (document.querySelector('[data-aos]')) libs.push('AOS');

  // --- 지연 로딩 ---------------------------------------------------------
  const imgs = [...document.images];
  const lazy = imgs.filter(i => i.loading === 'lazy').length;
  const notLoaded = imgs.filter(i => !i.complete || i.naturalWidth === 0).length;

  return {
    doc_height: docH,
    viewport: [vw, vh],
    screens: +(docH / vh).toFixed(1),
    sticky_count: sticky.length,
    pinned_length: Math.round(pinnedLength),
    pinned_ratio: +(pinnedLength / Math.max(docH, 1)).toFixed(3),
    fixed_count: fixed.length,
    fixed_big: bigFixed.length,
    videos: videos.length,
    bg_video: bgVideo,
    canvases: canvases.length,
    webgl: webgl,
    css_anim: cssAnim,
    css_transition: cssTrans,
    hover_rules: hoverRules,
    running_animations: wapi,
    libs: libs,
    images: imgs.length,
    lazy_images: lazy,
    images_not_loaded: notLoaded,
  };
})()
"""

# 스크롤로 무엇이 새로 나타나는지 — 발견 1(스크롤 트리거) 의 측정판
REVEAL_BEFORE_JS = r"""
(() => {
  window.__probe = { hidden: new Set() };
  for (const el of document.querySelectorAll('body *')) {
    const s = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) continue;
    if (+s.opacity < 0.2 || s.visibility === 'hidden' ||
        (s.transform && s.transform !== 'none' && /matrix/.test(s.transform))) {
      window.__probe.hidden.add(el);
    }
  }
  return window.__probe.hidden.size;
})()
"""

REVEAL_AFTER_JS = r"""
(() => {
  let revealed = 0;
  for (const el of window.__probe.hidden) {
    if (!el.isConnected) continue;
    const s = getComputedStyle(el);
    if (+s.opacity >= 0.9 && s.visibility !== 'hidden') revealed++;
  }
  return {revealed, watched: window.__probe.hidden.size};
})()
"""


def probe(page: Page, viewport_height: int) -> dict:
    """페이지를 한 바퀴 훑으며 인터랙션 지표를 모은다."""
    before_hidden = page.evaluate(REVEAL_BEFORE_JS)
    height_before = page.evaluate("document.documentElement.scrollHeight")
    images_before = page.evaluate("document.images.length")

    y = 0
    while y < min(height_before, 40_000):
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(220)
        y += viewport_height
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(350)

    reveal = page.evaluate(REVEAL_AFTER_JS)
    data = page.evaluate(PROBE_JS)
    data["revealed"] = reveal["revealed"]
    data["hidden_before"] = reveal["watched"]
    data["reveal_ratio"] = round(
        reveal["revealed"] / reveal["watched"], 3) if reveal["watched"] else 0.0
    data["height_growth"] = page.evaluate(
        "document.documentElement.scrollHeight") - height_before
    data["images_added"] = page.evaluate("document.images.length") - images_before
    return data
