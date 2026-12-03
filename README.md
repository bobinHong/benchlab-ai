# benchlab-ai

**SPICE 파라미터 스윕 + 계측기 4종 자동 시험 + 시뮬/실측 비교 리포트**

전원 회로(3.3 V LDO)를 같은 **(입력전압 × 부하전류) 격자**에서
① ngspice로 시뮬레이션하고 ② 전원·전자부하·멀티미터·로직분석기로 실측한 뒤
③ 두 결과를 병합해 **"시뮬은 PASS인데 실측은 FAIL"인 조건만** 뽑아 주는 도구입니다.
LLM 코딩 에이전트(Claude Code)로 설계·구현·디버깅했습니다.

> 장비가 없어도 **가상 계측대(virtual bench)** 로 전 과정을 바로 재현할 수 있습니다.

![구조](docs/images/architecture.png)

## 주요 기능

| 기능 | 설명 | 파일 |
|---|---|---|
| SPICE 배치 스윕 | 넷리스트 템플릿 → 조건별 넷리스트 생성 → ngspice 연속 실행 → **수렴한 점만** 추출 | `benchlab/spice.py`, `circuits/ldo_3v3.cir` |
| 백엔드 자동 선택 | ngspice 공유 라이브러리(KiCad 동봉 `ngspice.dll` 등) → ngspice CLI → 파이썬 해석식 순 | `benchlab/spice.py` |
| 계측기 제어 | OWON **SPE8205** 전원, **OEL1530** 전자부하, **XDM1241** 멀티미터를 SCPI(시리얼·VISA)로 | `benchlab/instruments.py`, `benchlab/transport.py` |
| 로직분석기 | **DSLogic Plus**를 `sigrok-cli`로 캡처 → EN→PG 기동 지연·PG 글리치 검출 | `benchlab/logic.py` |
| 가상 계측대 | 같은 SCPI를 받는 모의 장비. '실제 보드'는 시뮬과 일부러 다른 파라미터 | `benchlab/virtual.py` |
| 비교 리포트 | 병합 CSV, 판정 불일치 표, 드롭아웃 곡선·오차 지도·기동 타이밍 그래프 | `benchlab/report.py` |
| 안전 정지 | 측정 중 예외가 나도 부하 OFF → 전원 OFF | `benchlab/sweep.py` |

## 실행 환경

- Python 3.10 이상 (Windows 11 / Python 3.12에서 확인)
- 선택: ngspice (KiCad 8~10 설치 시 동봉 DLL을 자동으로 찾음, 없으면 해석식으로 대체)
- 선택(실장비): OWON 장비 USB 드라이버, `sigrok-cli`(DSLogic 지원 빌드)

```bash
git clone https://github.com/bobinHong/benchlab-ai.git
cd benchlab-ai
pip install -r requirements.txt
```

## 구동 명령어

```bash
# 1) 전 과정: 시뮬 스윕 → 가상 계측 스윕 → 비교 리포트 (results/report.md)
python -m benchlab all

# 단계별
python -m benchlab sim                  # results/sim.csv
python -m benchlab bench                # results/meas.csv, results/logic/*.csv
python -m benchlab compare              # results/compare.csv, report.md, *.png

# 로직 캡처 하나 분석 (샘플 포함)
python -m benchlab logic --file samples/logic_capture_sample.csv

# ngspice 없이 강제로 해석식 사용
python -m benchlab all --backend analytic

# 발표자료의 '디버깅 4단계' 표 재현
python tools/debug_story.py

# 테스트
python -m pytest -q
```

### 실장비로 돌릴 때

1. 장치관리자에서 COM 번호 확인 → `config/bench_real.yaml`의 `psu/dmm/load.port` 수정
2. `python -m benchlab idn -c config/bench_real.yaml` — 세 장비의 `*IDN?` 응답 확인
3. SCPI 철자가 다르면 코드 말고 `bench.commands`만 고침 (기본값: `benchlab/instruments.py`의 `DEFAULT_CMDS`)
4. DSLogic: CH0 = 전원 입력(분압해서 3.3 V 이하), CH1 = PG
5. `python -m benchlab all -c config/bench_real.yaml`

> ⚠ 실장비 SCPI 명령표는 제조사 문서 기준으로 작성했고, **이 저장소의 결과 그래프는 가상 계측대 결과**입니다(실기 확인 전).

## 샘플 데이터

| 파일 | 내용 |
|---|---|
| `samples/sim_sample.csv` | ngspice 36조건 결과 |
| `samples/measured_sample.csv` | 가상 계측대 36조건 측정 결과 |
| `samples/logic_capture_sample.csv` | Vin 4.2 V·100 mA 기동 캡처(PG 글리치 5회 포함, 100 kHz) |

## 결과 예시

| 드롭아웃 곡선 (점선 시뮬 / 실선 실측) | 로직분석기 기동 타이밍 |
|---|---|
| ![](docs/images/vout_vs_vin.png) | ![](docs/images/pg_timing.png) |

- 300·500 mA에서 Vin 6 V 이상: 실측만 1.98 V로 주저앉음 → LDO 손실 > 1.2 W 열차단 (시뮬 회로엔 열 모델 없음)
- Vin 4.2~4.6 V: DMM 평균값은 정상인데 PG 글리치 2~5회 → DMM만으로는 못 보는 불량

## 발표 자료

- [`docs/presentation.pptx`](docs/presentation.pptx) / [`docs/presentation.pdf`](docs/presentation.pdf) (9장)
- 다시 만들기: `python tools/make_diagram.py && python -m benchlab all && python tools/debug_story.py && python tools/make_slides.py`

## 개발 과정 — 핵심 프롬프트와 문제 해결

### 사용한 핵심 프롬프트 (Claude Code)

1. **주제 선정**: "이번 대학원 과제인데 (내 업무에서) 제출할 만한 거 있나" → 기존에 만든 ngspice 러너와 보유 계측기를 결합하는 안을 추천받음
2. **구현**: "ngspice 러너랑 XDM1241·SPE8205·전원부하장치·로직테스터까지 결합해서 만들어줘"
3. **설계 제약**(에이전트가 확인 후 스스로 세운 것): 장비가 아직 PC에 연결되지 않음 → 같은 SCPI를 받는 가상 장비로 전 과정을 돌리고, 실장비는 설정 파일만 바꾸면 되게
4. **검증**: ngspice 결과와 파이썬 해석식이 1 mV 안에서 일치하는지 테스트로 확인
5. **디버깅**: 시뮬 PASS·실측 FAIL 조건만 뽑아, 빠진 가정을 단계별로 추가하며 불일치 수를 셈

### 디버깅 과정 1 — 시뮬 가정 바로잡기 (`tools/debug_story.py`)

| 단계 | 판정 불일치 (36점 중) | 드롭아웃 구간 평균오차 |
|---|---|---|
| 1. 이상화 시뮬 (리드 저항 0, 열 판정 없음) | 12 | 69.9 mV |
| 2. 리드·커넥터 저항 0.12 Ω 반영 | 12 | 37.9 mV |
| 3. 손실 > 1.2 W 열차단 판정 추가 | 7 | 37.9 mV |
| 4. 드롭아웃 경계 여유 0.2 V 판정 추가 | **0** | 37.9 mV |

교훈: **시뮬은 물어본 것만 답한다.** 리드 저항·열·리플처럼 회로도에 없는 요소는 시뮬 결과가 아무리 깨끗해도 실측에서 드러난다.

### 디버깅 과정 2 — 코드 오류

| 증상 | 원인 | 해결 |
|---|---|---|
| `KeyError: 치환 안 된 자리: ['name']` | 넷리스트 **주석** 속 `{name}` 예시가 치환 검사에 걸림 | 첫 줄(제목) 외 `*` 주석 줄은 치환 전에 제거 |
| `SyntaxError: unterminated string literal` | 셸 한 줄 치환이 `\n`을 실제 줄바꿈으로 넣음 | 한글·특수문자가 든 파일은 편집 도구로 수정 |
| PG 글리치가 한 번도 안 잡힘 | 조건을 '헤드룸 < 0.3 V'로 둠 → LDO 드롭아웃(≈1 V) 때문에 항상 거짓 | '드롭아웃 전압 + 0.15 V 안쪽'으로 수정 |
| `findfont: AppleGothic not found` 수백 줄 | 없는 폰트를 후보에 넣음 | 설치된 폰트만 골라 지정 |

## 폴더 구조

```
benchlab/        패키지 (cli, spice, instruments, transport, virtual, logic, sweep, report, dut)
circuits/        ngspice 넷리스트 템플릿
config/          bench_virtual.yaml(바로 실행) / bench_real.yaml(실장비)
samples/         샘플 입력·결과 데이터
tests/           pytest
tools/           구조도·디버깅 표·발표자료 생성 스크립트
docs/            발표자료(pptx/pdf)와 그림
```

## 라이선스

MIT
