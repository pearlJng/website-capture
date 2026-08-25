# 웹사이트 스냅샷 (Website Capture)

인터랙션·애니메이션이 많은 웹사이트를 URL 하나로 누락 없이 캡처하고,
IMG/PDF로 출력하는 자동화 도구.

담당: 장수연 · 정지원

## 문서

| 문서 | 내용 |
| --- | --- |
| [docs/00-ax-plan.md](docs/00-ax-plan.md) | AX 기획안 — 워크플로우 선정, 자동화 범위, 병목 분석, 기능 설계 |
| [docs/01-week0-benchmark.md](docs/01-week0-benchmark.md) | 0주차 실측 — 캡처 방식 4종 실패율 벤치마크, 발견 9건, 1주차 결정사항 |
| [docs/artifact/week0-capture-benchmark.html](docs/artifact/week0-capture-benchmark.html) | 0주차 리포트 아티팩트 원본 (스크린샷 4장 포함, 재배포 가능) |

## 현재 상태 (0주차 종료 시점)

- 캡처 아키텍처 **스트립 방식으로 확정** — 풀페이지 캡처 미사용
- 7개 사이트 146개 구간 실패율 **0.0%** (기존 방식 61.2%)
- 섹션 이미지 데이터셋 563장 확보, 사람 라벨링 60장 완료
- 판정 게이트: 확신 구간만 자동 판정(60%), 나머지 40%는 AI 위임

## 재현

```bash
./.venv/bin/python bench/run.py      # 7개 사이트 x 4개 모드 캡처 + 측정
./.venv/bin/python bench/report.py   # 결과표 + 라벨링셋 생성
```

> 벤치마크 코드(`bench/`)와 데이터셋(`dataset/`, `shots/`)은 아직 이 리포지토리에 없습니다.
> 로컬 작업물이 유실되어 문서만 우선 복구한 상태입니다.
