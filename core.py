
# -*- coding: utf-8 -*-
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Tuple
import pandas as pd
import math, random

STEP_UNITS = 10
BOUNDS_MIN_FACTOR = 0.5
BOUNDS_MAX_FACTOR = 1.7

@dataclass
class Inputs:
    start_date: pd.Timestamp
    end_date: pd.Timestamp
    B2_STOT: float
    C2_SPREV: float
    D2_SCUR: float
    E2_START_BAL: float

    B3_ETOT: float
    C3_EPREV: float
    D3_ECUR: float
    E3_END_BAL: float

    topup1_net: float
    topup2_net: float

    p1: float
    stamp: float
    monthly_fee: float
    zero_tail: int

def tiers_from_p1(p1: float) -> Tuple[float, float]:
    p1r = round(p1, 2)
    mapping = {
        2.35: (3.1, 3.6),
        2.50: (3.25, 3.75),
        2.60: (3.35, 4.00),
        3.00: (4.00, 5.00),
        4.00: (5.00, 7.00),
    }
    if p1r in mapping:
        return mapping[p1r]
    p2 = p1 + 0.75
    p3 = p2 + 0.5
    return (p2, p3)

def price_no_fee(q: float, p1: float, p2: float, p3: float, stamp: float) -> float:
    t1 = p1 + stamp; t2 = p2 + stamp; t3 = p3 + stamp
    if q <= 30.0: v = q * t1
    elif q <= 60.0: v = 30.0*t1 + (q-30.0)*t2
    else: v = 30.0*t1 + 30.0*t2 + (q-60.0)*t3
    return v

def months_between(start_date: pd.Timestamp, end_date: pd.Timestamp) -> List[pd.Timestamp]:
    sMon = pd.Timestamp(year=start_date.year, month=start_date.month, day=1)
    eMon = pd.Timestamp(year=end_date.year, month=end_date.month, day=1)
    ePrev = eMon - pd.offsets.MonthBegin(1)
    total_months = (ePrev.year - sMon.year)*12 + (ePrev.month - sMon.month) + 1
    total_months = max(1, total_months)
    months = []
    cur = sMon
    for _ in range(total_months):
        months.append(cur)
        cur = cur + pd.offsets.MonthBegin(1)
    return months

def to_units(q: float) -> int: return int(round(q * STEP_UNITS))
def from_units(u: int) -> float: return u / STEP_UNITS

@dataclass
class DistributionResult:
    table: pd.DataFrame
    q_target: float
    v_target: float

def distribute(inp: Inputs) -> DistributionResult:
    p2, p3 = tiers_from_p1(inp.p1)

    F6 = round(inp.E2_START_BAL + inp.topup1_net + inp.topup2_net, 3)
    F10 = price_no_fee(inp.D2_SCUR, inp.p1, p2, p3, inp.stamp)
    F11 = price_no_fee(inp.D3_ECUR, inp.p1, p2, p3, inp.stamp)

    q_target = max(0.0, round(inp.B3_ETOT - inp.D3_ECUR - inp.B2_STOT + inp.D2_SCUR, 1))
    v_target = max(0.0, round((F6 + F10) - (inp.E3_END_BAL + F11), 3))

    months = months_between(inp.start_date, inp.end_date)
    m = len(months)

    d2 = inp.D2_SCUR; c3 = inp.C3_EPREV
    minU = [0]*m; maxU=[0]*m; fixed=[False]*m; qU=[0]*m
    for i in range(m):
        if i==0:
            mn = max(d2, c3*BOUNDS_MIN_FACTOR)
            mx = max(mn, c3*BOUNDS_MAX_FACTOR)
        elif i==m-1:
            mn = c3; mx=c3; fixed[i]=True; qU[i]=to_units(c3)
        else:
            mn = c3*BOUNDS_MIN_FACTOR
            mx = max(mn, c3*BOUNDS_MAX_FACTOR)
        mn = max(0.0, mn)
        minU[i] = to_units(mn); maxU[i]=to_units(mx)

    zero_tail = int(max(0, min(inp.zero_tail, m-1)))
    if zero_tail>0:
        for i in range(m-zero_tail-1, m-1):
            minU[i]=0; maxU[i]=0; qU[i]=0; fixed[i]=True

    totalU = to_units(q_target)
    sumMin = sum(minU)
    if sumMin > totalU and sumMin>0:
        scale = totalU/sumMin
        for i in range(m):
            if not fixed[i]:
                minU[i] = int(min(maxU[i], math.floor(minU[i]*scale)))
    qU = minU[:]
    # distribute leftover with random weights to vary per click
    left = totalU - sum(qU)
    if left>0:
        caps = [max(0, maxU[i]-qU[i]) for i in range(m)]
        weights = [c*(1.0+0.12*math.cos(i*math.pi/3.0))*random.uniform(0.9,1.1) for i,c in enumerate(caps)]
        s = sum(weights)
        if s>0:
            assigns=[int(left*(w/s)) for w in weights]
            for i,a in enumerate(assigns):
                qU[i] = min(maxU[i], qU[i]+a)
            rem = totalU - sum(qU); j=0
            while rem>0 and j<100000:
                idx = j % m
                if qU[idx] < maxU[idx] and not fixed[idx]:
                    qU[idx]+=1; rem-=1
                j+=1

    def price_tbl(u:int)->int:
        v = price_no_fee(from_units(u), inp.p1, p2, p3, inp.stamp)
        return int(round(v*1000))

    v_no_fee = [price_tbl(u) for u in qU]
    feeM = int(round(inp.monthly_fee*1000))
    targetTotalM = int(round(v_target*1000))
    targetNoFeeM = max(0, targetTotalM - feeM*m)

    # local improve
    def try_move(i,j):
        if i==j: return False
        if qU[i]+1>maxU[i] or qU[j]-1<minU[j]: return False
        before = v_no_fee[i]+v_no_fee[j]
        after = price_tbl(qU[i]+1)+price_tbl(qU[j]-1)
        need = targetNoFeeM - sum(v_no_fee)
        if abs(need-(after-before)) < abs(need):
            qU[i]+=1; qU[j]-=1
            v_no_fee[i]=price_tbl(qU[i]); v_no_fee[j]=price_tbl(qU[j])
            return True
        return False

    for _ in range(4000):
        if targetNoFeeM - sum(v_no_fee) == 0: break
        i = random.randrange(m); j = random.randrange(m)
        try_move(i,j)

    # add monthly fees & correct mills
    v_with_fee = [v_no_fee[i]+feeM for i in range(m)]
    diffM = targetTotalM - sum(v_with_fee)
    i = m-1
    while diffM!=0 and m>0:
        v_with_fee[i] += 1 if diffM>0 else -1
        diffM += -1 if diffM>0 else 1
        i = (i-1)%m

    quantities = [round(from_units(u),1) for u in qU]
    values = [round(v/1000.0,3) for v in v_with_fee]

    # build table with only four columns
    df = pd.DataFrame({
        "مسلسل": list(range(1, m+1)),
        "الشهر": [pd.Timestamp(x).strftime("%m/%Y") for x in months],
        "الكمية (م³)": quantities,
        "القيمة (ج)": values,
    })

    # append total row
    total_row = {"مسلسل":"المجموع", "الشهر":"", "الكمية (م³)": round(sum(quantities),1), "القيمة (ج)": round(sum(values),3)}
    df = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)

    return DistributionResult(df, q_target, v_target)
