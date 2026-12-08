"""정우진·한소윤 부부 생애 재무 시뮬레이터 (월 단위, 명목 금액, 단위: 만원)
기준일 2026-10-17. 시뮬레이션 2026-11 ~ 2054-12.
시나리오
  SQ  : 현행 유지(재구조화 없음) + 전세 만기(2028.3) 즉시 은행 주담대 매수(A)
  REC : 권고안(현금흐름 재구조화·절세·보험 재설계·버킷 투자) + 전세 갱신 후 신생아 특례 매수(B, 2030.3)
보조 비교(주택 전략 3안): A(은행 매수), A2(은행 매수 후 출산 뒤 신생아특례 대환), B(갱신 후 특례 매수)
"""
import copy, json, math
from dataclasses import dataclass, field
from payroll import payroll

START = (2026, 11)
BASE_YM = (2026, 10)

def ym_add(ym, k):
    y, m = ym
    t = y * 12 + (m - 1) + k
    return (t // 12, t % 12 + 1)

def ym_idx(ym):            # months since 2026-10
    return (ym[0] - 2026) * 12 + (ym[1] - 10)

def pmt(principal, annual_rate, n_months):
    r = annual_rate / 12
    if r == 0: return principal / n_months
    return principal * r / (1 - (1 + r) ** -n_months)

@dataclass
class Assump:
    infl: float = 0.025
    wage_g: float = 0.035
    house_g: float = 0.015
    house_price_2026: float = 53000.0       # 동래·연제 84㎡ 준신축 목표 단지 시세(2026.10)
    cma: float = 0.025
    deposit: float = 0.030
    isa_safe: float = 0.033                  # ISA 내 예금·단기채 (비과세 400만 한도 내)
    cheong_gen: float = 0.023
    cheong_dream: float = 0.043
    youth_rate: float = 0.050                # 청년미래적금 은행 기본+우대 가정
    youth_match: float = 0.06                # 일반형 정부기여금
    port_ret: float = 0.056                  # 글로벌주식70/채권30 기대 명목수익률
    guaranteed: float = 0.032                # DC 원리금보장형
    theme_ret: float = 0.056                 # 개별주(기대수익 동일, 변동성↑)
    jeonse_rate: list = field(default_factory=lambda: {2026: 0.043, 2027: 0.0455, 2028: 0.0455, 2029: 0.044, 2030: 0.044})
    bank_mort: float = 0.049
    newborn_rate: float = 0.026              # 3.20(8,500만~1억·30년) -0.20(지방) -0.40(청약 10년↑)
    after_special: float = 0.045
    birth: tuple = (2028, 5)
    edu_extra: float = 0.0          # 사교육비 추가(7~18세, 월, 2026년 가치)
    care_amt: float = 0.0           # 부모 간병비 분담(월, 2026년 가치)
    care_start: tuple = (2042, 1)
    care_months: int = 60
    buy_B: tuple = (2030, 3)
    buy_A: tuple = (2028, 3)
    jeonse_end: tuple = (2028, 3)

SALARY0 = {"h": 4800.0, "w": 4600.0}
ORD_WAGE0 = {"h": 380.0, "w": 330.0}         # 통상임금(월)
SIXSIX = [250, 250, 300, 350, 400, 450]

# ---- 지출 (2026년 월 명목, 만원) ----
EXP_SQ = dict(관리비공과금=25, 식료품=70, 외식배달=65, 차량유지=35, 통신=18, 구독=9,
              의류미용=40, 생활용품=15, 양가용돈=40, 경조사=8, 여가취미=30, 기타=10,
              비정기_월환산=37.5)
EXP_REC = dict(관리비공과금=25, 식료품=65, 외식배달=40, 차량유지=33, 통신=10, 구독=4,
               의류미용=28, 생활용품=13, 양가용돈=40, 경조사=8, 여가취미=25, 기타=8,
               비정기_월환산=33.3)
INS_SQ = 31.0       # 남 종신 23 + 남 실손 1.6 + 여 실손 1.4 + 여 암 5
INS_REC = 16.1      # 종신 감액완납(0) + 남 정기 3억 5.0 + 여 정기 3.5억 3.5 + 실손 2.6(여 5세대 전환) + 여 암 5.0

def child_cost(age_m):
    a = age_m / 12
    if a < 1: return 80
    if a < 2: return 70
    if a < 7: return 60
    if a < 13: return 80
    if a < 19: return 120
    if a < 23: return 135      # 대학: 등록금 월환산 75 + 생활 60
    return 0

class Sim:
    def __init__(self, scen, A: Assump, house="B", log=False):
        self.s, self.A, self.house, self.log = scen, A, house, log
        self.rec = scen == "REC"
        # assets (2026-10-17)
        self.cash = 1500.0
        self.saving = 1100.0          # 자유적금 (만기 2027.3)
        self.deposit = 3000.0         # 정기예금 (만기 2027.1)
        self.theme = 1150.0           # 국내 개별주(평가액)
        self.us = 620.0               # 해외 개별주
        self.crypto = 300.0
        self.cheong = {"h": 280.0, "w": 600.0}
        self.dc = 2100.0
        self.db_accr_years = 7.6      # 아내 DB 근속
        self.psave = {"h": 0.0, "w": 0.0}
        self.isa = 0.0
        self.isa_basis = 0.0
        self.youth = {"h": 0.0, "w": 0.0}
        self.youth_paid = {"h": 0.0, "w": 0.0}
        self.port = 0.0               # 장기투자 포트폴리오(권고)
        self.child_acct = 0.0
        self.jeonse_dep = 24000.0
        self.house_val = 0.0
        # liabilities
        self.jeonse_loan = 16000.0
        r = 0.059 / 12
        self.car_bal = 2400 * (1 + r) ** 18 - pmt(2400, 0.059, 48) * ((1 + r) ** 18 - 1) / r
        self.car_pmt = pmt(2400, 0.059, 48)
        self.car_left = 30
        self.student = 420.0
        self.revolve = 180.0
        self.mort = 0.0; self.mort_rate = 0.0; self.mort_left = 0; self.mort_pmt = 0.0
        self.mort_start = None
        self.special_until = None
        self.events = []
        self.rows = []
        self.min_liquid = (1e9, None)
        self.tax_refund_due = 0.0
        self.housing_cost_cum = 0.0
        self.interest_cum = 0.0
        self._cur = dict(ym="", contrib={}, lv_h=False)
        self.hd_j = 0.0; self.hd_m = 0.0   # 주택자금 소득공제 대상: 전세대출 원리금 상환액, 주택담보대출 이자(연간 누적)

    # ------------------------------------------------------------------
    def salary(self, who, y):
        return SALARY0[who] * (1 + self.A.wage_g) ** max(0, y - 2026)

    def price(self, ym):
        t = ym_idx(ym) / 12
        return self.A.house_price_2026 * (1 + self.A.house_g) ** t

    def leave_income(self, who, ym):
        """육아휴직 등 비근로 기간 수입 반환: (is_leave, amount)"""
        b = self.A.birth
        y = ym[0]
        ow = ORD_WAGE0[who] * (1 + self.A.wage_g) ** max(0, y - 2026)
        if who == "w":
            # 출산전후휴가 90일: 2028.4~6 → 1~2개월 급여 100%(사업주), 3개월째 고용보험 상한 220
            mat = [ym_add(b, -1), b, ym_add(b, 1)]
            if ym in mat[:2]: return (False, None)       # 정상 급여로 처리
            if ym == mat[2]: return (True, min(ow, 220))
            start = ym_add(b, 2); n = 11 if self.rec else 12   # 권고: 11개월 + 잔여 1개월은 초등 입학기 분할 사용
        else:
            if not self.rec: return (False, None)       # 현행: 남편 휴직 계획 없음
            start = ym_add(b, 13); n = 6                # 2029.6~2029.11 (생후 18개월 이내)
        k = ym_idx(ym) - ym_idx(start)
        if 0 <= k < n:
            both = self.rec                              # 권고: 부모 모두 사용 → 6+6
            if both and k < 6: amt = min(ow, SIXSIX[k])
            elif k < 3: amt = min(ow, 250)
            elif k < 6: amt = min(ow, 200)
            else: amt = min(ow * 0.8, 160)
            return (True, max(amt, 70))
        return (False, None)

    def net_wage(self, who, ym):
        lv, amt = self.leave_income(who, ym)
        if lv: return amt, True
        p = payroll(self.salary(who, ym[0]), ym[0])
        return p["net_month"], False

    # ------------------------------------------------------------------
    def step(self, ym):
        A, y, m = self.A, ym[0], ym[1]
        infl = (1 + A.infl) ** (ym_idx(ym) / 12)
        log = []
        # --- 수입
        inc_h, lv_h = self.net_wage("h", ym)
        inc_w, lv_w = self.net_wage("w", ym)
        income = inc_h + inc_w
        # 정부지원
        b_idx = ym_idx(self.A.birth)
        age_m = ym_idx(ym) - b_idx
        gov = 0.0
        if age_m >= 0:
            if age_m < 12: gov += 100
            elif age_m < 24:
                home = (self.rec and ym_idx(ym) <= ym_idx((2029, 11))) or (not self.rec and ym_idx(ym) < ym_idx((2029, 7)))
                gov += 50 if home else 0
            if age_m < 13 * 12: gov += 10.5            # 아동수당(비수도권), 2030년 만13세 미만 확대 계획 반영
        income += gov
        # 연말정산 환급(2월)
        if m == 2 and self.tax_refund_due:
            income += self.tax_refund_due; log.append(f"연말정산 추가환급 {self.tax_refund_due:.0f}")
            self.tax_refund_due = 0.0

        # --- 지출
        exp_tbl = EXP_REC if self.rec else EXP_SQ
        living = sum(exp_tbl.values()) * infl
        ins = (INS_REC if (self.rec and ym_idx(ym) >= ym_idx((2027, 1))) else INS_SQ) * infl
        if self.rec and ym_idx(ym) >= ym_idx((2027, 1)): pass
        child = child_cost(age_m) * infl if age_m >= 0 else 0
        if age_m >= 0 and 7 * 12 <= age_m < 19 * 12: child += self.A.edu_extra * infl
        cs = ym_idx(self.A.care_start)
        if self.A.care_amt and cs <= ym_idx(ym) < cs + self.A.care_months: child += self.A.care_amt * infl
        one_off = 0.0
        if ym == self.A.birth:
            one_off += 300 * infl + 200 * infl - 200   # 산후조리원 + 출산준비(첫만남이용권 200 상계)
        if ym == (2035, 6): one_off += 3000 * infl      # 차량 교체(현금)
        # 부채 서비스
        debt = 0.0; interest = 0.0
        jr = A.jeonse_rate.get(y, 0.044)
        if self.jeonse_loan > 0:
            i = self.jeonse_loan * jr / 12; debt += i; interest += i; self.hd_j += i
            self.housing_cost_cum += i
        if self.car_left > 0:
            i = self.car_bal * 0.059 / 12
            princ = self.car_pmt - i
            self.car_bal -= princ; self.car_left -= 1
            debt += self.car_pmt; interest += i
            if self.car_left == 0: self.car_bal = 0
        if self.student > 0:
            i = self.student * 0.017 / 12
            pay = min(15, self.student + i)
            self.student -= pay - i; debt += pay; interest += i
            if self.student < 0.01: self.student = 0
        if self.revolve > 0:
            if self.rec and ym == START:
                self.cash -= self.revolve; log.append("리볼빙 180만원 즉시 상환"); self.revolve = 0
            else:
                i = self.revolve * 0.169 / 12; debt += i; interest += i   # 현행: 이자만 부담(잔액 롤오버)
        if self.mort > 0:
            r = self.mort_rate
            if self.special_until and ym_idx(ym) == ym_idx(self.special_until):
                self.mort_rate = r = A.after_special
                self.mort_pmt = pmt(self.mort, r, self.mort_left); log.append(f"특례기간 종료 → 금리 {r*100:.2f}%")
            i = self.mort * r / 12
            princ = self.mort_pmt - i
            self.mort -= princ; self.mort_left -= 1; self.hd_m += i
            debt += self.mort_pmt; interest += i; self.housing_cost_cum += i
            if self.mort_left <= 0 or self.mort < 0.01: self.mort = 0
        if self.house_val > 0:
            prop_tax = self.house_val * 0.0010 / 12      # 재산세 등 보유세 근사(공시가 반영)
            debt += prop_tax; self.housing_cost_cum += prop_tax

        outflow = living + ins + child + one_off + debt
        surplus = income - outflow

        # --- 저축/투자 배분
        contrib = {}
        def put(name, amt):
            nonlocal surplus
            surplus -= amt; contrib[name] = contrib.get(name, 0) + amt
        if self.rec:
            # 연금저축
            for who, lv in (("h", lv_h), ("w", lv_w)):
                if not lv: self.psave[who] += 25; put(f"연금저축_{who}", 25)
            # 청약(청년주택드림 전환) 각 10, 휴직 중 2
            for who, lv in (("h", lv_h), ("w", lv_w)):
                a = 2 if lv else 10
                self.cheong[who] += a; put(f"청약_{who}", a)
            # 청년미래적금 2027.6~2030.5 (3차 모집 가입 가정)
            if ym_idx((2027, 6)) <= ym_idx(ym) <= ym_idx((2030, 5)):
                for who in ("h", "w"):
                    a = 30
                    self.youth[who] += a; self.youth_paid[who] += a; put(f"청년미래적금_{who}", a)
            # 아동수당 → 자녀 명의 계좌
            if age_m >= 0 and age_m < 13 * 12:
                self.child_acct += 10.5; put("자녀계좌", 10.5)
            # 비상자금 목표
            ess = (living + ins + child + debt) * 6
            if self.house_val == 0:
                # 매수 전: 잉여 → 비상자금 목표 → ISA(주택 착수금)
                if surplus > 0:
                    need = max(0, ess - self.cash)
                    to_cash = min(surplus, need) if ym_idx(ym) >= ym_idx((2027, 6)) else min(surplus, need * 0.5)
                    self.cash += to_cash; surplus -= to_cash
                    room = 2000 - self._isa_year_contrib(y)
                    to_isa = max(0, min(surplus, room))
                    self.isa += to_isa; self.isa_basis += to_isa; surplus -= to_isa
                    contrib["ISA"] = contrib.get("ISA", 0) + to_isa
            else:
                if surplus > 0:
                    need = max(0, ess - self.cash)
                    to_cash = min(surplus, need); self.cash += to_cash; surplus -= to_cash
                    self.port += surplus; contrib["장기투자"] = surplus; surplus = 0
        else:
            # 현행: 적금 남 70 / 여 30 (휴직 시 여 중단), 청약 남2 여10
            sav = 70 + (0 if lv_w else 30)
            self.saving += sav; put("적금", sav)
            self.cheong["h"] += 2; self.cheong["w"] += (0 if lv_w else 10); put("청약", 2 + (0 if lv_w else 10))
        # 잔여 → CMA (음수면 CMA 인출)
        self.cash += surplus

        # --- 운용수익(월)
        self.cash *= 1 + A.cma / 12
        self.saving *= 1 + A.deposit / 12 * 0.846      # 이자소득세 15.4%
        if self.deposit: self.deposit *= 1 + 0.033 / 12 * 0.846
        self.isa *= 1 + A.isa_safe / 12
        for w in ("h", "w"):
            self.cheong[w] *= 1 + (A.cheong_dream if self.rec else A.cheong_gen) / 12
            self.psave[w] *= 1 + A.port_ret / 12
            self.youth[w] *= 1 + A.youth_rate / 12
        self.port *= 1 + A.port_ret / 12
        self.child_acct *= 1 + A.port_ret / 12
        self.theme *= 1 + A.theme_ret / 12
        self.us *= 1 + A.theme_ret / 12
        # DC: 사용자부담금 연봉의 1/12 (휴직 기간 제외)
        dc_c = 0.0 if lv_h else self.salary("h", y) / 12 / 12
        self.dc += dc_c
        self.dc *= 1 + (A.port_ret if self.rec else A.guaranteed) / 12
        if not lv_w: self.db_accr_years += 1 / 12

        # --- 이벤트
        self._events(ym, log, infl)

        # 연말정산 추가환급 산정(12월 → 다음해 2월 지급)
        if m == 12:
            self._cur = dict(ym=f"{y}-12", contrib=contrib, lv_h=lv_h)   # 12월분(아직 rows에 없음)도 연간 합계에 포함
            self.tax_refund_due += self._annual_tax_benefit(y) + self._housing_tax_benefit(y)
            self.hd_j = self.hd_m = 0.0

        liquid = self.cash + self.isa + self.saving + self.deposit
        if liquid < self.min_liquid[0] and ym_idx(ym) < ym_idx((2031, 1)):
            self.min_liquid = (liquid, ym)
        nw = self.networth()
        self.rows.append(dict(ym=f"{y}-{m:02d}", income=income, gov=gov, living=living, ins=ins, child=child,
                              debt=debt, interest=interest, one_off=one_off, contrib=contrib, cash=self.cash,
                              isa=self.isa, liquid=liquid, networth=nw, mort=self.mort, jeonse_loan=self.jeonse_loan,
                              house=self.house_val, dc_c=dc_c, port=self.port, psave=sum(self.psave.values()), dc=self.dc,
                              theme=self.theme+self.us+self.crypto, saving=self.saving, deposit=self.deposit, log=log, lv_h=lv_h, lv_w=lv_w, inc_h=inc_h, inc_w=inc_w))
        self.interest_cum += interest

    def _isa_year_contrib(self, y):
        return sum(r["contrib"].get("ISA", 0) for r in self.rows if r["ym"].startswith(str(y)))

    def _housing_tax_benefit(self, y):
        """주택자금 소득공제(남편=세대주, 모든 경로 공통): 주택임차차입금 원리금 40%(청약 공제와 합산 400 한도),
        장기주택저당차입금 이자(15년 이상·고정금리·비거치, 한도 2,000). 표준세액공제(13) 상실 반영."""
        if self.hd_j <= 0 and self.hd_m <= 0: return 0.0
        months = [r for r in self.rows if r["ym"].startswith(str(y))] + [self._cur]
        work = sum(1 for r in months if not r["lv_h"]) / 12 if months else 1.0
        sal = self.salary("h", y) * work
        if sal <= 240: return 0.0
        ch = sum(r["contrib"].get("청약_h", 0) for r in months) if self.rec else 24
        jd = min(0.4 * self.hd_j, max(0.0, 400 - 0.4 * min(ch, 300))) if self.hd_j > 0 else 0.0
        ded = min(jd + min(self.hd_m, 2000), 2000)
        d = 1 if y >= self.A.birth[0] else 0
        nt = 20.0 * work
        base = payroll(sal, y, nontax_month=nt, dependents=d)["total_tax"]
        new = payroll(sal, y, nontax_month=nt, dependents=d, extra_income_ded=ded, std_credit=False)["total_tax"]
        return max(base - new, 0.0)

    def _annual_tax_benefit(self, y):
        """권고안 추가 절세효과(현행 대비): 연금저축·청약 소득공제·결혼·출산 세액공제 등"""
        if not self.rec: return 0.0
        ben = 0.0
        months = [r for r in self.rows if r["ym"].startswith(str(y))] + [self._cur]
        for who in ("h", "w"):
            ps = sum(r["contrib"].get(f"연금저축_{who}", 0) for r in months)
            gross = self.salary(who, y) - 240
            rate = 0.165 if gross <= 5500 else 0.132
            ben += min(ps, 600) * rate
            ch = sum(r["contrib"].get(f"청약_{who}", 0) for r in months)
            if gross <= 7000 and self.house_val == 0:
                ben += min(ch, 300) * 0.40 * 0.165
        if y == 2026: ben += 100                              # 결혼세액공제 50×2 (2026 혼인신고)
        if y == self.A.birth[0]: ben += 30 + 150 * 0.165 + 9.5  # 출산세액공제(첫째)·자녀 기본공제·산후조리 의료비
        ben += 18.7 + 18.7 if y <= 2030 else 15               # 신용→체크카드 전환 효과(부부)
        return ben

    def _events(self, ym, log, infl):
        A = self.A
        if self.rec:
            if ym == (2026, 11):
                fee = 24000 * 0.00122 * (16 / 12)
                self.cash -= fee; log.append(f"HUG 전세보증금반환보증 가입(보증료 {fee:.0f})")
                # 개별주 정리: 국내 테마주 손절, 해외주식 이익실현(250만 공제 내), 코인 정리 → 장기포트/ISA
                proceeds = self.theme + self.us + self.crypto - 300 * 0.0  # 코인은 원금 손실 확정
                self.theme = self.us = self.crypto = 0
                self.isa += min(proceeds, 2000); self.isa_basis += min(proceeds, 2000)
                self.cash += max(0, proceeds - 2000)
                log.append(f"개별주·코인 정리 {proceeds:.0f} → ISA(주택 착수금 버킷)")
            if ym == (2027, 1):
                self.hd_j += self.deposit; self.jeonse_loan -= self.deposit; fee = self.deposit * 0.003
                log.append(f"정기예금 만기 {self.deposit:.0f} → 전세대출 부분상환(수수료 {fee:.0f})")
                self.cash -= fee; self.deposit = 0
            if ym == (2027, 3):
                room = 2000 - self._isa_year_contrib(2027)
                amt = min(self.saving, room); self.isa += amt; self.isa_basis += amt; self.cash += self.saving - amt
                log.append(f"자유적금 만기 {self.saving:.0f} → ISA"); self.saving = 0
            if ym == ym_add(A.birth, 0): log.append("첫째 출산 · 부모급여/아동수당/첫만남이용권 신청")
            if ym == A.jeonse_end and self.house == "B":
                inc = self.jeonse_dep * 0.05
                self._pay(inc); self.jeonse_dep += inc
                log.append(f"전세 계약갱신청구권 행사(보증금 +5% {inc:.0f})")
            if ym == (2030, 6):
                for w in ("h", "w"):
                    payout = self.youth[w] + self.youth_paid[w] * A.youth_match
                    self.port += payout; log.append(f"청년미래적금 만기({w}) {payout:.0f} → 자녀교육/장기투자")
                    self.youth[w] = 0
            if self.house == "B" and ym == A.buy_B: self._buy(ym, log, special=True)
            if self.house in ("A", "A2") and ym == A.buy_A: self._buy(ym, log, special=False)
            if self.house == "A2" and ym == ym_add(A.birth, 1) and self.mort > 0:
                elapsed = ym_idx(ym) - ym_idx(self.mort_start)
                fee = self.mort * 0.006 * max(0, 1 - elapsed / 36)
                new = min(self.mort, 40000, self.buy_info["price"] * 0.8)
                rest = self.mort - new
                self._pay(fee + rest)
                self.mort = new; self.mort_rate = A.newborn_rate; self.mort_left = 360 - elapsed
                self.mort_pmt = pmt(new, self.mort_rate, self.mort_left)
                self.special_until = ym_add(ym, 60)
                log.append(f"출산 후 신생아특례 대환 {new:.0f} @{A.newborn_rate*100:.2f}% (중도상환수수료 {fee:.0f})")
        else:
            if ym == (2027, 1):
                self.cash += self.deposit; log.append(f"정기예금 만기 {self.deposit:.0f} → 재예치 대기(CMA)"); self.deposit = 0
            if ym in [(2027, 3), (2028, 3), (2029, 3), (2030, 3)] and ym_idx(ym) < ym_idx(A.buy_A):
                pass
            if ym == A.buy_A: self._buy(ym, log, special=False)
        if self.rec and self.house == "A2":
            pass

    def _pay(self, amt):
        """현금 필요 시 CMA → ISA → 적금 → 예금 순 인출"""
        order = ("isa", "saving", "deposit", "cash") if self.rec else ("cash", "isa", "saving", "deposit")
        for attr in order:
            v = getattr(self, attr)
            take = min(v, amt)
            setattr(self, attr, v - take); amt -= take
            if amt <= 0: return 0
        self.cash -= amt   # 부족분 → 음수(유동성 부족 표시)
        return amt

    def _buy(self, ym, log, special):
        A = self.A
        P = self.price(ym)
        if special:
            loan = min(40000, P * 0.8)
            self.mort_rate = A.newborn_rate
            self.special_until = ym_add(ym, 60)
        else:
            loan = min(P * 0.8, 40000)
            self.mort_rate = A.bank_mort
        acq = max(P * 0.01 - 500, 0) + P * 0.001   # 취득세(1%) - 출산·양육 주택 감면 500(지특법 36조의5) + 지방교육세(0.1%)
        broker = P * 0.004
        misc = 100 + 800                          # 등기·법무 + 이사·수리
        need = P - loan + acq + broker + misc
        self.hd_j += self.jeonse_loan                  # 전세대출 원금 상환(보증금 반환분으로)
        back = self.jeonse_dep - self.jeonse_loan
        self.jeonse_dep = 0; self.jeonse_loan = 0
        self.cash += back
        # 현행: 적금도 매수자금으로 사용
        if not self.rec:
            self.cash += self.saving + self.theme + self.us + self.crypto
            self.saving = self.theme = self.us = self.crypto = 0
        short = self._pay(need)
        self.house_val = P
        self.mort, self.mort_left = loan, 360
        self.mort_pmt = pmt(loan, self.mort_rate, 360)
        self.mort_start = ym
        log.append(f"주택 매수 {P:.0f} / 대출 {loan:.0f} @{self.mort_rate*100:.2f}% / 필요자기자금 {need:.0f} / 부족 {short:.0f}")
        self.buy_info = dict(ym=f"{ym[0]}-{ym[1]:02d}", price=P, loan=loan, rate=self.mort_rate, need=need,
                             equity_from_jeonse=back, shortfall=short, acq_tax=acq, broker=broker,
                             monthly_pmt=self.mort_pmt, ltv=loan / P)

    def networth(self):
        db = (SALARY0["w"] / 12) * self.db_accr_years   # 아내 DB 추계액(근사)
        a = (self.cash + self.saving + self.deposit + self.theme + self.us + self.crypto + sum(self.cheong.values())
             + self.dc + sum(self.psave.values()) + self.isa + sum(self.youth.values()) + self.port + self.child_acct
             + self.jeonse_dep + self.house_val + db)
        l = self.jeonse_loan + self.car_bal + self.student + self.revolve + self.mort
        return a - l

    def run(self, until=(2054, 12)):
        ym = START
        while ym_idx(ym) <= ym_idx(until):
            if self.house_val > 0:
                self.house_val *= (1 + self.A.house_g) ** (1 / 12)
            self.step(ym)
            ym = ym_add(ym, 1)
        return self

def summary(sim):
    rows = sim.rows
    def at(ym):
        for r in rows:
            if r["ym"] == ym: return r
    return dict(
        min_liquid=sim.min_liquid[0], min_liquid_ym=f"{sim.min_liquid[1][0]}-{sim.min_liquid[1][1]:02d}",
        nw_2030=at("2030-12")["networth"], nw_2035=at("2035-12")["networth"], nw_2045=at("2045-12")["networth"],
        nw_2054=at("2054-12")["networth"], interest_cum=sim.interest_cum, housing_cost_cum=sim.housing_cost_cum,
        buy=getattr(sim, "buy_info", None), dc_2054=sim.dc, psave_2054=sum(sim.psave.values()),
        child_acct=sim.child_acct)

if __name__ == "__main__":
    A = Assump()
    sq = Sim("SQ", A, house="A").run()
    rc = Sim("REC", A, house="B").run()
    for name, s in (("현행", sq), ("권고", rc)):
        print("=" * 20, name)
        sm = summary(s)
        for k, v in sm.items():
            print(k, v if not isinstance(v, float) else round(v))
        for r in s.rows[:60]:
            if r["log"]: print(r["ym"], r["log"])
