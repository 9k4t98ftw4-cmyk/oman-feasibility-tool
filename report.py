"""Automated PDF feasibility report (ReportLab)."""
from __future__ import annotations

import io
import re
from datetime import date

import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

import charts


def _fig_to_image(fig, width_cm=16):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    ratio = img.imageHeight / img.imageWidth
    img.drawWidth = width_cm * cm
    img.drawHeight = width_cm * cm * ratio
    return img


def _money(x):
    return "n/a" if x is None else f"{x:,.0f}"


def _pct(x):
    return "n/a" if x is None else f"{x*100:.2f}%"


def _yrs(x):
    return "not recovered" if x is None else f"{x:.2f}"


def _table(data, col_widths=None, header=True):
    t = Table(data, colWidths=col_widths, hAlign="LEFT")
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe6ee")),
                  ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(style))
    return t


def _md_to_rl(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
    return text


def build_report(res, msp, sens_df, sc, loc_df, db, ai_text: str = "") -> bytes:
    p = res["inputs"]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title=f"Preliminary feasibility report - {p.product}")
    ss = getSampleStyleSheet()
    h1 = ss["Title"]
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12, alignment=TA_LEFT)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#444444"))
    el = []

    el.append(Paragraph("Preliminary Techno-Economic Feasibility Report", h1))
    el.append(Paragraph(f"<b>Product:</b> {p.product} &nbsp;&nbsp; <b>Location:</b> {p.location} &nbsp;&nbsp; "
                        f"<b>Date:</b> {date.today().isoformat()}", body))
    el.append(Paragraph("Generated automatically by the AI-Enabled Techno-Economic Feasibility Assessment Tool "
                        "for Industrial Projects in Oman. All values in Omani Rial (OMR) unless stated.", small))

    # 1. Key results
    el.append(Paragraph("1. Key economic indicators", h2))
    kpi = [
        ["Indicator", "Value", "Indicator", "Value"],
        ["Total capital investment (TCI)", _money(res["TCI"]), "Net present value (NPV)", _money(res["NPV"])],
        ["Fixed capital investment (FCI)", _money(res["FCI"]), "Internal rate of return (IRR)", _pct(res["IRR"])],
        ["Working capital", _money(res["working_capital"]), "Equity IRR", _pct(res["equity_IRR"])],
        ["Annual revenue", _money(res["annual_revenue"]), "Return on investment (ROI)", _pct(res["ROI"])],
        ["Annual variable OPEX", _money(res["annual_variable_opex"]), "Simple payback (y, from t=0)", _yrs(res["payback_simple"])],
        ["Annual fixed OPEX", _money(res["annual_fixed_opex"]), "Discounted payback (y)", _yrs(res["payback_discounted"])],
        ["Average annual net profit", _money(res["annual_net_profit"]), "Break-even capacity (t/y)",
         f"{res['breakeven_t_y']:,.0f} ({res['breakeven_pct_capacity']*100:.1f}%)"],
        ["Unit production cost (OMR/t)", f"{res['unit_production_cost']:,.2f}", "LCOP / Min. selling price (OMR/t)",
         "n/a" if msp is None else f"{msp:,.2f}"],
    ]
    el.append(_table(kpi, [4.6 * cm, 3.3 * cm, 4.8 * cm, 3.3 * cm]))

    # 2. Project specification
    el.append(Paragraph("2. Project specification and main assumptions", h2))
    spec = [
        ["Parameter", "Value", "Parameter", "Value"],
        ["Design capacity (t/y)", f"{p.capacity_t_y:,.0f}", "Operating hours (h/y)", f"{p.operating_hours:,.0f}"],
        ["Capacity utilization", f"{p.utilization*100:.0f}%", "First-year utilization", f"{p.first_year_utilization*100:.0f}%"],
        ["Construction period (y)", str(p.construction_years), "Operating life (y)", str(p.lifetime_years)],
        ["Product price (OMR/t)", f"{p.product_price_omr_t:,.2f}", "Discount rate", _pct(p.discount_rate)],
        ["Debt fraction of FCI", _pct(p.debt_fraction), "Interest rate / tenor", f"{p.interest_rate*100:.2f}% / {p.loan_tenor_years} y"],
        ["Corporate tax rate", _pct(res["tax_rate"]), "Tax holiday (y)", str(res["tax_holiday"])],
        ["Depreciation (straight line, y)", str(p.depreciation_years), "Land area (m2)", f"{p.land_area_m2:,.0f}"],
    ]
    el.append(_table(spec, [4.6 * cm, 3.3 * cm, 4.8 * cm, 3.3 * cm]))

    # 3. CAPEX and OPEX
    el.append(Paragraph("3. Capital and operating costs", h2))
    cap_rows = [["CAPEX item", "OMR"]] + [[k, _money(v)] for k, v in res["capex"].items()]
    el.append(_table(cap_rows, [9 * cm, 4 * cm]))
    el.append(Spacer(1, 6))
    ox = res["opex_ss"]
    op_rows = [["Annual OPEX item (steady state)", "OMR/y"]]
    op_rows += [[f"{k} (variable)", _money(v)] for k, v in ox["variable"].items()]
    op_rows += [[f"{k} (fixed)", _money(v)] for k, v in ox["fixed"].items()]
    el.append(_table(op_rows, [9 * cm, 4 * cm]))
    el.append(_fig_to_image(charts.opex_chart(ox), 15))

    # 4. Cash flow
    el.append(PageBreak())
    el.append(Paragraph("4. Cash flow analysis", h2))
    el.append(_fig_to_image(charts.cashflow_chart(res["cashflow"]), 16))
    cf = res["cashflow"]
    cols = ["Year", "Revenue", "Total OPEX", "Depreciation", "Tax (project)", "Project cash flow",
            "Cumulative project cash flow"]
    cf_rows = [["Year", "Revenue", "OPEX", "Depr.", "Tax", "Project CF", "Cumulative CF"]]
    for _, r in cf[cols].iterrows():
        cf_rows.append([str(int(r["Year"]))] + [f"{r[c]/1e6:,.2f}" for c in cols[1:]])
    el.append(Paragraph("Values in million OMR. Project (unlevered) cash flow = EBITDA - tax on EBIT - CAPEX - "
                        "working capital change.", small))
    el.append(_table(cf_rows, [1.3 * cm] + [2.4 * cm] * 6))

    # 5. Sensitivity and scenarios
    el.append(PageBreak())
    el.append(Paragraph("5. Sensitivity and scenario analysis", h2))
    el.append(_fig_to_image(charts.tornado_chart(sens_df), 15.5))
    el.append(_fig_to_image(charts.scenario_chart(sc), 15))
    sc_rows = [["Scenario", "NPV (OMR)", "IRR", "Payback (y)"]]
    for k, v in sc.items():
        sc_rows.append([k, _money(v["NPV"]), _pct(v["IRR"]), _yrs(v["payback_simple"])])
    el.append(_table(sc_rows, [4 * cm, 4 * cm, 3 * cm, 3 * cm]))

    # 6. Location comparison
    el.append(Paragraph("6. Location comparison", h2))
    el.append(_fig_to_image(charts.location_chart(loc_df), 15))
    lr = [["Location", "Holiday (y)", "TCI (OMR)", "NPV (OMR)", "IRR", "LCOP (OMR/t)"]]
    for _, r in loc_df.iterrows():
        lr.append([r["Location"], str(r["Tax holiday (y)"]), _money(r["TCI (OMR)"]), _money(r["NPV (OMR)"]),
                   _pct(r["IRR"]), "n/a" if r["MSP (OMR/t)"] is None else f"{r['MSP (OMR/t)']:,.1f}"])
    el.append(_table(lr, [5.2 * cm, 1.8 * cm, 2.6 * cm, 2.6 * cm, 1.6 * cm, 2.2 * cm]))

    # 7. AI interpretation
    if ai_text:
        el.append(PageBreak())
        el.append(Paragraph("7. AI-assisted interpretation and recommendation", h2))
        for line in ai_text.split("\n"):
            if line.strip():
                el.append(Paragraph(_md_to_rl(line.strip().lstrip("-* ").strip()) if line.strip().startswith(("-", "*")) and not line.strip().startswith("**") else _md_to_rl(line.strip()), body))
        el.append(Paragraph("AI-generated text must be independently verified; all numerical results come from the "
                            "deterministic calculation engine, not from the AI model.", small))

    # 8. Data sources
    el.append(Paragraph("8. Oman-specific data and sources", h2))
    nat = [["Parameter", "Value", "Unit", "Source"]]
    for _, r in db.national.iterrows():
        nat.append([r["parameter"], f"{r['value']}", r["unit"], r["source_id"]])
    el.append(_table(nat, [5 * cm, 2 * cm, 4 * cm, 2 * cm]))
    el.append(Spacer(1, 4))
    for _, r in db.sources.iterrows():
        el.append(Paragraph(f"[{r['source_id']}] {r['publisher']}, \"{r['title']}\", {r['url']} (accessed {r['accessed']}).", small))

    # 9. Limitations
    el.append(Paragraph("9. Limitations and disclaimer", h2))
    for t in [
        "This is a preliminary (order-of-magnitude, about +/-30%) assessment intended to screen investment options "
        "before a detailed feasibility study.",
        "Tariffs, gas prices, incentives and tax holidays are subject to approval and change; verify current values "
        "with the relevant authority (APSR, IGC, OPAZ, Madayn, Tax Authority) before any decision.",
        "Interest during construction, inflation, detailed tax depreciation rules and decommissioning costs are "
        "simplified. Tax losses are carried forward for up to five years.",
        "Project NPV/IRR use unlevered cash flows (financing excluded) to avoid double counting; financing affects "
        "only the equity IRR, net profit and ROI.",
    ]:
        el.append(Paragraph("- " + t, body))

    doc.build(el)
    return buf.getvalue()
