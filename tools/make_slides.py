"""docs/presentation.pptx 생성 (python tools/make_slides.py). 그림은 results/·docs/images/ 의 최신 것을 쓴다."""
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs/images"
FONT = "맑은 고딕"
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
NAVY = RGBColor(0x1F, 0x3A, 0x5F)


def text(slide, x, y, w, h, lines, size=18, bold_first=False, color=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = ln
        p.space_after = Pt(6)
        for r in p.runs:
            r.font.size = Pt(size)
            r.font.name = FONT
            r.font.bold = bold_first and i == 0
            if color:
                r.font.color.rgb = color
    return tb


def slide(title, n):
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.95))
    bar.fill.solid(); bar.fill.fore_color.rgb = NAVY; bar.line.fill.background()
    text(s, 0.4, 0.15, 12, 0.7, [title], 28, True, RGBColor(255, 255, 255))
    text(s, 12.4, 7.0, 0.8, 0.4, [str(n)], 12)
    return s


def table(s, x, y, w, rows, col_w=None, size=13):
    t = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(0.4 * len(rows))).table
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            cell = t.cell(i, j)
            cell.text = str(v)
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(size); run.font.name = FONT; run.font.bold = i == 0
    if col_w:
        for j, cw in enumerate(col_w):
            t.columns[j].width = Inches(cw)


# 1 표지
s = prs.slides.add_slide(BLANK)
bg = s.shapes.add_shape(1, 0, 0, prs.slide_width, prs.slide_height)
bg.fill.solid(); bg.fill.fore_color.rgb = NAVY; bg.line.fill.background()
text(s, 0.8, 2.2, 11.5, 1.2, ["benchlab-ai"], 54, True, RGBColor(255, 255, 255))
text(s, 0.8, 3.4, 11.5, 1.5, ["SPICE 파라미터 스윕 + 계측기 4종 자동 시험 + 시뮬/실측 비교 리포트",
                             "ngspice · OWON SPE8205 / XDM1241 / OEL1530 · DSLogic Plus · Claude Code"], 22, False, RGBColor(220, 230, 245))
text(s, 0.8, 6.2, 11.5, 0.6, ["LLM 기반 코딩 에이전트 활용 기말 프로젝트 · 2026-12"], 16, False, RGBColor(180, 200, 230))

# 2 기획 의도
s = slide("1. 기획 의도 — 시뮬은 통과했는데 보드는 왜 실패하나", 2)
text(s, 0.6, 1.3, 12, 5.5, [
    "현업 문제",
    "• 전원 회로를 SPICE로 검증하고 PCB를 만들었는데, 실측에서 다른 결과가 나오는 일이 반복됨",
    "• 원인은 대개 시뮬에 넣은 '가정' — 리드 저항 0, 열차단 없음, 리플 무시",
    "• 실측은 전원·부하·DMM·로직분석기 4대를 손으로 돌려야 함: 36조건 × 측정 5개 = 180번 읽기·받아적기",
    "",
    "목표",
    "• 같은 (입력전압 × 부하전류) 격자를 시뮬과 계측기로 각각 자동 스윕",
    "• 두 결과를 한 표로 병합해 '시뮬 판정 ≠ 실측 판정' 조건만 뽑아냄 → 어떤 가정이 틀렸는지 바로 보임",
    "• 장비가 없는 사람도 가상 계측대로 즉시 재현 (git clone → 명령 한 줄)",
], 20, True)

# 3 구조
s = slide("2. 시스템 구조", 3)
s.shapes.add_picture(str(IMG / "architecture.png"), Inches(0.2), Inches(1.0), width=Inches(12.9))

# 4 장비 연동
s = slide("3. 계측기 연동 — 전부 SCPI/CLI, 명령은 설정 파일로 분리", 4)
table(s, 0.5, 1.3, 12.3, [
    ["장비", "역할", "연결", "사용 명령(기본값)"],
    ["OWON SPE8205", "입력 전원 Vin 인가·전류 측정", "USB 가상COM SCPI", "VOLT · CURR · OUTP ON · MEAS:VOLT? · MEAS:CURR?"],
    ["OWON OEL1530", "부하 전류 CC 인가", "USB 가상COM SCPI", "FUNC CURR · CURR · INP ON · MEAS:*?"],
    ["OWON XDM1241", "DUT 출력 Vout 정밀 측정(켈빈)", "USB 가상COM SCPI", "CONF:VOLT:DC · MEAS:VOLT:DC?"],
    ["DSLogic Plus", "EN→PG 기동 지연·PG 글리치", "sigrok-cli → CSV", "-d dreamsourcelab-dslogic --time 20ms -O csv"],
    ["ngspice", "같은 격자 시뮬", "공유 DLL(ctypes) / CLI", "op 해석, 수렴 실패점은 제외"],
], [2.0, 3.2, 2.4, 4.7], 14)
text(s, 0.5, 4.6, 12.3, 2.5, [
    "• 펌웨어마다 SCPI 철자가 다를 수 있어 명령표를 YAML commands: 로 덮어쓰기",
    "• 로직분석기는 캡처를 먼저 걸고(비동기) 전원을 켠 뒤 회수 → 전원 투입 순간의 PG 동작을 잡음",
    "• 측정 중 예외가 나도 finally에서 부하 OFF → 전원 OFF (안전 정지)",
    "• virtual.py: 실제 보드 파라미터를 시뮬과 일부러 다르게 둔 가상 장비 — 장비 없이 전 과정 재현",
], 17)

# 5 결과 1
s = slide("4. 실행 결과 ① 드롭아웃 곡선 — 시뮬(점선) vs 실측(실선)", 5)
s.shapes.add_picture(str(IMG / "vout_vs_vin.png"), Inches(0.2), Inches(1.1), height=Inches(5.8))
text(s, 10.0, 1.3, 3.2, 5.8, [
    "읽는 법",
    "• 4.4 V 이하: 드롭아웃 — 부하가 클수록 일찍 무너짐",
    "• 300·500 mA에서 6 V 이상: 실측만 1.98 V로 주저앉음 = LDO 손실 > 1.2 W 열차단",
    "• 시뮬 회로엔 열 모델이 없어 계속 3.29 V → 판정 불일치",
    "",
    "명령",
    "python -m benchlab all",
], 15, True)

# 6 결과 2
s = slide("5. 실행 결과 ② 오차 지도와 로직분석기 기동 타이밍", 6)
s.shapes.add_picture(str(IMG / "error_heatmap.png"), Inches(0.1), Inches(1.05), width=Inches(6.6))
s.shapes.add_picture(str(IMG / "pg_timing.png"), Inches(6.7), Inches(1.05), width=Inches(6.6))
text(s, 0.5, 5.6, 12.3, 1.6, [
    "• 정상 구간 오차는 +10~12 mV(출력 오프셋) — DMM 한 대로 확인되는 수준",
    "• 드롭아웃 경계(4.2~4.6 V)에서는 DMM 평균값은 정상인데 로직분석기에 PG 글리치 2~5회 — DMM만으로는 못 보는 불량",
], 16)

# 7 LLM 활용
s = slide("6. LLM(Claude Code) 활용 — 핵심 프롬프트", 7)
text(s, 0.5, 1.2, 12.3, 5.8, [
    "① \"내가 10월에 만든 ngspice 러너(ngs_run.py)랑 XDM1241·SPE8205·전자부하·로직분석기를 결합해서 과제 저장소 만들어줘\"",
    "   → 기존 ctypes 러너 재사용, 계측기 드라이버·가상 계측대·리포트·테스트·발표자료 생성 스크립트까지 한 번에",
    "② 설계 지시: \"장비가 아직 PC에 안 붙어 있다 → 같은 SCPI를 받는 가상 장비로 전 과정 돌게, 실장비는 설정만 바꾸면 되게\"",
    "③ 검증 지시: \"ngspice 결과와 파이썬 해석식이 1 mV 안에서 같은지 테스트로 확인\" → tests/test_core.py",
    "④ 디버깅 지시: \"시뮬 PASS인데 실측 FAIL인 조건만 뽑아서, 어떤 가정이 빠졌는지 단계별로 고쳐 봐\" → tools/debug_story.py",
    "",
    "에이전트가 실제로 한 일: 파일 작성 → 실행 → 오류 로그 읽기 → 수정 → 재실행을 스스로 반복",
    "사람이 한 일: 주제·장비 선정, 판정 기준(±3 %, PG ≤ 3 ms) 결정, 결과 해석 검토",
], 17)

# 8 디버깅
story = json.loads((ROOT / "results/debug_story.json").read_text(encoding="utf-8"))
s = slide("7. 디버깅 과정 — 시뮬 가정을 하나씩 고쳐 불일치를 0으로", 8)
table(s, 0.5, 1.3, 12.3, [["단계", "판정 불일치", "그중 PG 글리치", "드롭아웃 구간 평균오차"]] +
      [[r["stage"], f"{r['mismatch']}점", f"{r['of_which_pg_glitch']}점", f"{r['dropout_mean_err_mv']} mV"] for r in story],
      [6.0, 2.0, 2.0, 2.3], 15)
text(s, 0.5, 3.8, 12.3, 3.3, [
    "코드 버그도 같이 잡음",
    "• 넷리스트 주석 안의 {name} 예시가 치환 검사에 걸려 KeyError → 주석 줄을 치환 대상에서 제외",
    "• Bash 한 줄 치환이 \\n 을 실제 줄바꿈으로 넣어 SyntaxError → 한글·특수문자 든 파일은 편집 도구로 수정",
    "• 글리치 조건을 '헤드룸 < 0.3 V'로 짰더니 LDO 드롭아웃(≈1 V) 때문에 한 번도 안 걸림 → '드롭아웃 + 0.15 V 안쪽'으로 수정",
    "• matplotlib 한글 폰트 경고 수백 줄 → 설치된 폰트만 골라 지정",
], 15, True)

# 9 한계
s = slide("8. 정리 · 한계 · 다음 단계", 9)
text(s, 0.5, 1.3, 12.3, 5.8, [
    "정리",
    "• 시뮬 스윕과 실측 스윕을 같은 격자·같은 판정으로 묶으니 '틀린 가정'이 표 한 장으로 드러남",
    "• 로직분석기를 넣어 DMM 평균값으로는 안 보이는 PG 글리치까지 판정에 포함",
    "",
    "한계 (정직하게)",
    "• 발표 시점 결과는 가상 계측대 결과 — 실장비 4대는 SCPI 명령표만 작성, 실기 확인 전",
    "• DUT는 일반화한 LDO 행동 모델(특정 제품 모델 아님), 열은 손실 임계값으로만 판정",
    "",
    "다음 단계",
    "• 실장비 연결 → python -m benchlab idn 으로 *IDN? 확인 → 명령표 보정 → 실측 meas.csv로 교체",
    "• MSO-X 2024A 스코프로 리플 파형 캡처 추가, GitHub Actions로 가상 계측대 회귀 시험",
], 18, True)

out = ROOT / "docs/presentation.pptx"
prs.save(out)
print(out)
