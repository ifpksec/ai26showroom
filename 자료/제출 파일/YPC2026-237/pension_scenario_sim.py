def prog_tax(x):
    br=[(1400,0.06,0),(5000,0.15,126),(8800,0.24,576),(15000,0.35,1544),(30000,0.38,1994),(50000,0.40,2594),(100000,0.42,3594),(1e12,0.45,6594)]
    for lim,r,d in br:
        if x<=lim: return x*r-d
def retire_tax(P,n):
    c=100*n if n<=5 else 500+200*(n-5) if n<=10 else 1500+250*(n-10) if n<=20 else 4000+300*(n-20)
    conv=(P-c)*12/n
    cd=conv if conv<=800 else 800+(conv-800)*0.6 if conv<=7000 else 4520+(conv-7000)*0.55 if conv<=10000 else 6170+(conv-10000)*0.45 if conv<=30000 else 15170+(conv-30000)*0.35
    base=conv-cd; t=prog_tax(base)*n/12
    return dict(c=c,conv=conv,cd=cd,base=base,t=t,t2=t*1.1)
RT=retire_tax(20000,30); reff=RT['t2']/20000
NPS=130; W=45; COST=3600; HI=120
def nps_h(age,st):
    k,p=st
    if k<64: return NPS*(1-0.06*(64-k)) if age>=k else 0
    if p<1: return (NPS*(1-p) if age>=64 else 0)+(NPS*p*(1+0.072*(k-64)) if age>=k else 0)
    return NPS*(1+0.072*(k-64)) if age>=k else 0
def sim(st,lump=False,R=0.02,hp_start=None,hp=152.5,priv_count=False,end=95):
    irp=20000.0; nd=1000.0; ps=6800.0; dep=0.0
    if lump: dep=20000-RT['t2']; irp=0
    tax_tot=hi_tot=unmet=0; dead=None; rows=[]; prev=0
    for age in range(61,end+1):
        work=1800 if age<=63 else 0; nh=nps_h(age,st)*12; nw=W*12 if age>=67 else 0
        hpv=hp*12 if (hp_start and age>=hp_start) else 0
        hi=HI if prev>2000 else 0
        need=COST+hi-work-nh-nw-hpv; di=dp=dd=0; tax=0
        if need>0:
            rem=need; x=min(rem,nd); nd-=x; rem-=x; dp+=x
            if irp>0 and rem>0:
                yr=age-60; lim=irp/(11-yr)*1.2 if yr<11 else irp; rate=reff*(0.7 if yr<=10 else 0.6)
                g=min(lim,rem/(1-rate),irp); irp-=g; tax+=g*rate; rem-=g*(1-rate); di=g
            if ps>0 and rem>0:
                r=0.055 if age<70 else (0.044 if age<80 else 0.033); g=min(1500,rem/(1-r),ps); ps-=g; tax+=g*r; rem-=g*(1-r); dp+=g
            if dep>0 and rem>0: x=min(rem,dep); dep-=x; rem-=x; dd=x
            if ps>0 and rem>0: g=min(rem/0.835,ps); ps-=g; tax+=g*0.165; rem-=g*0.835; dp+=g
            if rem>0.01:
                unmet+=rem; dead=dead or age
        else: dep+=-need
        tax_tot+=tax; hi_tot+=hi
        irp*=1+R; ps*=1+R; nd*=1+R; dep*=1+(R*0.75 if lump else R)
        prev=max(work+nh+((di+dp) if priv_count else 0),nw)
        rows.append(dict(age=age,work=work,nh=nh,nw=nw,hp=hpv,priv=di+dp+dd,tax=tax,hi=hi,bal=irp+ps+nd+dep))
    return dict(hi=hi_tot,tax=tax_tot,dead=dead,unmet=unmet,bal95=rows[-1]['bal'],rows=rows,
        nps90=sum(nps_h(a,st)*12 for a in range(61,91)))
S={'A':((61,1),True),'B':((64,1),False),'C':((67,1),False),'D':((69,1),False),'E':((69,0.7),False)}
