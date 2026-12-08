"""은퇴자금 몬테카를로(실질, 2026년 원화 가치, 단위 만원)"""
import numpy as np
from model import Sim, Assump, ym_idx

INFL = 0.025
A_VAL = 319.0          # 2026 A값(전체가입자 평균소득월액) 추정 — 2025년 3,089,062원에서 3.3% 상승 가정
def nps_monthly(B_real, months, alpha=1.29):
    """국민연금 기본연금액(실질, 월) ≈ α(A+B)(1+0.05·(P−240)/12)/12  (소득대체율 43% → α=1.29)"""
    annual = alpha * (A_VAL + B_real) * (1 + 0.05 * (months - 240) / 12)
    return annual / 12

def nps_estimates():
    # 남편: 2020.3 입사~2054.12(60세) = 418개월, 육아휴직 6개월 납부예외 → 412, B(생애평균 실질) ≈ 430
    h = nps_monthly(430, 412)
    # 아내: 2019.3~2056.12 = 454개월, 육아휴직 12개월 납부예외 → 442 + 출산크레딧 12 = 454, B ≈ 410
    w = nps_monthly(410, 454)
    return h, w

def flows_from_sim(sim):
    """연도별 은퇴재원 실질 기여액: DC 부담금 + 연금저축 + 장기투자(권고)"""
    yrs = {}
    for r in sim.rows:
        y = int(r["ym"][:4])
        c = r["dc_c"] + r["contrib"].get("연금저축_h", 0) + r["contrib"].get("연금저축_w", 0) + r["contrib"].get("장기투자", 0)
        yrs[y] = yrs.get(y, 0) + c
    # 청년미래적금 만기금 → 장기투자 편입(권고)
    for r in sim.rows:
        for l in r["log"]:
            if "청년미래적금 만기" in l:
                y = int(r["ym"][:4]); amt = float(l.split(") ")[1].split(" ")[0]); yrs[y] += amt
    return {y: v / (1 + INFL) ** (y - 2026) for y, v in yrs.items()}

def withdraw_need(year, nps_h, nps_w, shock_nps=1.0):
    ah = year - 1994; aw = year - 1996
    if year <= 2054: return 0.0
    if year <= 2056: return 0.0                       # 아내 근로소득(실질 약 440/월)으로 생활비 충당
    need = 400 if ah < 75 else (330 if ah < 85 else 280)
    pen = (nps_h if ah >= 65 else 0) + (nps_w if aw >= 65 else 0)
    gap = max(need - pen * shock_nps, 0) * 12
    if ah == 85: gap += 10000                          # 간병·장기요양 예비 1억(실질)
    return gap * 1.05                                  # 연금소득세 등 gross-up

def run(scen="REC", n=10000, mu_acc=0.031, sd_acc=0.10, mu_dec=0.023, sd_dec=0.07,
        shock_nps=1.0, early_ret=None, seed=7, akw=None):
    rng = np.random.default_rng(seed)
    A = Assump(**(akw or {}))
    sim = Sim(scen, A, house="B" if scen == "REC" else "A").run((2054, 12))
    fl = flows_from_sim(sim)
    if scen == "SQ":
        # 현행: DC 원리금보장 + 예적금 누적(실질 수익 0.5%, 변동성 1%)
        mu_acc, sd_acc, mu_dec, sd_dec = 0.007, 0.01, 0.007, 0.01
        # 은퇴재원 = DC + 유동성 순증(음수면 차감)
        prev = None; fl = {}
        for r in sim.rows:
            y = int(r["ym"][:4])
            fl[y] = fl.get(y, 0) + r["dc_c"]
        liq = {int(r["ym"][:4]): r["cash"] + r["saving"] for r in sim.rows if r["ym"].endswith("12")}
        base_liq = 0
        for y in sorted(liq):
            d = liq[y] - (liq.get(y - 1, 1500 + 1100))
            fl[y] += d
        fl = {y: v / (1 + INFL) ** (y - 2026) for y, v in fl.items()}
    nps_h, nps_w = nps_estimates()
    W0 = 2100.0
    wife_db_real = (4600 / 12) * (1.01 ** 30) * 37.8
    years = list(range(2027, 2092))
    W = np.full(n, W0)
    alive = np.ones(n, bool)
    depl_year = np.full(n, 9999)
    path_pct = []
    w_at_ret = None
    for y in years:
        acc = y <= 2056
        mu, sd = (mu_acc, sd_acc) if acc else (mu_dec, sd_dec)
        r = rng.normal(mu, sd, n)
        c = fl.get(y, 0.0)
        if early_ret and y > early_ret and y <= 2054:
            c = 0.0                                     # 조기퇴직: 이후 기여 중단
        if y == 2056: c += wife_db_real
        need = withdraw_need(y, nps_h, nps_w, shock_nps)
        if early_ret and early_ret < y <= 2056:
            need += (400 * 12 if y <= 2054 else 0) * 0.5   # 조기퇴직 기간 생활비 절반 인출(아내 소득 일부 충당)
        W = W * (1 + r) + c - need
        newly = (W < 0) & alive
        depl_year[newly] = y; alive &= ~newly
        W = np.where(alive, W, 0)
        if y == 2054: w_at_ret = W.copy()
        path_pct.append((y, *np.percentile(W, [10, 25, 50, 75, 90])))
    succ_92 = float((depl_year > 2088).mean())     # 아내 92세
    succ_95 = float((depl_year > 2091).mean())     # 아내 95세
    return dict(scen=scen, nps_h=nps_h, nps_w=nps_w, succ_92=succ_92, succ_95=succ_95,
                ret_p10=float(np.percentile(w_at_ret, 10)), ret_p50=float(np.percentile(w_at_ret, 50)),
                ret_p90=float(np.percentile(w_at_ret, 90)), path=path_pct, contrib_total=sum(fl.values()))

if __name__ == "__main__":
    h, w = nps_estimates(); print("국민연금 실질 월액", round(h), round(w))
    for sc in ("SQ", "REC"):
        for lab, kw in [("기준", {}), ("국민연금-30%", dict(shock_nps=0.7)), ("남편55세퇴직", dict(early_ret=2049)),
                        ("수익률-1%p", dict(mu_acc=0.021, mu_dec=0.013) if sc == "REC" else dict(mu_acc=-0.003, mu_dec=-0.003)),
                        ("복합", dict(shock_nps=0.7, early_ret=2049, **(dict(mu_acc=0.021, mu_dec=0.013) if sc == "REC" else {})))]:
            r = run(sc, n=5000, **kw)
            print(sc, lab, f"성공확률(아내92) {r['succ_92']*100:5.1f}% (95) {r['succ_95']*100:5.1f}%  은퇴시점 p10/50/90 {r['ret_p10']:.0f}/{r['ret_p50']:.0f}/{r['ret_p90']:.0f}  기여합 {r['contrib_total']:.0f}")
