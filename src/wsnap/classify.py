"""인터랙션 특성으로 사이트를 분류한다.

probe.py 가 잰 지표를 캡처 관점의 유형으로 묶는다. 유형은 "이 사이트를
어떻게 찍어야 하는가"를 가른다 — 0주차부터 우리가 부딪힌 문제들이
그대로 유형이 된다.
"""

from __future__ import annotations

from dataclasses import dataclass

TYPES = {
    "pinned": ("스티키 핀형", "sticky 로 화면을 고정한 채 스크롤 길이만 길게 잡은 구조. "
                          "풀페이지 캡처가 원천적으로 불가능하다 (발견 3)"),
    "canvas": ("캔버스·비디오형", "WebGL 이나 배경 영상이 화면을 채운다. "
                             "프레임 타이밍에 따라 매번 다르게 찍힌다"),
    "overlay": ("고정 오버레이형", "fixed 요소가 화면을 덮는다. 구간마다 겹쳐 찍히거나 "
                              "숨기면 콘텐츠가 사라진다 (발견 4·5·6)"),
    "reveal": ("스크롤 리빌형", "스크롤로 진입해야 요소가 나타난다. "
                            "워밍업 없이 찍으면 백지로 남는다 (발견 1)"),
    "hover": ("호버 의존형", "마우스를 올려야 나오는 요소가 많다. "
                          "자동 캡처가 건드리지 못하는 영역"),
    "static": ("정적 문서형", "스크롤만 하면 다 보인다. 기존 방식으로도 문제가 없다"),
}

ORDER = ["pinned", "canvas", "overlay", "reveal", "hover", "static"]


@dataclass(frozen=True)
class Verdict:
    primary: str
    tags: list[str]
    difficulty: int   # 0~100
    reasons: list[str]

    def as_dict(self) -> dict:
        return {
            "primary": self.primary,
            "primary_label": TYPES[self.primary][0],
            "tags": self.tags,
            "difficulty": self.difficulty,
            "reasons": self.reasons,
        }


def classify(p: dict) -> Verdict:
    """지표에서 유형과 난이도를 뽑는다.

    임계값은 0주차~4회차 실측에서 본 값들을 기준으로 잡았다. 예를 들어 toss 는
    페이지 높이 50,502px 에 콘텐츠 대부분이 sticky 뷰포트에 고정된 구조였다.
    """
    tags: list[str] = []
    reasons: list[str] = []
    score = 0

    # --- 스티키 핀 ---------------------------------------------------------
    if p.get("pinned_ratio", 0) >= 0.15 and p.get("sticky_count", 0) >= 1:
        tags.append("pinned")
        score += 40
        reasons.append(
            f"sticky 컨테이너가 문서의 {p['pinned_ratio']:.0%}를 차지 — 풀페이지 촬영 불가")
    elif p.get("sticky_count", 0) >= 3:
        score += 10
        reasons.append(f"sticky 요소 {p['sticky_count']}개")

    # --- 캔버스·비디오 -----------------------------------------------------
    if p.get("webgl", 0) or p.get("bg_video", 0):
        tags.append("canvas")
        score += 25
        bits = []
        if p.get("webgl"):
            bits.append(f"WebGL 캔버스 {p['webgl']}개")
        if p.get("bg_video"):
            bits.append(f"배경 영상 {p['bg_video']}개")
        reasons.append(" · ".join(bits) + " — 프레임 타이밍에 따라 결과가 달라진다")

    # --- 고정 오버레이 -----------------------------------------------------
    if p.get("fixed_big", 0) >= 1:
        tags.append("overlay")
        score += 20
        reasons.append(
            f"화면 절반을 넘는 fixed 요소 {p['fixed_big']}개 — 소속 섹션 범위로 갈라야 한다")
    elif p.get("fixed_count", 0) >= 3:
        score += 8
        reasons.append(f"fixed 요소 {p['fixed_count']}개")

    # --- 스크롤 리빌 -------------------------------------------------------
    revealed = p.get("revealed", 0)
    if revealed >= 8 or p.get("reveal_ratio", 0) >= 0.3:
        tags.append("reveal")
        score += 18
        reasons.append(f"스크롤로 나타난 요소 {revealed}개 — 워밍업 없이 찍으면 비어 있다")
    elif revealed >= 3:
        score += 6
        reasons.append(f"스크롤로 나타난 요소 {revealed}개")

    # --- 호버 의존 ---------------------------------------------------------
    if p.get("hover_rules", 0) >= 25:
        tags.append("hover")
        score += 10
        reasons.append(f"보임을 바꾸는 :hover 규칙 {p['hover_rules']}개")

    # --- 규모·지연 로딩 ----------------------------------------------------
    if p.get("screens", 0) >= 12:
        score += 8
        reasons.append(f"뷰포트 {p['screens']}배 길이")
    if p.get("images_added", 0) >= 5:
        score += 6
        reasons.append(f"스크롤 중 이미지 {p['images_added']}장 추가 로드")
    if p.get("height_growth", 0) > 2000:
        score += 6
        reasons.append(f"스크롤 중 문서가 {p['height_growth']}px 늘어남")
    if p.get("libs"):
        reasons.append("라이브러리: " + ", ".join(p["libs"]))
        if any(l in p["libs"] for l in ("GSAP", "Lenis", "Locomotive")):
            score += 8

    if not tags:
        tags.append("static")
        reasons.append("고정·리빌·캔버스 신호가 모두 약하다")

    primary = next(t for t in ORDER if t in tags)
    return Verdict(primary=primary, tags=tags, difficulty=min(100, score), reasons=reasons)


def difficulty_band(score: int) -> str:
    if score >= 60:
        return "높음"
    if score >= 30:
        return "중간"
    return "낮음"
