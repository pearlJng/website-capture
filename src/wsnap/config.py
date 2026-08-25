"""0주차 실측으로 확정된 상수. 값을 바꾸려면 벤치마크 재측정이 선행되어야 한다.

출처: docs/01-week0-benchmark.md
"""

from dataclasses import dataclass, field

# --- 촬영 (기능 1) ---------------------------------------------------------
VIEWPORT_WIDTH = 1440
VIEWPORT_HEIGHT = 900
STRIP_HEIGHT = 900          # 스트립 1장의 높이 = 뷰포트 높이
SCROLL_SETTLE_MS = 400      # 스크롤 이동 후 렌더 안정화 대기
PREPARE_TIMEOUT_MS = 12_000 # 기획안의 "10~15초 안전장치". 초과 시 그대로 촬영 단계로 진행
MAX_PAGE_HEIGHT = 120_000   # 무한 스크롤 방어. toss가 50,502px이므로 2배 이상 여유

# 발견 1: 무해함이 실측으로 확인됨. 유지한다.
DISABLE_ANIMATIONS = True

# 발견 2: sticky는 스크롤 연출을 구동하는 메커니즘 그 자체다.
# 어떤 경우에도 position:sticky를 해제하지 않는다.
NEVER_TOUCH_STICKY = True

# --- 판정 게이트 (기능 2) --------------------------------------------------
# 발견 8~9: 계산 지표만으로는 정확도 88%가 천장. 확신 구간만 자동 판정하고
# 나머지는 전부 AI로 넘긴다. 아래 임계값은 라벨링 60장 기준이며,
# 2주차에 별도 검증셋으로 재측정한다(같은 데이터로 잰 값이라 낙관적임).
FAIL_VARIANCE_MAX = 5.0     # 분산 < 5  그리고
FAIL_FLAT_MIN = 0.50        # 평평비율 >= 0.50  이면 실패 확정
PASS_VARIANCE_MIN = 15.0    # 분산 >= 15 그리고
PASS_FLAT_MAX = 0.60        # 평평비율 < 0.60  이면 정상 확정
# 그 외 전부 AI 위임

FLAT_BLOCK_SIZE = 32        # 평평비율 계산 시 블록 한 변(px)
FLAT_BLOCK_VARIANCE_MAX = 2.0  # 이 값 미만인 블록을 "평평하다"고 본다

# --- 중복 제거 (발견 7) ----------------------------------------------------
# 해시 완전일치로는 카운터 애니메이션이 만든 중복(99/985 vs 100/1,000)이 안 걸린다.
# 유사도(해밍거리) 9 이하에서 실제 중복 2건이 잡히고 linear 오탐은 0이었다.
# 임계값 확정은 2주차 라벨링 과제.
DHASH_SIZE = 8              # 8x8 → 64비트 해시
DUPLICATE_HAMMING_MAX = 9

# --- AI 판정 (기능 2) ------------------------------------------------------
VISION_MODEL = "claude-opus-5"
VISION_MAX_TOKENS = 1024

# --- 출력 (기능 3) ---------------------------------------------------------
PDF_DPI = 144
JPEG_QUALITY = 88


@dataclass
class CaptureConfig:
    """실행 단위 설정. 기본값은 위 상수를 따른다."""

    viewport_width: int = VIEWPORT_WIDTH
    viewport_height: int = VIEWPORT_HEIGHT
    strip_height: int = STRIP_HEIGHT
    prepare_timeout_ms: int = PREPARE_TIMEOUT_MS
    max_page_height: int = MAX_PAGE_HEIGHT
    disable_animations: bool = DISABLE_ANIMATIONS
    # 이 세션 환경처럼 프록시를 거쳐야 하는 경우에만 지정
    proxy_server: str | None = None
    executable_path: str | None = None
    extra_args: list[str] = field(default_factory=list)
