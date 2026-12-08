import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
plt.rcParams.update({"font.family": "Noto Sans CJK KR", "font.size": 9})
BLUE, ORANGE, AQUA, YELLOW, GRAY, INK, INK2 = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#9b9a94", "#0b0b0b", "#52514e"
import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charts")  # 실행 폴더 아래 charts/
os.makedirs(OUT, exist_ok=True)

# C8 AI 파이프라인
fig, ax = plt.subplots(figsize=(7.6, 3.5)); ax.set_xlim(0, 100); ax.set_ylim(0, 46); ax.axis("off")
boxes = [
    (1, 26, 17, 15, "① 과업 정의", "6단계·심사기준을\n요구사항으로 분해", GRAY),
    (21, 26, 17, 15, "② AI 리서치", "웹검색 기반 제도·시장\n쟁점 21건 수집", BLUE),
    (41, 26, 17, 15, "③ 출처 등급 필터", "1차(정부·한은·기금)\n우선, 블로그 단독 불가", ORANGE),
    (61, 26, 17, 15, "④ 계산 엔진", "Python: 급여·현금흐름\n대출·몬테카를로", BLUE),
    (81, 26, 18, 15, "⑤ 설계안 작성", "6단계 보고서\n+ 시뮬레이터", GRAY),
]
for x, y, w, h, t, d, c in boxes:
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.2", fc="white", ec=c, lw=1.6))
    ax.text(x + w / 2, y + h - 3.3, t, ha="center", va="center", fontsize=9.2, fontweight="bold", color=INK)
    ax.text(x + w / 2, y + 5.2, d, ha="center", va="center", fontsize=6.9, color=INK2, linespacing=1.35)
for i in range(4):
    x0 = boxes[i][0] + boxes[i][2]; x1 = boxes[i + 1][0]
    ax.add_patch(FancyArrowPatch((x0 + 0.4, 33.5), (x1 - 0.4, 33.5), arrowstyle="-|>", mutation_scale=10, color=INK2, lw=1))
# 검증 레이어
ax.add_patch(FancyBboxPatch((10, 3), 79, 13, boxstyle="round,pad=0.3,rounding_size=1.2", fc="#fdf1ea", ec=ORANGE, lw=1.4))
ax.text(49.5, 12.6, "⑥ 비판적 검증 루프 (사람이 최종 판단)", ha="center", fontsize=9.2, fontweight="bold", color=INK)
ax.text(49.5, 6.6, "시점 검증 · 원문 대조 · 독립 재계산 · 단위 검산 · 편향 점검  →  채택 / 수정 / 기각 / 보류",
        ha="center", fontsize=7.8, color=INK2)
for xx in (29.5, 49.5, 69.5):
    ax.add_patch(FancyArrowPatch((xx, 25.6), (xx, 16.6), arrowstyle="<|-|>", mutation_scale=9, color=ORANGE, lw=1))
ax.text(50, 44.5, "AI 활용 파이프라인: AI는 ‘가속’, 판단은 ‘사람’", ha="center", fontsize=11, fontweight="bold", color=INK)
fig.savefig(f"{OUT}/c8_pipeline.png", dpi=220, bbox_inches="tight", facecolor="white"); plt.close(fig)

# C9 검증 결과 요약
cats = ["제도·규제", "시장·거시", "계산·로직", "설계 판단"]
data = {"수정": [10, 2, 1, 1], "기각": [2, 0, 0, 1], "보류·부분채택": [2, 0, 0, 1], "원안 채택": [1, 0, 0, 0]}
cols = {"수정": BLUE, "기각": ORANGE, "보류·부분채택": YELLOW, "원안 채택": AQUA}
fig, ax = plt.subplots(figsize=(7.0, 2.5))
left = [0] * 4
for k, v in data.items():
    ax.barh(cats[::-1], v[::-1], left=left[::-1], color=cols[k], label=k, height=0.58, edgecolor="white", linewidth=1.5)
    left = [l + x for l, x in zip(left, v)]
for i, tot in enumerate(left[::-1]):
    ax.text(tot + 0.2, i, f"{tot}건", va="center", fontsize=8.5, color=INK)
ax.set_xlim(0, 18); ax.spines[["top", "right"]].set_visible(False); ax.grid(axis="x", color="#ecebe7"); ax.set_axisbelow(True)
ax.set_title("AI·온라인 정보 검증 결과 21건: 원안 그대로 채택된 것은 1건", loc="left", fontweight="bold", fontsize=10.5)
ax.legend(ncol=4, loc="lower center", bbox_to_anchor=(0.45, -0.42), frameon=False, fontsize=8.5)
fig.savefig(f"{OUT}/c9_verify.png", dpi=220, bbox_inches="tight", facecolor="white"); plt.close(fig)
print("ok")
