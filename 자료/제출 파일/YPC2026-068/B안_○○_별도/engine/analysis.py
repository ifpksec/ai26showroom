"""보고서 수치·차트 생성 (results.json + charts/*.png)"""
import json, copy
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from model import Sim, Assump, summary, EXP_SQ, EXP_REC, INS_SQ, INS_REC, ym_idx, pmt
from payroll import payroll
import retire_mc

OUT = "/home/claude/afpk/charts"
plt.rcParams.update({
    "font.family": "Noto Sans CJK KR", "font.size": 9.5, "axes.edgecolor": "#c9c8c3",
    "axes.labelcolor": "#52514e", "xtick.color": "#52514e", "ytick.color": "#52514e",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#ecebe7",
    "grid.linewidth": 0.8, "figure.facecolor": "#ffffff", "axes.facecolor": "#ffffff",
    "axes.titleweight": "bold", "axes.titlesize": 11, "axes.titlecolor": "#0b0b0b", "legend.frameon": False,
})
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"
GRAY, INK, INK2 = "#9b9a94", "#0b0b0b", "#52514e"
R = {}
INFL = 0.025

def real(v, ym):
    y, m = int(ym[:4]), int(ym[5:7])
    t = (y - 2026) + (m - 10) / 12
    return v / (1 + INFL) ** t

def save(fig, name):
    fig.savefig(f"{OUT}/{name}.png", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)

A = Assump()
SQ = Sim("SQ", A, house="A").run()
RC = Sim("REC", A, house="B").run()
rows_sq = {r["ym"]: r for r in SQ.rows}
rows_rc = {r["ym"]: r for r in RC.rows}

# ---------------------------------------------------------------- 1. 급여·재무상태표
p_h, p_w = payroll(4800), payroll(4600)
R["payroll"] = {"h": p_h, "w": p_w, "net_total_month": p_h["net_month"] + p_w["net_month"]}
car_bal0 = Sim("SQ", A).car_bal
bs_assets = [
    ("현금성", "CMA·보통예금", 1500), ("현금성", "자유적금(만기 2027.3)", 1100), ("현금성", "정기예금(만기 2027.1, 3.3%)", 3000),
    ("투자", "국내 개별주(2차전지 3종목)", 1150), ("투자", "해외 개별주(빅테크 2종목)", 620), ("투자", "가상자산", 300),
    ("준비", "주택청약(남 2016.5~, 월2만)", 280), ("준비", "주택청약(여 2021.3~, 월10만)", 600),
    ("노후", "남 DC형 퇴직연금(원리금보장 100%)", 2100), ("노후", "여 DB형 퇴직급여 추계액", round(4600 / 12 * 7.6)),
    ("사용", "전세보증금(동래구 84㎡)", 24000), ("사용", "자동차(2025년식)", 2300)]
bs_liab = [("전세자금대출(HF보증, 변동 4.30%, 만기 2028.3)", 16000), ("자동차 할부(5.9%, 잔여 30회)", round(car_bal0)),
           ("학자금대출(1.7%)", 420), ("신용카드 리볼빙(16.9%)", 180)]
TA = sum(v for *_, v in bs_assets); TL = sum(v for _, v in bs_liab)
R["bs"] = dict(assets=bs_assets, liab=bs_liab, TA=TA, TL=TL, NW=TA - TL)
fin_assets = 1500 + 1100 + 3000 + 1150 + 620 + 300 + 880
risky = 1150 + 620 + 300

# ---------------------------------------------------------------- 2. 현금흐름
net_m = R["payroll"]["net_total_month"]
debt_sq = 16000 * 0.043 / 12 + Sim("SQ", A).car_pmt + 15 + 180 * 0.169 / 12
living_sq = sum(EXP_SQ.values()); living_rc = sum(EXP_REC.values())
sav_sq = 70 + 30 + 12
cons_sq = living_sq + INS_SQ + debt_sq
R["cf"] = dict(net=net_m, living_sq=living_sq, living_rc=living_rc, ins_sq=INS_SQ, ins_rc=INS_REC, debt_sq=debt_sq,
               debt_rc=(16000 - 3000) * 0.0455 / 12 + Sim("SQ", A).car_pmt + 15, sav_sq=sav_sq,
               leak=net_m - cons_sq - sav_sq, exp_sq=EXP_SQ, exp_rc=EXP_REC)
R["ratios"] = [
    dict(name="비상예비자금지표", formula="현금성자산(CMA) ÷ 월 총지출", val=1500 / cons_sq, unit="개월", guide="3~6개월(출산 앞둔 맞벌이 6개월)", ok=False),
    dict(name="저축성향", formula="월 저축·투자 ÷ 월 가처분소득", val=sav_sq / net_m * 100, unit="%", guide="20~30% 이상", ok=False),
    dict(name="소비성부채 상환비율", formula="(차할부+학자금+리볼빙) ÷ 월 가처분소득", val=(Sim("SQ", A).car_pmt + 15 + 2.5) / net_m * 100, unit="%", guide="20% 이하", ok=True),
    dict(name="총부채상환비율", formula="월 부채상환액 ÷ 월 세전소득", val=debt_sq / (9400 / 12) * 100, unit="%", guide="28~36% 이하", ok=True),
    dict(name="총부채부담률", formula="총부채 ÷ 총자산", val=TL / TA * 100, unit="%", guide="40% 이하", ok=False),
    dict(name="위험자산 집중도", formula="단일 테마(2차전지) ÷ 위험자산", val=1150 / risky * 100, unit="%", guide="단일 테마 20% 이하", ok=False),
    dict(name="노후준비 운용", formula="퇴직연금 중 실적배당 비중 / 개인연금", val=0, unit="%", guide="장기 운용 위험자산 50~70%", ok=False),
    dict(name="보험료 부담률", formula="월 보험료 ÷ 월 가처분소득", val=INS_SQ / net_m * 100, unit="%", guide="6~10% 이내(보장 적정성 별도)", ok=True),
]

# ---------------------------------------------------------------- 3. 주택전략 비교
hs = {}
for g in (-0.01, 0.0, 0.015, 0.03):
    for h in ("A", "A2", "B"):
        s = Sim("REC", Assump(house_g=g), house=h).run((2040, 12))
        rr = {r["ym"]: r for r in s.rows}
        hs[f"{g}_{h}"] = dict(g=g, h=h, nw35=rr["2035-12"]["networth"], nw40=rr["2040-12"]["networth"],
                              hc=s.housing_cost_cum, minliq=s.min_liquid[0], minym=f"{s.min_liquid[1][0]}.{s.min_liquid[1][1]}",
                              buy=s.buy_info)
# 손익분기 집값상승률 (A2 vs B, NW2035)
def nw35(g, h):
    s = Sim("REC", Assump(house_g=g), house=h).run((2035, 12)); return s.rows[-1]["networth"]
lo, hi = 0.0, 0.06
for _ in range(25):
    mid = (lo + hi) / 2
    if nw35(mid, "A2") > nw35(mid, "B"): hi = mid
    else: lo = mid
R["breakeven_g"] = (lo + hi) / 2
R["housing"] = hs
# 스트레스: 권고안(B)
def stress(**kw):
    a = Assump(**{k: v for k, v in kw.items() if k in Assump.__dataclass_fields__})
    s = Sim("REC", a, house="B")
    if "income_cut" in kw:
        import model
        orig = model.SALARY0["h"]; model.SALARY0["h"] = orig * (1 - kw["income_cut"])
        s = Sim("REC", a, house="B").run((2035, 12)); model.SALARY0["h"] = orig
    else:
        s.run((2035, 12))
    rr = {r["ym"]: r for r in s.rows}
    return dict(minliq=s.min_liquid[0], minym=f"{s.min_liquid[1][0]}.{s.min_liquid[1][1]:02d}", nw35=rr["2035-12"]["networth"],
                short=s.buy_info["shortfall"] if hasattr(s, "buy_info") else None)
R["stress"] = {
    "기준": stress(),
    "전세·주담대 금리 +1%p": stress(jeonse_rate={k: v + 0.01 for k, v in Assump().jeonse_rate.items()}, newborn_rate=0.026, after_special=0.055),
    "남편 소득 -20%(2027~)": stress(income_cut=0.2),
    "집값 +3%/년": stress(house_g=0.03),
    "출산 1년 지연(2029.5)": stress(birth=(2029, 5)),
}

# ---------------------------------------------------------------- 4. 절세 효과표 (2027 귀속 기준)
tax = [
    ("연금저축 세액공제(남, 연300)", 300 * 0.165), ("연금저축 세액공제(여, 연300)", 300 * 0.165),
    ("청약 소득공제(남, 연120×40%)", 120 * 0.4 * 0.165), ("청약 소득공제(여, 연120×40%)", 120 * 0.4 * 0.165),
    ("신용→체크카드 결제 전환(부부)", 37.4), ("ISA 비과세(서민형, 이자 약 130만)", 130 * 0.154),
]
R["tax"] = dict(items=tax, annual=sum(v for _, v in tax), once=[("결혼세액공제(2026 혼인신고, 50×2)", 100),
             ("출산·입양 세액공제(첫째)", 30), ("자녀 기본공제(150×16.5%)", 24.75), ("산후조리원 의료비 세액공제", 9.5)])

# ---------------------------------------------------------------- 5. 보장 니즈 (2030.4 매수 직후)
r30 = rows_rc["2030-04"]
mort = r30["mort"]; liq = r30["liquid"]; dc30 = r30["dc"]
needs_h = dict(주담대상환=mort, 장례정리=1000, 자녀교육=4500, 비상예비=2000, 유족생활비부족=(350 - (371 * 0.8 + 42)) * 12 * 20)
have_h = dict(유동자산=liq, DC적립금=dc30, 종신감액완납추정=4500)
needs_w = dict(주담대상환=mort, 장례정리=1000, 자녀교육=4500, 비상예비=2000, 돌봄대체비용=100 * 12 * 5)
have_w = dict(유동자산=liq, DB퇴직급여=round(4600 / 12 * 11.0))
R["needs"] = dict(h=dict(need=needs_h, have=have_h, gap=sum(needs_h.values()) - sum(have_h.values())),
                  w=dict(need=needs_w, have=have_w, gap=sum(needs_w.values()) - sum(have_w.values())))

# ---------------------------------------------------------------- 6. 은퇴 MC
mc = {}
for lab, kw in [("기준", {}), ("국민연금 -30%", dict(shock_nps=0.7)), ("남편 55세 조기퇴직", dict(early_ret=2049)),
                ("실질수익률 -1%p", dict(mu_acc=0.021, mu_dec=0.013)), ("복합(위 3개 동시)", dict(shock_nps=0.7, early_ret=2049, mu_acc=0.021, mu_dec=0.013))]:
    rec = retire_mc.run("REC", n=10000, **kw)
    kw_sq = {k: v for k, v in kw.items() if k in ("shock_nps", "early_ret")}
    sq = retire_mc.run("SQ", n=2000, **kw_sq)
    mc[lab] = dict(rec_succ=rec["succ_95"], sq_succ=sq["succ_95"], rec_p50=rec["ret_p50"], rec_p10=rec["ret_p10"],
                   rec_p90=rec["ret_p90"], sq_p50=sq["ret_p50"])
    if lab == "기준": base_rec, base_sq = rec, sq
R["mc"] = mc; R["nps"] = dict(h=base_rec["nps_h"], w=base_rec["nps_w"])

# ---------------------------------------------------------------- 7. 순자산·분해
def nwr(rows, ym): return real(rows[ym]["networth"], ym)
R["nw"] = {ym: dict(sq=nwr(rows_sq, ym), rc=nwr(rows_rc, ym)) for ym in ("2027-12", "2030-12", "2035-12", "2045-12", "2054-12")}
months_to35 = [r for r in RC.rows if r["ym"] <= "2035-12"]
sq_to35 = [r for r in SQ.rows if r["ym"] <= "2035-12"]
spend_save = sum(rs["living"] + rs["ins"] - rr["living"] - rr["ins"] for rs, rr in zip(sq_to35, months_to35))
int_save = sum(rs["interest"] for rs in sq_to35) - sum(rr["interest"] for rr in months_to35)
tax_save = (sum(float(l.split()[2]) for r in months_to35 for l in r["log"] if l.startswith("연말정산"))
            - sum(float(l.split()[2]) for r in sq_to35 for l in r["log"] if l.startswith("연말정산")))   # 제안안 환급 − 현행 환급(주택자금 공제 포함)
R["decomp35"] = dict(spend=spend_save, interest=int_save, tax=tax_save,
                     total_nominal=rows_rc["2035-12"]["networth"] - rows_sq["2035-12"]["networth"])
R["summary_sq"] = summary(SQ); R["summary_rc"] = summary(RC)
R["buy_sq"] = SQ.buy_info; R["buy_rc"] = RC.buy_info
R["child_acct_2041"] = rows_rc["2041-12"]["port"] * 0 + [r for r in RC.rows if r["ym"] == "2041-12"][0].get("networth") * 0 + RC.child_acct
# 자녀계좌 13세 시점 값
s_tmp = Sim("REC", A, house="B").run((2041, 5)); R["child_acct_13"] = s_tmp.child_acct
R["edu_need_2046"] = 4000 * (1.03 ** 20)

# ---------------------------------------------------------------- CHARTS
# C1 현금흐름 재구조화 (월, 만원)
cats = [("주거·관리", ["관리비공과금"]), ("식생활", ["식료품", "외식배달"]), ("교통", ["차량유지"]), ("통신·구독", ["통신", "구독"]),
        ("의류·생활", ["의류미용", "생활용품"]), ("가족·경조", ["양가용돈", "경조사"]), ("여가·기타", ["여가취미", "기타", "비정기_월환산"])]
fig, ax = plt.subplots(figsize=(7.2, 3.4))
labels = [c for c, _ in cats] + ["보험료"]
vs = [sum(EXP_SQ[k] for k in ks) for _, ks in cats] + [INS_SQ]
vr = [sum(EXP_REC[k] for k in ks) for _, ks in cats] + [INS_REC]
x = np.arange(len(labels)); w = 0.38
ax.bar(x - w / 2 - 0.01, vs, w, color=ORANGE, label=f"현행 합계 {sum(vs):.0f}만원")
ax.bar(x + w / 2 + 0.01, vr, w, color=BLUE, label=f"권고 합계 {sum(vr):.0f}만원")
for i, (a, b) in enumerate(zip(vs, vr)):
    if a - b >= 3: ax.text(i + w / 2, b + 2, f"−{a-b:.0f}", ha="center", va="bottom", fontsize=8, color=INK2)
ax.set_xticks(x, labels); ax.set_ylabel("월 지출(만원, 대출상환 제외)"); ax.grid(axis="x", visible=False)
ax.set_title(f"생활비·보험료 재구조화: 월 −{sum(vs)-sum(vr):.0f}만원 (가치 지출은 유지)", loc="left")
ax.legend(loc="upper right", ncol=2)
save(fig, "c1_cashflow")

# C2 유동성 경로
fig, ax = plt.subplots(figsize=(7.2, 3.3))
xs = [r["ym"] for r in SQ.rows if r["ym"] <= "2031-12"]
ax.plot(range(len(xs)), [rows_sq[y]["liquid"] for y in xs], color=ORANGE, lw=2, label="현행(2028.3 전세 만기 때 은행 대출로 바로 매수)")
ax.plot(range(len(xs)), [rows_rc[y]["liquid"] for y in xs], color=BLUE, lw=2, label="권고(전세 갱신 → 2030.3 신생아 특례대출로 매수)")
ax.axhline(0, color=INK2, lw=0.8)
for ym, txt in (("2028-03", "현행 매수"), ("2028-05", "출산"), ("2030-03", "권고 매수")):
    i = xs.index(ym); ax.axvline(i, color=GRAY, lw=0.8, ls=(0, (3, 3)))
    ax.text(i + 0.6, ax.get_ylim()[1] * 0.93 if txt != "출산" else ax.get_ylim()[1] * 0.80, txt, fontsize=8, color=INK2)
ticks = [i for i, y in enumerate(xs) if y.endswith("-01")]
ax.set_xticks(ticks, [xs[i][:4] for i in ticks]); ax.set_ylabel("유동성 자산(만원)")
ax.set_title("월별 유동성 경로: 현행은 육아휴직 중 2029년 상반기에 바닥", loc="left")
ax.legend(loc="lower left", fontsize=8.5)
save(fig, "c2_liquidity")

# C3 주택 전략 비교
fig, axs = plt.subplots(1, 2, figsize=(7.4, 3.2))
gs = (-0.01, 0.0, 0.015, 0.03); lab_g = ["−1%", "0%", "+1.5%", "+3%"]
cols = {"A": ORANGE, "A2": YELLOW, "B": BLUE}; names = {"A": "A: 2028.3 은행대출로 매수", "A2": "A′: 은행대출 매수→출산 후 특례대출 전환", "B": "B: 전세 갱신→2030.3 특례대출 매수(권고)"}
xg = np.arange(len(gs)); ww = 0.26
for j, h in enumerate(("A", "A2", "B")):
    axs[0].bar(xg + (j - 1) * (ww + 0.01), [hs[f"{g}_{h}"]["nw35"] / 10000 for g in gs], ww, color=cols[h], label=names[h])
    axs[1].bar(xg + (j - 1) * (ww + 0.01), [hs[f"{g}_{h}"]["minliq"] for g in gs], ww, color=cols[h])
axs[0].set_xticks(xg, lab_g); axs[1].set_xticks(xg, lab_g)
axs[0].set_xlabel("연간 집값 상승률 가정"); axs[1].set_xlabel("연간 집값 상승률 가정")
axs[0].set_title("2035년 말 순자산(억원, 명목)", loc="left", fontsize=10); axs[1].set_title("2026~30년 최저 유동성(만원)", loc="left", fontsize=10)
axs[0].set_ylim(4, 7.2); axs[1].axhline(0, color=INK2, lw=0.8)
for a in axs: a.grid(axis="x", visible=False)
fig.legend(loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.08), fontsize=7.4, columnspacing=1.0, handlelength=1.2)
fig.tight_layout()
save(fig, "c3_housing")

# C4 출산·육아기 월 소득 구성
fig, ax = plt.subplots(figsize=(7.2, 3.1))
win = [r for r in RC.rows if "2028-01" <= r["ym"] <= "2030-06"]
xi = np.arange(len(win))
a1 = np.array([r["inc_h"] for r in win]); a2 = np.array([r["inc_w"] for r in win]); a3 = np.array([r["gov"] for r in win])
ax.bar(xi, a1, 0.8, color=BLUE, label="남편 급여·휴직급여", edgecolor="white", linewidth=0.6)
ax.bar(xi, a2, 0.8, bottom=a1, color=AQUA, label="아내 급여·휴직급여", edgecolor="white", linewidth=0.6)
ax.bar(xi, a3, 0.8, bottom=a1 + a2, color=YELLOW, label="부모급여·아동수당", edgecolor="white", linewidth=0.6)
sq_win = [rows_sq[r["ym"]] for r in win]
ax.plot(xi, [r["inc_h"] + r["inc_w"] + r["gov"] for r in sq_win], color=ORANGE, lw=1.8, label="현행(남편 휴직 없음) 총수입")
tk = [i for i, r in enumerate(win) if r["ym"][-2:] in ("01", "07")]
ax.set_xticks(tk, [win[i]["ym"].replace("-", ".") for i in tk]); ax.grid(axis="x", visible=False)
ax.set_ylabel("월 수입(만원)"); ax.set_ylim(0, 900)
ax.set_title("출산·육아휴직기 월 수입: 6+6 순차 사용 시에도 감소폭 제한", loc="left")
ax.legend(loc="upper center", ncol=2, fontsize=8, bbox_to_anchor=(0.5, -0.12))
save(fig, "c4_leave")

# C5 순자산 전망(실질)
fig, ax = plt.subplots(figsize=(7.2, 3.2))
ys = [r["ym"] for r in RC.rows if r["ym"].endswith("-12")]
ax.plot([int(y[:4]) for y in ys], [nwr(rows_sq, y) / 10000 for y in ys], color=ORANGE, lw=2, label="현행 유지")
ax.plot([int(y[:4]) for y in ys], [nwr(rows_rc, y) / 10000 for y in ys], color=BLUE, lw=2, label="권고안")
for y in ("2035-12", "2054-12"):
    for rows, c, dy in ((rows_sq, ORANGE, -1.25), (rows_rc, BLUE, 0.55)):
        v = nwr(rows, y) / 10000
        ax.scatter([int(y[:4])], [v], s=22, color=c, zorder=3, edgecolor="white", linewidth=1)
        ax.text(int(y[:4]) + (0.4 if y == "2035-12" else -0.3), v + dy, f"{v:.1f}억", fontsize=8.5, color=INK,
                ha="left" if y == "2035-12" else "right")
ax.set_ylabel("순자산(억원, 2026년 실질가치)"); ax.set_title("순자산 전망(결정론적 기준 시나리오, 실질)", loc="left")
ax.legend(loc="upper left")
save(fig, "c5_networth")

# C6 은퇴 MC 팬차트
fig, ax = plt.subplots(figsize=(7.2, 3.3))
P = np.array([p[1:] for p in base_rec["path"]]); Y = [p[0] for p in base_rec["path"]]
ax.fill_between(Y, P[:, 0] / 10000, P[:, 4] / 10000, color=BLUE, alpha=0.15, lw=0, label="권고안 10~90 백분위")
ax.fill_between(Y, P[:, 1] / 10000, P[:, 3] / 10000, color=BLUE, alpha=0.28, lw=0, label="권고안 25~75 백분위")
ax.plot(Y, P[:, 2] / 10000, color=BLUE, lw=2, label="권고안 중앙값")
Ps = np.array([p[1:] for p in base_sq["path"]])
ax.plot(Y, Ps[:, 2] / 10000, color=ORANGE, lw=2, label="현행 유지(예금·원리금보장)")
ax.axvline(2054, color=GRAY, lw=0.8, ls=(0, (3, 3))); ax.text(2054.5, ax.get_ylim()[1] * 0.92, "남편 은퇴(60세)", fontsize=8, color=INK2)
ax.axvline(2059, color=GRAY, lw=0.8, ls=(0, (3, 3))); ax.text(2059.5, ax.get_ylim()[1] * 0.80, "국민연금 개시", fontsize=8, color=INK2)
ax.set_ylabel("노후 금융자산(억원, 실질)"); ax.set_title("은퇴자산 몬테카를로 10,000회: 기준 시나리오", loc="left")
ax.legend(loc="upper left", fontsize=8)
save(fig, "c6_mc")

# C7 로드맵(간트)
fig, ax = plt.subplots(figsize=(7.4, 3.6))
items = [
    ("현금흐름 재구조화·리볼빙 상환", "2026-11", "2027-01", BLUE), ("HUG 전세보증금반환보증 가입(기한 2027.3)", "2026-11", "2026-12", RED),
    ("예금 만기→전세대출 3,000 상환", "2027-01", "2027-02", BLUE), ("ISA(주택 착수금 버킷)", "2026-11", "2030-03", AQUA),
    ("연금저축·청약(드림) 납입", "2026-11", "2032-12", VIOLET), ("청년미래적금(3차 모집 가정)", "2027-06", "2030-06", YELLOW),
    ("임신·출산(2028.5 목표)", "2027-09", "2028-06", MAGENTA), ("아내 육아휴직 11개월(+1개월 분할)", "2028-07", "2029-06", AQUA),
    ("남편 육아휴직 6개월(6+6)", "2029-06", "2029-12", BLUE), ("전세 갱신(계약갱신청구권)", "2028-03", "2030-03", GRAY),
    ("신생아 특례대출로 주택 매수·특례금리 5년", "2030-03", "2032-12", GREEN)]
def mi(ym): return (int(ym[:4]) - 2026) * 12 + int(ym[5:7]) - 11
for i, (n, s, e, c) in enumerate(items[::-1]):
    ax.barh(i, mi(e) - mi(s), left=mi(s), color=c, height=0.62)
    ax.text(mi(s) - 0.6, i, n, ha="right", va="center", fontsize=8, color=INK)
ax.set_yticks([]); ax.set_xlim(-42, mi("2032-12") + 1)
tk = [mi(f"{y}-01") for y in range(2027, 2033)]
ax.set_xticks(tk, [str(y) for y in range(2027, 2033)]); ax.grid(axis="y", visible=False)
ax.spines["left"].set_visible(False)
ax.set_title("실행 로드맵 2026.11 ~ 2032", loc="left")
save(fig, "c7_roadmap")

json.dump(R, open("/home/claude/afpk/engine/results.json", "w"), ensure_ascii=False, indent=1, default=lambda o: str(o))
print(json.dumps({k: R[k] for k in ("breakeven_g", "stress", "nw", "decomp35", "needs", "mc", "nps", "tax", "child_acct_13", "edu_need_2046")}, ensure_ascii=False, indent=1, default=str)[:6000])
print("BS", R["bs"]["TA"], R["bs"]["TL"], R["bs"]["NW"])
for r in R["ratios"]: print(r["name"], round(r["val"], 1))
print("CF", {k: (round(v, 1) if isinstance(v, float) else v) for k, v in R["cf"].items() if not isinstance(v, dict)})
print("buy_sq", R["buy_sq"]); print("buy_rc", R["buy_rc"])
for k, v in hs.items(): print(k, round(v["nw35"]), round(v["minliq"]), v["minym"], round(v["hc"]))

# ---------------------------------------------------------------- 한글 차트용 데이터
_cd = {}
_cd["c1"] = dict(labels=[c for c, _ in cats] + ["보험료"],
                 sq=[round(sum(EXP_SQ[k] for k in ks), 1) for _, ks in cats] + [round(INS_SQ, 1)],
                 rc=[round(sum(EXP_REC[k] for k in ks), 1) for _, ks in cats] + [round(INS_REC, 1)])
_xs = [r["ym"] for r in SQ.rows if r["ym"] <= "2031-12"]
_cd["c2"] = dict(labels=[y.replace("-", ".") for y in _xs], sq=[round(rows_sq[y]["liquid"]) for y in _xs], rc=[round(rows_rc[y]["liquid"]) for y in _xs])
_gs = (-0.01, 0.0, 0.015, 0.03)
_cd["c3"] = dict(labels=["−1%", "0%", "1.5%", "3%"], **{h: [round(hs[f"{g}_{h}"]["nw35"] / 10000, 2) for g in _gs] for h in ("A", "A2", "B")},
                 minliq={h: [round(hs[f"{g}_{h}"]["minliq"]) for g in _gs] for h in ("A", "A2", "B")})
_P = np.array([p[1:] for p in base_rec["path"]]); _Ps = np.array([p[1:] for p in base_sq["path"]])
_cd["c6"] = dict(labels=[str(p[0]) for p in base_rec["path"]], p10=[round(v / 10000, 2) for v in _P[:, 0]], p50=[round(v / 10000, 2) for v in _P[:, 2]],
                 p90=[round(v / 10000, 2) for v in _P[:, 4]], sq50=[round(v / 10000, 2) for v in _Ps[:, 2]])
json.dump(_cd, open("/home/claude/afpk/engine/chart_data.json", "w"), ensure_ascii=False)
print("chart_data.json written")
