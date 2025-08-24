
# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
from io import BytesIO
from reportlab.lib.pagesizes import landscape, A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Table, TableStyle
from datetime import date
import random

from core import Inputs, distribute, tiers_from_p1

st.set_page_config(page_title="حساب استهلاكات السواقط", layout="wide")

st.markdown("<h2 style='text-align:center;margin-top:0;'>حساب استهلاكات السواقط</h2>", unsafe_allow_html=True)

# === TOP CARDS ===
left_card, right_card = st.columns(2, gap="large")
with left_card:
    q_card = st.empty()
with right_card:
    v_card = st.empty()

st.write("")

# === LAYOUT: outputs left, inputs right ===
col_outputs, col_inputs = st.columns([1.2, 1.2], gap="large")

with col_inputs:
    st.subheader("المعطيات")
    # inside: two columns under inputs area -> بداية (right) / نهاية (left)
    col_begin, col_end = st.columns(2, gap="large")
    with col_begin:
        st.markdown("#### بداية الفترة")
        sdate = st.date_input("تاريخ قراءة بداية الفترة (YYYY/MM/DD)", value=date.today().replace(day=1))
        b2_txt = st.text_input("الاستهلاك الكلي (بداية)", value="")
        c2_txt = st.text_input("استهلاك الشهر السابق (بداية)", value="")
        d2_txt = st.text_input("الاستهلاك الحالي (بداية)", value="")
        e2_txt = st.text_input("الرصيد الحالي (بداية)", value="")

        c7_txt = st.text_input("قيمة الشحنة (الأولى)", value="")

        p1 = st.selectbox("سعر الشريحة (الأولى)", [2.35,2.50,2.60,3.00,4.00], index=1)
        st.caption(f"الشريحة الثانية/الثالثة تُحتسب تلقائيًا من الأولى")

    with col_end:
        st.markdown("#### نهاية الفترة")
        edate = st.date_input("تاريخ قراءة نهاية الفترة (YYYY/MM/DD)", value=date.today())
        b3_txt = st.text_input("الاستهلاك الكلي (نهاية)", value="")
        c3_txt = st.text_input("استهلاك الشهر السابق (نهاية)", value="")
        d3_txt = st.text_input("الاستهلاك الحالي (نهاية)", value="")
        e3_txt = st.text_input("الرصيد الحالي (نهاية)", value="")

        c8_txt = st.text_input("قيمة الشحنة (الثانية)", value="")

    # row of three small inputs
    st.write("")
    row1, row2, row3 = st.columns([1,1,1])
    monthly_fee = row1.selectbox("الرسوم الشهرية", options=[6.20,7.10,12.0,13.68,17.5,19.5,0.0], index=4)
    stamp = row2.text_input("دمغة الاستهلاك", value="0.036", disabled=True)
    zero_tail_txt = row3.text_input("عدد الشهور بدون استهلاك", value="0")

    # parse helper
    def to_float(s):
        s = (s or "").strip()
        if s == "": return 0.0
        s = s.replace("جنيه","").replace("EGP","").replace(" ", "").replace("،", ".").replace(",", ".")
        try:
            return float(s)
        except:
            return 0.0

    go = st.button("احسب", type="primary", use_container_width=True)

with col_outputs:
    st.subheader("المخرجات")
    table_placeholder = st.empty()
    export_placeholder = st.container()

# state
if "seed" not in st.session_state:
    st.session_state.seed = random.randint(1, 999999)

if go:
    # change seed each click to vary distribution
    st.session_state.seed = random.randint(1, 999999)
    random.seed(st.session_state.seed)

    inp = Inputs(
        start_date=pd.Timestamp(sdate),
        end_date=pd.Timestamp(edate),
        B2_STOT=to_float(b2_txt),
        C2_SPREV=to_float(c2_txt),
        D2_SCUR=to_float(d2_txt),
        E2_START_BAL=to_float(e2_txt),

        B3_ETOT=to_float(b3_txt),
        C3_EPREV=to_float(c3_txt),
        D3_ECUR=to_float(d3_txt),
        E3_END_BAL=to_float(e3_txt),

        topup1_net=to_float(c7_txt),
        topup2_net=to_float(c8_txt),

        p1=float(p1),
        stamp=float(stamp),
        monthly_fee=float(monthly_fee),
        zero_tail=int(to_float(zero_tail_txt))
    )
    res = distribute(inp)

    # show cards
    q_card.markdown(f"<div style='background:#166534;color:#fff;padding:12px;border-radius:10px;text-align:center;font-weight:700;'>الكمية المستهدفة (م³): {res.q_target:.1f}</div>", unsafe_allow_html=True)
    v_card.markdown(f"<div style='background:#115e59;color:#fff;padding:12px;border-radius:10px;text-align:center;font-weight:700;'>القيمة المستهدفة (ج): {res.v_target:.3f}</div>", unsafe_allow_html=True)

    df = res.table.copy()

    # styler: center & total row orange with red bold text
    def style_df(df: pd.DataFrame):
        styler = df.style.set_properties(**{"text-align": "center"})
        # orange bg last row
        last_idx = len(df)-1
        styler = styler.set_table_styles([
            dict(selector='th', props=[('text-align','center')]),
        ])
        styler = styler.apply(lambda s: ['background-color: #ffe0b2; color: #b00020; font-weight: 700;' if s.name==last_idx else '' for _ in s], axis=1)
        return styler

    table_placeholder.dataframe(style_df(df), use_container_width=True)

    # EXPORTS
    # Excel
    xls = BytesIO()
    with pd.ExcelWriter(xls, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="المخرجات")
    xls.seek(0)
    # CSV
    csv = df.to_csv(index=False).encode("utf-8-sig")

    # PDF
    pdf_buffer = BytesIO()
    c = canvas.Canvas(pdf_buffer, pagesize=landscape(A4))
    width, height = landscape(A4)
    data = [list(df.columns)] + df.values.tolist()
    table = Table(data, repeatRows=1)
    style = TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('TEXTCOLOR', (0,0), (-1,0), colors.black),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.3, colors.grey),
    ])
    # last row highlight
    style.add('BACKGROUND', (0,len(data)-1), (-1,len(data)-1), colors.orange)
    style.add('TEXTCOLOR', (0,len(data)-1), (-1,len(data)-1), colors.red)
    style.add('FONTNAME', (0,len(data)-1), (-1,len(data)-1), 'Helvetica-Bold')
    table.setStyle(style)
    table.wrapOn(c, width-20*mm, height-20*mm)
    table.drawOn(c, 10*mm, height-40*mm)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(10*mm, height-10*mm, "حساب استهلاكات السواقط - المخرجات")
    c.showPage(); c.save()
    pdf_buffer.seek(0)

    with export_placeholder:
        colA, colB, colC = st.columns(3)
        colA.download_button("تحميل Excel", data=xls, file_name="sawaqat_result.xlsx")
        colB.download_button("تحميل CSV", data=csv, file_name="sawaqat_result.csv")
        colC.download_button("تحميل PDF", data=pdf_buffer, file_name="sawaqat_result.pdf")
else:
    # empty cards
    q_card.markdown(f"<div style='background:#166534;color:#fff;padding:12px;border-radius:10px;text-align:center;font-weight:700;'>الكمية المستهدفة (م³): —</div>", unsafe_allow_html=True)
    v_card.markdown(f"<div style='background:#115e59;color:#fff;padding:12px;border-radius:10px;text-align:center;font-weight:700;'>القيمة المستهدفة (ج): —</div>", unsafe_allow_html=True)
