"""판정 게이트 (기능 2의 분기 단계).

발견 9: 지표를 어떻게 조합해도 정확도 88%가 천장이다. 남은 오류는
"여기에 무엇이 있어야 하는가"를 알아야 풀리는 종류라 계산으로는 안 된다.
게이트는 틀리면 복구가 불가능하므로 확신하는 구간만 자동 판정하고
나머지는 전부 AI로 넘긴다. 라벨링 60장에서 이 규칙의 자동 판정 오류는 0건,
자동 처리 비율은 60%였다.
"""

from __future__ import annotations

from enum import Enum

from .config import (
    FAIL_FLAT_MIN,
    FAIL_VARIANCE_MAX,
    PASS_FLAT_MAX,
    PASS_VARIANCE_MIN,
)
from .metrics import Metrics


class Verdict(str, Enum):
    FAIL = "fail"            # 실패 확정 → 재캡처 대상
    PASS = "pass"            # 정상 확정
    DEFER = "defer_to_ai"    # 확신 없음 → 비전 모델에 위임


def decide(m: Metrics) -> Verdict:
    if m.variance < FAIL_VARIANCE_MAX and m.flat_ratio >= FAIL_FLAT_MIN:
        return Verdict.FAIL
    if m.variance >= PASS_VARIANCE_MIN and m.flat_ratio < PASS_FLAT_MAX:
        return Verdict.PASS
    return Verdict.DEFER


def summarize(verdicts: list[Verdict]) -> dict[str, float | int]:
    """자동 처리 비율을 보고한다. 새 사이트에서 60%보다 낮아질 것으로 본다."""
    n = len(verdicts)
    deferred = sum(1 for v in verdicts if v is Verdict.DEFER)
    return {
        "total": n,
        "auto": n - deferred,
        "deferred": deferred,
        "auto_ratio": round((n - deferred) / n, 4) if n else 0.0,
    }
