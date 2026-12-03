"""docs/images/architecture.png 생성"""
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib import font_manager as _fm
_have = {f.name for f in _fm.fontManager.ttflist}
plt.rcParams["font.family"] = [f for f in ("Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR") if f in _have] + ["DejaVu Sans"]
fig, ax = plt.subplots(figsize=(11, 5.6)); ax.set_xlim(0, 11); ax.set_ylim(0, 5.6); ax.axis("off")
def box(x, y, w, h, t, c):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=c, ec="#333", lw=1.2))
    ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=11)
def arr(x1, y1, x2, y2, t=""):
    ax.annotate("", (x2, y2), (x1, y1), arrowprops=dict(arrowstyle="->", lw=1.4))
    if t: ax.text((x1 + x2) / 2, (y1 + y2) / 2 + .12, t, ha="center", fontsize=8, color="#444")
box(0.2, 4.3, 2.4, .9, "config/*.yaml\n격자·스펙·COM 포트", "#eef")
box(0.2, 2.6, 2.4, 1.1, "circuits/ldo_3v3.cir\n넷리스트 템플릿", "#eef")
box(3.3, 2.6, 2.6, 1.1, "spice.py\nngspice(dll/CLI)\n→ 수렴점만 추출", "#dfd")
box(3.3, 4.3, 2.6, .9, "sweep.py\n(vin × iload) 격자", "#ffd")
box(3.3, 0.4, 2.6, 1.6, "instruments.py\nSCPI(serial/VISA)\nvirtual.py 가상 계측대", "#fde")
box(6.6, 0.15, 1.9, .55, "SPE8205 전원", "#fff"); box(6.6, 0.8, 1.9, .55, "OEL1530 전자부하", "#fff")
box(6.6, 1.45, 1.9, .55, "XDM1241 DMM", "#fff"); box(6.6, 2.1, 1.9, .55, "DSLogic Plus", "#fff")
box(9.0, 0.9, 1.8, 1.0, "DUT\n3.3V LDO 보드", "#fcc")
box(6.6, 3.6, 2.2, 1.0, "report.py\n병합·판정·그래프", "#dfd")
box(9.0, 3.6, 1.8, 1.0, "report.md\ncompare.csv\nPNG", "#eee")
arr(2.6, 4.75, 3.3, 4.75); arr(2.6, 3.15, 3.3, 3.15); arr(4.6, 4.3, 4.6, 3.7, "조건")
arr(4.6, 2.6, 4.6, 2.0, "같은 격자"); arr(5.9, 3.3, 6.6, 3.9); ax.text(6.0, 3.75, "sim.csv", fontsize=9, color="#444"); arr(5.9, 1.2, 6.6, 1.2)
arr(5.9, 1.8, 6.9, 3.6)
ax.text(6.75, 2.85, "meas.csv\nlogic/*.csv", fontsize=9, color="#444")
for y in (0.42, 1.07, 1.72, 2.37): arr(8.5, y, 9.0, 1.4)
arr(8.8, 4.1, 9.0, 4.1)
fig.tight_layout(); fig.savefig("docs/images/architecture.png", dpi=140)
