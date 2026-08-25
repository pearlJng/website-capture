/* 발견 6 — fixed 요소는 "소속 섹션의 스크롤 범위"로 판단한다.
 *
 * 발견 4: fixed를 전부 숨기면 fixed로 만든 콘텐츠 패널까지 사라진다.
 * 발견 5: 크기 기준(뷰포트 절반)으로는 콘텐츠 패널과 따라다니는 오버레이가
 *         구분되지 않는다. 둘 다 전체화면 크기이기 때문이다.
 * 발견 2: position:sticky는 절대 건드리지 않는다. 스크롤 연출의 구동 장치다.
 *
 * 규칙
 *  1) 각 fixed 요소가 속한 섹션의 '문서상 y 범위'를 스크롤 0에서 미리 잰다.
 *  2) 그 범위가 문서 전체를 덮으면(전역 네비·쿠키 배너 등) 오버레이로 보고
 *     첫 스트립에만 남긴다.
 *  3) 아니면 현재 뷰포트가 그 범위와 겹칠 때만 보이게 한다.
 */
(() => {
  const COVERS_DOC = 0.9; // 문서의 90% 이상을 덮으면 오버레이로 본다
  const state = { items: [], docHeight: 0 };

  function sectionRange(el) {
    // 정상 흐름에 있는 가장 가까운 조상의 문서상 범위를 소속 섹션으로 본다.
    let node = el.parentElement;
    while (node && node !== document.body) {
      const pos = getComputedStyle(node).position;
      if (pos !== "fixed" && node.offsetHeight > 0) {
        const r = node.getBoundingClientRect();
        return { top: r.top + window.scrollY, bottom: r.bottom + window.scrollY };
      }
      node = node.parentElement;
    }
    return { top: 0, bottom: state.docHeight }; // 소속 섹션 없음 → 문서 전체
  }

  function measure() {
    window.scrollTo(0, 0);
    state.docHeight = document.documentElement.scrollHeight;
    state.items = [];
    for (const el of document.querySelectorAll("*")) {
      // sticky는 조회조차 하지 않는다.
      if (getComputedStyle(el).position !== "fixed") continue;
      const range = sectionRange(el);
      const covers = (range.bottom - range.top) / state.docHeight >= COVERS_DOC;
      state.items.push({ el, range, covers, original: el.style.visibility });
    }
    return state.items.map((i) => ({
      tag: i.el.tagName.toLowerCase(),
      top: Math.round(i.range.top),
      bottom: Math.round(i.range.bottom),
      overlay: i.covers,
    }));
  }

  function applyAt(scrollY, viewportHeight, stripIndex) {
    const vTop = scrollY;
    const vBottom = scrollY + viewportHeight;
    for (const item of state.items) {
      const visible = item.covers
        ? stripIndex === 0 // 오버레이는 첫 스트립에만
        : item.range.bottom > vTop && item.range.top < vBottom;
      item.el.style.visibility = visible ? item.original || "" : "hidden";
    }
  }

  function restore() {
    for (const item of state.items) item.el.style.visibility = item.original || "";
  }

  window.__wsnap = { measure, applyAt, restore };
})();
