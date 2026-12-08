"""보고서 그림 fig1~fig6 (matplotlib). 입력은 `outputs/report/fig_*.csv`와 `report.key_facts()`(outputs/*.json)뿐이다.

A4 본문 폭(16cm) · 300dpi · 흑백 인쇄 대비: 선 모양·표식·해칭을 계열마다 다르게.
"""
from __future__ import annotations

import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager, ticker  # noqa: E402

from .report import REPORT, read_csv  # noqa: E402

WIDTH_IN = 16 / 2.54  # A4 본문 폭
DPI = 300
KOREAN_FONTS = ("Noto Sans CJK KR", "NanumGothic", "Malgun Gothic", "AppleGothic", "WenQuanYi Zen Hei")
STYLE = {  # 흑백 구분: 선 모양 + 표식 (색은 보조)
    "S0": dict(color="#000000", linestyle="-", marker="o", label="S0 돌봄 없음"),
    "S1": dict(color="#0072B2", linestyle="--", marker="s", label="S1 재가·부인 계속 근무"),
    "S8": dict(color="#D55E00", linestyle=":", marker="^", label="S8 간병퇴직(고위험 스트레스)"),
}
DUR_STYLE = {36: dict(color="#000000", linestyle="-", marker="o"), 60: dict(color="#0072B2", linestyle="--", marker="s"),
             120: dict(color="#D55E00", linestyle=":", marker="^")}
POINT_MARK = {"S1": "D", "S1+": "P", "S3": "v", "S2": "*"}
POINT_OFFSET = {"S1": (8, 10), "S1+": (6, 8), "S3": (8, 10), "S2": (-6, -18)}  # 라벨 겹침 방지 (pt)


def setup_font() -> str | None:
    """한글 폰트 선택. 없으면 경고하고 None (라벨이 깨질 수 있음)."""
    names = {f.name for f in font_manager.fontManager.ttflist}
    for n in KOREAN_FONTS:
        if n in names:
            plt.rcParams["font.family"] = n
            plt.rcParams["axes.unicode_minus"] = False
            return n
    warnings.warn("한글 폰트 없음 (fonts-noto-cjk 등 설치 필요) — 그림 라벨이 깨질 수 있음")
    return None


def _x(month: str) -> float:
    y, m = month.split("-")
    return int(y) + (int(m) - 1) / 12


def _b(v: str) -> bool:
    return v == "True"


def _money_axis(ax, axis="y"):
    fmt = ticker.FuncFormatter(lambda v, _: f"{v:,.0f}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)
    ax.grid(True, color="#dddddd", linewidth=0.5)


def _save(fig, name: str) -> str:
    fig.tight_layout()
    path = REPORT / f"{name}.png"
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path.name


def fig1(facts: dict) -> str:
    rows = read_csv(REPORT / "fig1_liquidity.csv")
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["scenario"], []).append(r)
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 4.6))
    for sid, rs in by.items():
        st = STYLE[sid]
        ax.plot([_x(r["month"]) for r in rs], [float(r["liquid_assets"]) for r in rs], color=st["color"],
                linestyle=st["linestyle"], marker=st["marker"], markevery=12, markersize=3.5, linewidth=1.2,
                label=st["label"])
    s0, s8 = by["S0"], by["S8"]
    ax.plot([_x(r["month"]) for r in s0], [float(r["min_liquidity"]) for r in s0], color="#888888", linewidth=2.4,
            alpha=0.55, label="최소 유동성 (S0·S1)")
    if any(abs(float(a["min_liquidity"]) - float(b["min_liquidity"])) > 1e-6 for a, b in zip(s0, s8)):
        ax.plot([_x(r["month"]) for r in s8], [float(r["min_liquidity"]) for r in s8], color="#555555",
                linewidth=0.9, linestyle="-.", label="최소 유동성 (S8)")
    for i, m in enumerate(r["month"] for r in s0 if float(r["tuition_due"]) > 0):
        ax.axvline(_x(m), color="#999999", linewidth=0.6, linestyle=(0, (1, 2)), label="등록금 납부월" if i == 0 else None)
    head_ret = facts["head_retirement_month"]
    ax.axvline(_x(head_ret), color="#000000", linewidth=0.8, linestyle="--")
    lo, hi = ax.get_ylim()
    ax.text(_x(head_ret) + 0.12, lo + (hi - lo) * 0.06, f"가구주 은퇴\n({head_ret}부터 근로소득 0)", fontsize=7)
    first8 = next(r for r in s8 if not _b(r["liquidity_ok"]))
    x, y = _x(first8["month"]), float(first8["liquid_assets"])
    ax.plot([x], [y], marker="X", color=STYLE["S8"]["color"], markersize=8, linestyle="none")
    ax.annotate(f"S8 처음 깨지는 달\n{first8['month']}", (x, y), xytext=(x + 0.1, lo + (hi - lo) * 0.18),
                fontsize=7.5, arrowprops=dict(arrowstyle="->", linewidth=0.6))
    ax.set_xlim(2026.75, 2042.05)
    ax.set_xlabel("연도")
    ax.set_ylabel("만원")
    _money_axis(ax)
    ax.set_title("월별 유동자산(현금+투자자산)과 최소 유동성", fontsize=10)
    ax.legend(fontsize=7, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.17), frameon=False)
    return _save(fig, "fig1_liquidity")


def fig1_cma(facts: dict, wide: bool = False) -> str:
    """[그림 2] 개정: 월말 CMA 잔액(cash_end)과 최소 유동성 기준선을 같은 자산 범위로 비교.

    최소 유동성 목표는 CMA 잔액에 적용하므로(투자자산 제외) 판정과 같은 기준으로 그린다.
    기존 fig1(현금+투자자산)은 보존한다.
    """
    rows = read_csv(REPORT / "fig1_liquidity.csv")
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["scenario"], []).append(r)
    # wide=True: 보고서 본문 [그림 2] 자리(가로:세로 ≈ 2.89:1)에 맞춘 판 — 범례 오른쪽, 제목은 캡션으로
    fig, ax = plt.subplots(figsize=(WIDTH_IN, WIDTH_IN / 2.886) if wide else (WIDTH_IN, 4.6))
    for sid, rs in by.items():
        st = STYLE[sid]
        ax.plot([_x(r["month"]) for r in rs], [float(r["cash_end"]) for r in rs], color=st["color"],
                linestyle=st["linestyle"], marker=st["marker"], markevery=12, markersize=3.5, linewidth=1.2,
                label=st["label"])
    s0, s8 = by["S0"], by["S8"]
    ax.plot([_x(r["month"]) for r in s0], [float(r["min_liquidity"]) for r in s0], color="#888888", linewidth=2.4,
            alpha=0.55, label="최소 유동성 기준 (S0·S1)")
    if any(abs(float(a["min_liquidity"]) - float(b["min_liquidity"])) > 1e-6 for a, b in zip(s0, s8)):
        ax.plot([_x(r["month"]) for r in s8], [float(r["min_liquidity"]) for r in s8], color="#555555",
                linewidth=0.9, linestyle="-.", label="최소 유동성 기준 (S8)")
    ax.axhline(0, color="#000000", linewidth=0.5)
    for i, m in enumerate(r["month"] for r in s0 if float(r["tuition_due"]) > 0):
        ax.axvline(_x(m), color="#999999", linewidth=0.6, linestyle=(0, (1, 2)), label="등록금 납부월" if i == 0 else None)
    head_ret = facts["head_retirement_month"]
    ax.axvline(_x(head_ret), color="#000000", linewidth=0.8, linestyle="--")
    lo, hi = ax.get_ylim()
    ax.text(_x(head_ret) + 0.12, lo + (hi - lo) * 0.10, f"가구주 은퇴\n({head_ret}부터 근로소득 0)", fontsize=6.5 if wide else 7)
    first8 = next(r for r in s8 if not _b(r["liquidity_ok"]))
    x, y = _x(first8["month"]), float(first8["cash_end"])
    ax.plot([x], [y], marker="X", color=STYLE["S8"]["color"], markersize=8, linestyle="none")
    ax.annotate(f"S8 처음 기준 미달\n{first8['month']}", (x, y),
                xytext=(x - 1.4, lo + (hi - lo) * 0.10) if wide else (x + 0.3, lo + (hi - lo) * 0.22),
                fontsize=6.5 if wide else 7.5, arrowprops=dict(arrowstyle="->", linewidth=0.6))
    ax.set_xlim(2026.75, 2042.05)
    ax.set_xlabel("연도")
    ax.set_ylabel("만원")
    _money_axis(ax)
    if wide:
        ax.set_xlabel("")
        ax.tick_params(labelsize=7)
        ax.yaxis.label.set_size(7)
        ax.legend(fontsize=6, ncol=1, loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
        return _save(fig, "fig1_cma_wide")
    ax.set_title("월말 CMA 잔액과 최소 유동성 기준", fontsize=10)
    ax.legend(fontsize=7, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.17), frameon=False)
    return _save(fig, "fig1_cma")


def fig2(facts: dict) -> str:
    rows = read_csv(REPORT / "fig2_threshold.csv")
    pts = read_csv(REPORT / "fig2_points.csv")
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.9))
    for d, st in DUR_STYLE.items():
        rs = [r for r in rows if int(r["duration"]) == d]
        xs, ys = [float(r["net_care"]) for r in rs], [float(r["retirement_assets_2041_12"]) for r in rs]
        ax.plot(xs, ys, color=st["color"], linestyle=st["linestyle"], linewidth=1.1,
                label=f"돌봄 {d}개월 (●충족 ○미충족)")
        for ok in (True, False):
            sel = [(x, y) for i, (x, y, r) in enumerate(zip(xs, ys, rs)) if _b(r["goals_met"]) == ok and i % 4 == 0]
            ax.plot([p[0] for p in sel], [p[1] for p in sel], linestyle="none", marker=st["marker"], color=st["color"],
                    markerfacecolor=st["color"] if ok else "white", markersize=3.8)
    t36 = facts["threshold"]["36개월"]
    ax.axvline(t36, color="#000000", linewidth=1.0)
    lo, hi = ax.get_ylim()
    ax.text(t36 + 3, lo + (hi - lo) * 0.36, f"임계점 {t36}만원\n(36개월)", fontsize=7.5)
    for p in pts:
        x, y = float(p["net_care"]), float(p["retirement_assets_2041_12"])
        ax.plot([x], [y], marker=POINT_MARK[p["id"]], color="#000000", markerfacecolor="#ffffff", markersize=7,
                linestyle="none")
        dx, dy = POINT_OFFSET[p["id"]]
        ax.annotate(f"{p['label']} {x:,.1f}", (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=7,
                    ha="right" if dx < 0 else "left")
    ax.set_xlabel("월 순돌봄비 (돌봄 시작연도, 매년 3% 증가, 만원)")
    ax.set_ylabel("2041-12 은퇴자산 (세후 가용, 만원)")
    _money_axis(ax)
    ax.set_title("월 순돌봄비와 2041-12 은퇴자산 — 금액 임계점", fontsize=10)
    ax.legend(fontsize=7, loc="lower left", frameon=False)
    return _save(fig, "fig2_threshold")


def fig3(facts: dict) -> str:
    rows = read_csv(REPORT / "fig3_quit_timing.csv")
    q = facts["s8"]["earliest_quit"]
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.6))
    xs = [_x(r["quit_month"]) for r in rows]
    ax.plot(xs, [float(r["retirement_assets_2041_12"]) for r in rows], color="#000000", linewidth=1.0)
    for ok, mk, lab in ((True, "o", "목표 충족"), (False, "x", "목표 미충족")):
        sel = [r for r in rows if _b(r["goals_met"]) == ok]
        ax.plot([_x(r["quit_month"]) for r in sel], [float(r["retirement_assets_2041_12"]) for r in sel],
                linestyle="none", marker=mk, markersize=3.2, color="#000000",
                markerfacecolor="#000000" if ok else "none", label=lab)
    ax.step(xs, [float(r["retirement_target_2041_12"]) for r in rows], where="post", color="#777777",
            linestyle="--", linewidth=0.9, label="2041-12 은퇴목표")
    ax.axvline(_x(q["care_end_month"]), color="#0072B2", linestyle=":", linewidth=1.1)
    ax.axvline(_x(q["value"]), color="#D55E00", linestyle="-", linewidth=1.1)
    top = ax.get_ylim()[1]
    marks = sorted([(_x(q["care_end_month"]), f"돌봄 종료\n{q['care_end_month']}"),
                    (_x(q["value"]), f"퇴직 시점 임계점\n{q['value']}")])
    for (x, label), ha, dx in zip(marks, ("right", "left"), (-0.1, 0.1)):  # 이른 선은 왼쪽, 늦은 선은 오른쪽에 라벨
        ax.text(x + dx, top * 0.85, label, fontsize=7, ha=ha)
    ax.set_xlabel("부인 근로 마지막 달 (퇴직월)")
    ax.set_ylabel("2041-12 은퇴자산 (만원)")
    _money_axis(ax)
    ax.set_title("부인 간병퇴직 시점별 2041-12 은퇴자산 (돌봄비 S8 구조 고정)", fontsize=10)
    ax.legend(fontsize=7, loc="lower right", frameon=False)
    return _save(fig, "fig3_quit_timing")


def fig4(facts: dict) -> str:
    rows = read_csv(REPORT / "fig4_s1_vs_s8.csv")
    fig, axes = plt.subplots(1, 4, figsize=(WIDTH_IN, 3.0))
    ids = ("S1", "A7", "A8", "S8")
    for ax, r in zip(axes, rows):
        vals = [float(r[i]) for i in ids]
        bars = ax.bar(list(ids), vals, color=["#ffffff", "#e6e6e6", "#cfcfcf", "#999999"], edgecolor="#000000",
                      hatch=["//", "\\\\", "xx", ".."], linewidth=0.8)
        for b, v in zip(bars, vals):
            d = 1 if abs(v) < 1000 else 0
            ax.annotate(f"{v / 1e4:,.2f}억" if abs(v) >= 1e4 else f"{v:,.{d}f}", (b.get_x() + b.get_width() / 2, v),
                        xytext=(0, 3 if v >= 0 else -9), textcoords="offset points", ha="center", fontsize=5.5)
        ax.axhline(0, color="#000000", linewidth=0.6)
        ax.set_title(r["label"], fontsize=7.5)
        ax.tick_params(labelsize=7)
        _money_axis(ax)
        ax.margins(y=0.18)
    axes[0].set_ylabel("만원")
    fig.suptitle("부인 근로 유지 방식별 비교: S1 계속 근무 · A7 가족돌봄휴직 · A8 근로시간 단축 · S8 간병퇴직", fontsize=9)
    return _save(fig, "fig4_s1_vs_s8")


def fig5(facts: dict) -> str:
    rows = sorted(read_csv(REPORT / "fig5_sensitivity.csv"), key=lambda r: abs(int(r["change"])))
    base = int(rows[0]["base_threshold"])
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.4))
    ys = range(len(rows))
    ch = [int(r["change"]) for r in rows]
    ax.barh(list(ys), ch, color=["#ffffff" if c >= 0 else "#bbbbbb" for c in ch], edgecolor="#000000",
            hatch=["//" if c >= 0 else ".." for c in ch], linewidth=0.8)
    for y, r, c in zip(ys, rows, ch):
        ax.text(c + (1 if c >= 0 else -1), y, f"{r['threshold']} ({c:+d})" if c else f"{r['threshold']} (0)",
                va="center", ha="left" if c >= 0 else "right", fontsize=7)
    ax.set_yticks(list(ys))
    ax.set_yticklabels([r["label"] for r in rows], fontsize=7.5)
    ax.axvline(0, color="#000000", linewidth=0.8)
    lim = max(abs(c) for c in ch) + 10
    ax.set_xlim(-lim, lim)
    ax.set_xlabel(f"금액 임계점 변화 (만원, 기준 {base}만원 · 36개월)")
    ax.grid(True, axis="x", color="#dddddd", linewidth=0.5)
    ax.set_title("가정 민감도 — 금액 임계점 토네이도", fontsize=10)
    return _save(fig, "fig5_sensitivity")


def fig6(facts: dict) -> str:
    rows = read_csv(REPORT / "fig6_extraction.csv")
    m4 = facts["m4"]
    status = rows[0]["final_status"]
    ho = m4.get("holdout")
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 5.4 if ho else 4.4))
    ys = [y * 1.0 for y in range(len(rows))][::-1]
    series = [("original_pct", "개발 ① 원래 (정답 v4)", dict(color="#555555", edgecolor="#000000")),
              ("adjusted_pct", "개발 ② 보정 (채점 기준)", dict(color="#ffffff", edgecolor="#000000", hatch="///")),
              ("final_pct", f"개발 ③ 최종 (정답 v5, {status})", dict(color="#bbbbbb", edgecolor="#000000", hatch=".."))]
    if ho:
        series.append(("holdout_pct", f"미공개 H01~H06 (1회, {ho['holdout']['n_items']}항목)",
                       dict(color="#ffffff", edgecolor="#000000", linewidth=1.4)))
    h = 0.84 / len(series)
    for j, (col, label, style) in enumerate(series):
        off = ((len(series) - 1) / 2 - j) * h
        style = {"linewidth": 0.6, **style}
        pts = [(y, float(r[col])) for y, r in zip(ys, rows) if r[col] != ""]
        ax.barh([y + off for y, _ in pts], [v for _, v in pts], height=h, label=label, **style)
        for y, val in pts:
            ax.text(val + 0.8, y + off, f"{val:.1f}", va="center", fontsize=5.5)
        if col == "holdout_pct":
            for y, r in zip(ys, rows):
                if r[col] == "":
                    ax.text(1, y + off, "미공개: 정답 미기재로 미평가", va="center", fontsize=5.2, color="#555555")
    ax.set_yticks(ys)
    ax.set_yticklabels([r["label"] for r in rows], fontsize=7.5)
    ax.set_xlim(0, 150)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("%")
    ax.grid(True, axis="x", color="#dddddd", linewidth=0.5)
    ax.legend(fontsize=6.5, loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2, frameon=False)
    o = m4["overall"]
    box = (f"잘못된 확정률\n개발 ①②③ {o['false_confirmation_rate'] * 100:.1f}%\n(미확정 {o['n_gold_unconfirmed']}항목 중 0)")
    if ho:
        hd = {d["key"]: d["holdout"] for d in ho["dimensions"]}
        box += (f"\n미공개 {hd['false_confirmation_rate'] * 100:.1f}%\n(미확정 {ho['holdout']['n_unconfirmed']}항목 중 "
                f"{ho['holdout']['n_false_confirm']})")
    box += f"\n\n개발 근거 없는 숫자\n{m4['unsupported_numbers']}건"
    ax.text(0.985, 0.62, box,
            transform=ax.transAxes, ha="right", va="center", fontsize=7.5, fontweight="bold", linespacing=1.3,
            bbox=dict(boxstyle="round", facecolor="#ffffff", edgecolor="#000000", linewidth=0.8))
    ax.set_title(f"AI 상담정보 추출 — 개발셋 ①②③ (상담 {m4['n_answers']}건, 정답 {o['n_gold_items']}항목)"
                 + (f" vs 미공개 ({ho['holdout']['n_consultations']}건)" if ho else ""), fontsize=9)
    return _save(fig, "fig6_extraction")


FIGS = (fig1, fig1_cma, lambda f: fig1_cma(f, wide=True), fig2, fig3, fig4, fig5, fig6)


def draw_all(facts: dict) -> list[str]:
    setup_font()
    return [f(facts) for f in FIGS]
