"""비전 모델 판정 (기능 2의 AI 단계).

발견 9 — 계산 지표만으로는 정확도 88% 가 천장이다. 남은 오류는
"여기에 무엇이 있어야 하는가"를 알아야 풀리는 종류라 계산으로는 안 된다.
게이트(gate.py)가 확신하지 못해 넘긴 구간만 여기로 온다.

API 키가 없으면 판정하지 않고 `unavailable` 로 표시한다. 프로토타입이
키 없이도 끝까지 돌아야 하기 때문이다.
"""

from __future__ import annotations

import base64
import io
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from PIL import Image

from .config import VISION_MAX_TOKENS, VISION_MODEL

PROBLEMS = ("none", "blank", "loading", "broken_image", "mid_animation", "other")

_SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "problem": {"type": "string", "enum": list(PROBLEMS)},
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["ok", "problem", "confidence", "reason"],
    "additionalProperties": False,
}

# 발견 9 의 오류 두 종류를 프롬프트에 그대로 반영한다.
# 하나는 의도된 여백을 실패로 보는 것, 하나는 배경이 사라진 화면을 정상으로 보는 것.
_PROMPT = """웹페이지를 스크롤 위치별로 나눠 촬영한 구간 하나입니다.
이 구간이 제대로 촬영됐는지 판정하세요.

실패로 볼 것
- 콘텐츠가 있어야 할 자리가 비어 있다 (텍스트만 남고 이미지 자리가 검은/흰 빈 박스)
- 로딩 스피너나 스켈레톤이 남아 있다
- 이미지가 깨진 아이콘으로 남아 있다
- 배경이나 본문이 통째로 빠져 흰 여백과 띠만 남았다
- 애니메이션이 진행 중이라 요소가 반투명하거나 이동 중이다

실패가 **아닌** 것 — 이걸 실패로 부르는 오류가 흔합니다
- 의도된 여백이 넓은 디자인
- 단색이나 그라디언트만 있는 배경 섹션
- 텍스트 한 줄만 크게 놓인 섹션

confidence 는 0에서 1 사이로, 확신하는 만큼만 주세요."""


@dataclass(frozen=True)
class Judgement:
    ok: bool
    problem: str
    confidence: float
    reason: str

    @property
    def failed(self) -> bool:
        return not self.ok

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "problem": self.problem,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
        }


UNAVAILABLE = Judgement(
    ok=True, problem="none", confidence=0.0,
    reason="API 키가 없어 AI 판정을 건너뛰었습니다",
)


def available() -> bool:
    """키가 있어야 판정할 수 있다. 없으면 파이프라인은 게이트 판정만으로 진행한다."""
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _encode(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=True)
    return base64.standard_b64encode(buf.getvalue()).decode("utf-8")


def judge(img: Image.Image, model: str = VISION_MODEL) -> Judgement:
    """구간 하나를 판정한다."""
    if not available():
        return UNAVAILABLE

    import anthropic  # 키가 없는 환경에서 import 자체를 강요하지 않는다

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=model,
        max_tokens=VISION_MAX_TOKENS,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {
                    "type": "base64", "media_type": "image/png", "data": _encode(img)}},
                {"type": "text", "text": _PROMPT},
            ],
        }],
        output_config={"format": {"type": "json_schema", "schema": _SCHEMA}},
    )
    import json

    text = next(b.text for b in response.content if b.type == "text")
    data = json.loads(text)
    return Judgement(
        ok=bool(data["ok"]),
        problem=str(data["problem"]),
        confidence=float(data["confidence"]),
        reason=str(data["reason"]),
    )


def judge_many(
    images: dict[int, Image.Image],
    model: str = VISION_MODEL,
    workers: int = 4,
) -> dict[int, Judgement]:
    """여러 구간을 동시에 판정한다.

    한 장에 몇 초씩 걸리므로 순차 처리하면 긴 페이지에서 체감이 나쁘다.
    한 장이 실패해도 나머지 판정은 살린다.
    """
    if not images:
        return {}
    if not available():
        return {i: UNAVAILABLE for i in images}

    def one(item: tuple[int, Image.Image]) -> tuple[int, Judgement]:
        idx, img = item
        try:
            return idx, judge(img, model)
        except Exception as exc:
            return idx, Judgement(
                ok=True, problem="none", confidence=0.0,
                reason=f"판정 실패: {type(exc).__name__} {exc}"[:200],
            )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(one, images.items()))
