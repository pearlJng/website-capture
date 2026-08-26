"""전체 흐름 오케스트레이션.

기획안의 자동 흐름 그대로:
  다 나타날 때까지 기다리기 → 찍기 → 검사해서 이상하면 다시 찍기 → 합치기

재촬영이 필요하므로 검사가 끝날 때까지 브라우저를 열어 둔다. AI 판정은 한 장에
몇 초씩 걸려 동시에 돌린다.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image

from . import vision
from .browser import open_page
from .capture import capture_strips, install_fixed_rule, trim_overlap
from .config import CaptureConfig
from .dedupe import dhash, find_duplicates
from .gate import Verdict, decide, summarize
from .metrics import measure
from .prepare import freeze_animations, warm_up
from .recapture import recapture

Progress = Callable[[str, str, float], None]
"""(단계 키, 사람이 읽을 메시지, 0~1 진행률)"""

STAGES = (
    ("open", "브라우저 여는 중"),
    ("load", "페이지 로드"),
    ("prepare", "렌더링 대기"),
    ("capture", "구간 촬영"),
    ("gate", "검사"),
    ("vision", "AI 판정"),
    ("recapture", "실패 구간 재촬영"),
    ("export", "출력 변환"),
)


@dataclass
class Section:
    index: int
    scroll_y: int
    file: str
    metrics: dict
    verdict: str
    decided_by: str
    duplicate_of: int | None = None
    recaptured: bool = False
    ai: dict | None = None


@dataclass
class Result:
    url: str
    viewport: list[int]
    prepare: dict = field(default_factory=dict)
    fixed_elements: list = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    gate: dict = field(default_factory=dict)
    duplicates: int = 0
    ai_used: bool = False

    def as_dict(self) -> dict:
        d = asdict(self)
        d["sections"] = [asdict(s) if not isinstance(s, dict) else s for s in self.sections]
        return d


def _noop(stage: str, message: str, fraction: float) -> None:
    pass


def run(
    url: str,
    out_dir: Path,
    cfg: CaptureConfig | None = None,
    use_ai: bool = False,
    on_progress: Progress | None = None,
) -> dict:
    """URL 하나를 받아 섹션 이미지와 판정 결과(manifest)를 만든다."""
    cfg = cfg or CaptureConfig()
    report = on_progress or _noop
    out_dir.mkdir(parents=True, exist_ok=True)

    report("open", "브라우저 여는 중", 0.02)
    with open_page(cfg) as page:
        report("load", "페이지 로드", 0.06)
        page.goto(url, wait_until="load")

        if cfg.disable_animations:
            freeze_animations(page)

        report("prepare", "렌더링 대기 — 스크롤로 지연 로딩과 애니메이션을 미리 발화시킵니다", 0.10)
        prep = warm_up(page, cfg.viewport_height, cfg.prepare_timeout_ms)

        fixed_items = install_fixed_rule(page)
        report("capture", "구간 촬영", 0.30)
        strips = capture_strips(page, cfg.viewport_height, cfg.max_page_height)
        images: list[Image.Image] = trim_overlap(strips)

        report("gate", f"검사 — {len(images)}개 구간", 0.62)
        metrics = [measure(im) for im in images]
        verdicts = [decide(m) for m in metrics]
        deferred = [i for i, v in enumerate(verdicts) if v is Verdict.DEFER]

        judgements: dict[int, vision.Judgement] = {}
        ai_used = use_ai and vision.available() and bool(deferred)
        if ai_used:
            report("vision", f"AI 판정 — 확신하지 못한 {len(deferred)}개 구간", 0.68)
            judgements = vision.judge_many({i: images[i] for i in deferred})

        failed = [i for i, v in enumerate(verdicts) if v is Verdict.FAIL]
        failed += [i for i, j in judgements.items() if j.failed]
        failed = sorted(set(failed))

        retakes = []
        if failed:
            report("recapture", f"실패 구간 재촬영 — {len(failed)}개", 0.78)
            retakes = recapture(page, strips, images, failed, cfg.viewport_height)

    report("export", "출력 변환", 0.88)
    retaken = {r.index for r in retakes if r.improved}
    for i in retaken:  # 재촬영본으로 지표를 다시 잰다
        metrics[i] = measure(images[i])
        verdicts[i] = decide(metrics[i])

    dupes = find_duplicates([dhash(im) for im in images])

    sections: list[Section] = []
    for i, im in enumerate(images):
        name = f"section_{i:03d}.png"
        im.save(out_dir / name)
        j = judgements.get(i)
        sections.append(Section(
            index=i,
            scroll_y=strips[i].scroll_y,
            file=name,
            metrics=metrics[i].as_dict(),
            verdict=verdicts[i].value,
            decided_by="gate" if verdicts[i] is not Verdict.DEFER else ("ai" if j else "미판정"),
            duplicate_of=dupes.get(i),
            recaptured=i in retaken,
            ai=j.as_dict() if j else None,
        ))

    result = Result(
        url=url,
        viewport=[cfg.viewport_width, cfg.viewport_height],
        prepare=prep,
        fixed_elements=fixed_items,
        sections=sections,
        gate=summarize(verdicts),
        duplicates=len(dupes),
        ai_used=ai_used,
    )
    manifest = result.as_dict()
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    report("export", "완료", 1.0)
    return manifest
