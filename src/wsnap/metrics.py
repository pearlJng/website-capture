"""섹션 이미지의 정보량 지표 (기능 2의 계산 단계).

발견 8: 화소 분산은 정보량이 아니라 대비를 잰다. 배경이 통째로 빠지고
흰 여백과 검은 띠만 남아도 분산은 100을 넘긴다. 정보량을 재려면 화면을
블록으로 나눠 평평한 블록의 비율을 봐야 한다. 두 지표를 함께 낸다.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from .config import FLAT_BLOCK_SIZE, FLAT_BLOCK_VARIANCE_MAX


@dataclass(frozen=True)
class Metrics:
    variance: float      # 전체 화소 분산 (대비)
    flat_ratio: float    # 평평한 블록의 비율 (정보 부재)

    def as_dict(self) -> dict[str, float]:
        return {"variance": round(self.variance, 2), "flat_ratio": round(self.flat_ratio, 4)}


def _variance(values: list[int]) -> float:
    n = len(values)
    if n == 0:
        return 0.0
    mean = sum(values) / n
    return sum((v - mean) ** 2 for v in values) / n


def pixel_variance(img: Image.Image) -> float:
    """그레이스케일 화소 분산. 낮을수록 밋밋하지만, 높다고 정상은 아니다."""
    gray = img.convert("L")
    return _variance(list(gray.getdata()))


def flat_block_ratio(
    img: Image.Image,
    block: int = FLAT_BLOCK_SIZE,
    block_variance_max: float = FLAT_BLOCK_VARIANCE_MAX,
) -> float:
    """이미지를 block×block으로 나눠 '평평한' 블록의 비율을 반환한다.

    분산이 놓치는 실패(카드 썸네일만 검은 빈 박스, 배경만 통째로 소실)를
    잡기 위한 지표. 값이 클수록 화면에 실린 정보가 적다.
    """
    gray = img.convert("L")
    w, h = gray.size
    if w < block or h < block:
        return 1.0 if _variance(list(gray.getdata())) < block_variance_max else 0.0

    total = 0
    flat = 0
    for top in range(0, h - h % block, block):
        for left in range(0, w - w % block, block):
            tile = gray.crop((left, top, left + block, top + block))
            total += 1
            if _variance(list(tile.getdata())) < block_variance_max:
                flat += 1
    return flat / total if total else 0.0


def measure(img: Image.Image) -> Metrics:
    """두 지표를 한 번에 낸다. 게이트(gate.py)의 입력."""
    return Metrics(variance=pixel_variance(img), flat_ratio=flat_block_ratio(img))
