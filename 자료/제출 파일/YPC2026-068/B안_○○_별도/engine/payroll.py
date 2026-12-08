"""2026년 근로소득 실수령액·연말정산 근사 엔진 (단위: 만원)
- 4대보험 요율: 국민연금 9.5%(2026)→매년 +0.5%p(2033 13%), 건강 7.19%, 장기요양 = 건강보험료 x 13.14%, 고용 0.9%
- 국민연금 기준소득월액 상한 659만원(2026.7~)
- 소득세: 근로소득공제 → 인적공제 → 사회보험료 공제 → 과세표준 → 기본세율 → 근로소득세액공제(한도) → 기타 세액공제
"""

def pension_rate(year):
    return min(0.095 + 0.005 * max(0, year - 2026), 0.13)

def earned_income_deduction(gross):
    g = gross
    if g <= 500: return g * 0.70
    if g <= 1500: return 350 + (g - 500) * 0.40
    if g <= 4500: return 750 + (g - 1500) * 0.15
    if g <= 10000: return 1200 + (g - 4500) * 0.05
    return 1475 + (g - 10000) * 0.02

def basic_tax(base):
    brackets = [(1400, .06), (5000, .15), (8800, .24), (15000, .35), (30000, .38), (50000, .40), (100000, .42), (1e12, .45)]
    tax, prev = 0.0, 0.0
    for lim, r in brackets:
        if base > prev:
            tax += (min(base, lim) - prev) * r
        prev = lim
    return tax

def earned_tax_credit(calc_tax, gross):
    c = calc_tax * 0.55 if calc_tax <= 130 else 71.5 + (calc_tax - 130) * 0.30
    if gross <= 3300: cap = 74
    elif gross <= 7000: cap = max(74 - (gross - 3300) * 0.008, 66)
    elif gross <= 12000: cap = max(66 - (gross - 7000) * 0.5, 50)
    else: cap = max(50 - (gross - 12000) * 0.5, 20)
    return min(c, cap)

def payroll(salary, year=2026, nontax_month=20.0, extra_income_ded=0.0, extra_tax_credit=0.0,
            dependents=0, std_credit=True):
    """salary: 연봉(세전, 만원). 반환 dict(만원/연)."""
    nontax = nontax_month * 12
    gross = salary - nontax                     # 총급여
    m = gross / 12
    np_ = min(m, 659) * pension_rate(year) / 2 * 12
    hi = gross * 0.0719 / 2
    ltc = hi * 0.1314
    ei = gross * 0.009
    social = np_ + hi + ltc + ei
    eid = earned_income_deduction(gross)
    income = gross - eid
    base = max(income - 150 * (1 + dependents) - np_ - (hi + ltc + ei) - extra_income_ded, 0)
    calc = basic_tax(base)
    credit = earned_tax_credit(calc, gross) + (13 if std_credit else 0) + extra_tax_credit
    final_tax = max(calc - credit, 0)
    local = final_tax * 0.1
    net = salary - social - final_tax - local
    return dict(salary=salary, gross=gross, np=np_, hi=hi, ltc=ltc, ei=ei, social=social,
                taxbase=base, calc_tax=calc, income_tax=final_tax, local_tax=local,
                total_tax=final_tax + local, net=net, net_month=net / 12,
                marginal=_marginal(base))

def _marginal(base):
    for lim, r in [(1400, .06), (5000, .15), (8800, .24), (15000, .35)]:
        if base <= lim: return r * 1.1
    return 0.385

if __name__ == "__main__":
    for nm, s in [("남편", 4800), ("아내", 4600)]:
        p = payroll(s)
        print(nm, {k: round(v, 1) for k, v in p.items()})
