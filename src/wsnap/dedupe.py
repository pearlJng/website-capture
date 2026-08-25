"""중복 스트립 제거 (발견 7).

sticky 스크롤 구간에서는 스크롤이 진행돼도 화면이 거의 바뀌지 않아 같은 장면이
반복 촬영된다. poscoflow는 카운터 애니메이션 때문에 같은 섹션이 `99/985`와
`100/1,000`처럼 숫자만 다르게 두 번 찍혔다. 해시 완전일치로는 걸러지지 않으므로
유사도(해밍거리)로 본다.
"""

from __future__ import annotations

from PIL import Image

from .config import DHASH_SIZE, DUPLICATE_HAMMING_MAX


def dhash(img: Image.Image, size: int = DHASH_SIZE) -> int:
    """가로 인접 화소의 밝기 대소를 비트로 encode. 기본 8x8 → 64비트."""
    gray = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = list(gray.getdata())
    bits = 0
    for row in range(size):
        base = row * (size + 1)
        for col in range(size):
            bits = (bits << 1) | int(px[base + col] > px[base + col + 1])
    return bits


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def find_duplicates(
    hashes: list[int], threshold: int = DUPLICATE_HAMMING_MAX
) -> dict[int, int]:
    """{중복 인덱스: 원본 인덱스}. 직전에 남긴 프레임하고만 비교한다.

    긴 페이지에서 멀리 떨어진 두 섹션이 우연히 닮은 경우를 중복으로 보지 않기
    위해, 전수 비교가 아니라 연속 구간만 본다.
    """
    dupes: dict[int, int] = {}
    anchor = 0
    for i in range(1, len(hashes)):
        if hamming(hashes[anchor], hashes[i]) <= threshold:
            dupes[i] = anchor
        else:
            anchor = i
    return dupes
