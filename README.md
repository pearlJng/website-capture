# 웹사이트 스냅샷 (wsnap)

인터랙션·애니메이션이 많은 웹사이트를 URL 하나로 누락 없이 캡처하고,
IMG/PDF로 출력하는 자동화 도구.

담당: 장수연 · 정지원

## 프로토타입 실행

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/playwright install chromium

PYTHONPATH=src ./.venv/bin/python -m wsnap.web
```

브라우저로 `http://127.0.0.1:8000` 을 열고 주소를 넣으면 됩니다.
진행률이 보이고, 끝나면 구간별 결과와 함께 PDF · 이어붙인 이미지 · ZIP 중 골라 내려받습니다.

AI 판정을 쓰려면 `ANTHROPIC_API_KEY` 를 환경변수로 넣고 화면의 체크박스를 켜세요.
키가 없으면 계산 지표만으로 검사하고 그대로 진행합니다.

### 그 밖의 실행

```bash
PYTHONPATH=src ./.venv/bin/python tests/test_regression.py    # 회귀 테스트 (네트워크 불필요)
PYTHONPATH=src ./.venv/bin/python -m wsnap.cli <URL> -f pdf    # 같은 일을 터미널에서

PYTHONPATH=src ./.venv/bin/python bench/run.py                 # 7개 사이트 x 4개 모드 측정
PYTHONPATH=src ./.venv/bin/python bench/run.py --fixture       # 하네스만 점검 (네트워크 불필요)
PYTHONPATH=src ./.venv/bin/python bench/report.py              # 결과표 + 라벨링셋 생성
#   → dataset/label/label.html 을 더블클릭해 1(정상)/2(실패) 키로 라벨링
```

> 원격 세션(Claude Code on the web)에서는 외부 사이트 접속이 egress 정책에 막힌다.
> 픽스처 회귀 테스트는 어디서든 되고, 실사이트 측정은 아래 두 가지 중 하나로 한다.

## 터미널 없이 벤치마크 돌리기

GitHub **Actions 탭 → 벤치마크 → Run workflow** 버튼을 누르면 끝난다. 설치도 명령어도 필요 없다.

- 10~15분 뒤 실행 요약에 **결과표**가 뜬다. `!` 가 붙은 칸이 0주차 대비 회귀다.
- 같은 화면 아래 **Artifacts → `labeling-set`** 을 내려받아 압축을 풀고
  `label.html` 을 더블클릭하면 라벨링 화면이 열린다. 서버가 필요 없다.

`dataset/` 폴더는 실행 결과물이라 리포지토리에 없다. 워크플로를 돌려야 생긴다.

## 문서

| 문서 | 내용 |
| --- | --- |
| [docs/00-ax-plan.md](docs/00-ax-plan.md) | AX 기획안 — 워크플로우, 자동화 범위, 병목 분석, 기능 설계 |
| [docs/01-week0-benchmark.md](docs/01-week0-benchmark.md) | 0주차 실측 — 캡처 방식 4종 실패율, 발견 9건, 결정사항 |
| [docs/02-implementation-plan.md](docs/02-implementation-plan.md) | 구현 계획 — 주차별 로드맵, 데이터 계약, 리스크, 결정 필요 항목 |
| [docs/03-benchmark-log.md](docs/03-benchmark-log.md) | 벤치마크 실행 기록 — 회차별 결과와 발견 |
| [docs/04-interaction-taxonomy.md](docs/04-interaction-taxonomy.md) | 인터랙션 유형 분류 — 사이트가 캡처를 깨뜨리는 네 가지 방식 |
| [docs/artifact/](docs/artifact/) | 리포트 아티팩트 원본 — 0주차 실측(스크린샷 포함) · 구현 로드맵 |

## 구조

```
src/wsnap/
  config.py       0주차 결정사항을 상수로 고정
  fixed_rule.js   발견 6 — fixed는 소속 섹션의 스크롤 범위로 판단
  prepare.py      기능 1 — 워밍업 스크롤, 애니메이션 정지, 렌더링 대기
  capture.py      기능 1 — 스트립 촬영, 겹침 제거
  metrics.py      기능 2 — 화소 분산 + 평평한 블록 비율
  gate.py         기능 2 — 확신 구간만 자동 판정, 나머지 AI 위임
  dedupe.py       발견 7 — dHash + 해밍거리 중복 탐지
  vision.py       기능 2 — 비전 모델 판정 (게이트가 넘긴 구간만)
  recapture.py    기능 2 — 실패 구간만 다시 찍어 더 나아졌을 때만 교체
  probe.py        인터랙션 지표 측정 (페이지를 바꾸지 않는다)
  classify.py     지표 → 유형·난이도
  export.py       기능 3 — 스티칭, PNG/ZIP/PDF
  pipeline.py     전체 흐름 → manifest.json
  cli.py          wsnap <url> -f pdf|png|zip|stitched
  web.py          로컬 웹 UI — URL 입력 → 진행률 → 다운로드
  page.py         웹 UI 화면
bench/
  sites.yaml      벤치마크 대상 (★는 실무 사이트)
  run.py          4개 모드 캡처 + 구간별 실패율 측정
  report.py       0주차 대비 결과표 + 라벨링셋·판정 페이지 생성
  survey.py       수상작 목록 → 인터랙션 유형 분류
tests/
  fixture/        발견 1~7을 한 페이지에 재현한 회귀 픽스처
  test_regression.py
```

## 현재 상태

- 캡처 아키텍처 **스트립 방식 확정** — 풀페이지 캡처 미사용 (0주차 실패율 61.2% → 0.0%)
- 발견 6(fixed 규칙) 포함 **회귀 테스트 11개 통과**
- **1주차 수용 기준 충족** — 7개 사이트 전부 스트립 실패율 0.0% 재현 (4회차까지)
- 실측 과정에서 발견 10~12 수정 (CSP 차단 · 거짓 0% 보고 · 죽은 URL)
- **프로토타입 동작** — 기능 1~3 전 구간이 웹 화면에서 한 바퀴 돈다
- 다음 작업: 라벨링셋 재구축(2주차 · 공백 A 해소)

### 프로토타입에서 아직 덜 된 것

- **자동 판정이 0%** — 평평비율 계산 파라미터가 유실돼 모든 구간이 AI로 넘어간다 (공백 A)
- **중복 탐지 과탐** — 해밍거리 9가 저텍스처 화면에서 서로 다른 구간을 묶는다 (공백 B)

둘 다 라벨링으로 임계값을 보정해야 풀린다. 화면에는 값을 그대로 노출해 두었다.
- 미해결: 평평비율 계산 파라미터가 라벨링셋과 함께 유실 — [구현 계획 §1](docs/02-implementation-plan.md) 참조
