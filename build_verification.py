"""
Builds an independent Excel verification workbook.

Every intermediate value in the workbook is an Excel FORMULA written from the
textbook equations (not copied from the Python engine). Only the final
comparison block contains the Python results, so the two calculations can be
checked against each other in Excel.

Run from the project root:  python verification/build_verification.py
"""
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import engine as E  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOLD = Font(bold=True)
INPUT = PatternFill("solid", fgColor="E2EFDA")
HEAD = PatternFill("solid", fgColor="D9E1F2")


def build_sheet(ws, p: E.ProjectInputs, db: E.OmanDatabase, title: str):
    L = db.loc(p.location)
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "Green cells = inputs. All other cells are Excel formulas (independent of the Python code)."
    refs = {}
    row = 4
    ws.cell(row, 1, "INPUTS").font = BOLD
    row += 1
    inputs = [
        ("cap", "Design capacity (t/y)", p.capacity_t_y),
        ("util", "Utilization", p.utilization),
        ("util1", "First-year utilization", p.first_year_utilization),
        ("life", "Operating life (y)", p.lifetime_years),
        ("ncon", "Construction years", p.construction_years),
        ("pec", "Purchased equipment cost (OMR)", p.purchased_equipment_omr),
        ("locf", "Location factor x construction factor", p.location_factor * float(L["construction_cost_factor"])),
        ("imp", "Imported share of PEC", p.imported_equipment_share),
        ("cust", "Customs on imported equipment", float(L["customs_on_imported_capex_pct"]) / 100),
        ("cont", "Contingency", p.contingency_pct),
        ("dom", "Locally purchased share of FCI", p.domestic_capex_share),
        ("vat", "VAT rate applicable", db.nat("vat_rate") / 100 if int(L["vat_applies"]) else 0.0),
        ("vrec", "Recoverable share of input VAT", p.vat_recoverable_fraction),
        ("elec", "Electricity (kWh/t)", p.electricity_kwh_per_t),
        ("elecp", "Electricity price (OMR/kWh)", p.electricity_price_omr_kwh if p.electricity_price_omr_kwh is not None else db.nat("electricity_tariff")),
        ("water", "Water (m3/t)", p.water_m3_per_t),
        ("waterp", "Water price (OMR/m3)", p.water_price_omr_m3 if p.water_price_omr_m3 is not None else db.nat("water_tariff")),
        ("gas", "Natural gas (MMBtu/t)", p.gas_mmbtu_per_t),
        ("gasp", "Gas price (USD/MMBtu)", p.gas_price_usd_mmbtu if p.gas_price_usd_mmbtu is not None else db.nat("natural_gas_price")),
        ("usd", "USD per OMR", db.nat("usd_per_omr")),
        ("othv", "Other variable (OMR/t)", p.other_variable_omr_per_t),
        ("logi", "Logistics (OMR/t)", p.logistics_omr_per_t),
        ("om", "Omani staff", p.omani_staff),
        ("oms", "Omani salary (OMR/month)", p.omani_salary_omr_month),
        ("ss", "Employer social security (Omani)", db.nat("employer_social_security") / 100),
        ("ex", "Expatriate staff", p.expat_staff),
        ("exs", "Expatriate salary (OMR/month)", p.expat_salary_omr_month),
        ("ovh", "Overhead (fraction of labour)", p.overhead_pct_labour),
        ("maint", "Maintenance (fraction of FCI)", p.maintenance_pct_fci),
        ("ins", "Insurance (fraction of FCI)", p.insurance_pct_fci),
        ("area", "Land area (m2)", p.land_area_m2),
        ("rent", "Land rent (OMR/m2/y)", float(L["land_rent_omr_m2_y"])),
        ("othf", "Other fixed (OMR/y)", p.other_fixed_omr_y),
        ("odom", "OPEX share subject to VAT", p.opex_domestic_share),
        ("price", "Product price (OMR/t)", p.product_price_omr_t),
        ("wcm", "Working capital (months of OPEX)", p.working_capital_months_opex),
        ("depy", "Depreciation years", p.depreciation_years),
        ("tax", "Corporate tax rate", (p.tax_rate_override if p.tax_rate_override is not None else db.nat("corporate_tax_rate")) / 100),
        ("hol", "Tax holiday (y)", p.tax_holiday_override if p.tax_holiday_override is not None else int(L["tax_holiday_years"])),
        ("disc", "Discount rate", p.discount_rate),
    ]
    for key, label, val in inputs:
        ws.cell(row, 1, label)
        c = ws.cell(row, 2, val)
        c.fill = INPUT
        refs[key] = f"$B${row}"
        row += 1
    prof = list(p.construction_profile[: p.construction_years])
    s = sum(prof)
    prof = [x / s for x in prof]

    R = refs
    # ---------------- CAPEX
    row += 1
    ws.cell(row, 1, "CAPEX (factored method)").font = BOLD
    row += 1
    ws.cell(row, 1, "PEC (adjusted)")
    ws.cell(row, 2, f"={R['pec']}*{R['locf']}")
    R["PEC"] = f"$B${row}"
    first_item = row
    row += 1
    for k, f in p.capex_factors.items():
        ws.cell(row, 1, k.replace("_", " ").capitalize())
        fc = ws.cell(row, 3, f)
        fc.fill = INPUT
        ws.cell(row, 2, f"={R['PEC']}*C{row}")
        row += 1
    last_item = row - 1
    ws.cell(row, 1, "Customs on imported equipment")
    ws.cell(row, 2, f"={R['PEC']}*{R['imp']}*{R['cust']}")
    R["customs"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "Contingency")
    ws.cell(row, 2, f"=(SUM(B{first_item}:B{last_item})+{R['customs']})*{R['cont']}")
    R["contg"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "Non-recoverable VAT")
    ws.cell(row, 2, f"=(SUM(B{first_item}:B{last_item})+{R['customs']}+{R['contg']})*{R['dom']}*{R['vat']}*(1-{R['vrec']})")
    R["vatc"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "FCI").font = BOLD
    ws.cell(row, 2, f"=SUM(B{first_item}:B{last_item})+{R['customs']}+{R['contg']}+{R['vatc']}")
    R["FCI"] = f"$B${row}"
    row += 2

    # ---------------- OPEX unit and fixed
    ws.cell(row, 1, "OPEX").font = BOLD
    row += 1
    ws.cell(row, 1, "Variable cost per tonne (OMR/t)")
    ws.cell(row, 2, f"={R['elec']}*{R['elecp']}+{R['water']}*{R['waterp']}+{R['gas']}*{R['gasp']}/{R['usd']}+{R['othv']}+{R['logi']}")
    R["uvar"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "Labour (OMR/y)")
    ws.cell(row, 2, f"=({R['om']}*{R['oms']}*(1+{R['ss']})+{R['ex']}*{R['exs']})*12")
    R["lab"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "Fixed cost excl. VAT (OMR/y)")
    ws.cell(row, 2, f"={R['lab']}*(1+{R['ovh']})+{R['FCI']}*({R['maint']}+{R['ins']})+{R['area']}*{R['rent']}+{R['othf']}")
    R["fix0"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "Steady-state production (t/y)")
    ws.cell(row, 2, f"={R['cap']}*{R['util']}")
    R["prodss"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "Steady-state total OPEX (OMR/y)")
    ws.cell(row, 2, f"={R['uvar']}*{R['prodss']}+{R['fix0']}+({R['uvar']}*{R['prodss']}+{R['fix0']}-{R['lab']})*{R['odom']}*{R['vat']}*(1-{R['vrec']})")
    R["opexss"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "Working capital (OMR)")
    ws.cell(row, 2, f"={R['opexss']}*{R['wcm']}/12")
    R["wc"] = f"$B${row}"
    row += 1
    ws.cell(row, 1, "TCI (OMR)").font = BOLD
    ws.cell(row, 2, f"={R['FCI']}+{R['wc']}")
    R["TCI"] = f"$B${row}"
    row += 2

    # ---------------- Cash flow table
    hdr = ["Year", "Op. year", "CAPEX fraction", "Production (t)", "Revenue", "Total OPEX", "EBITDA",
           "Depreciation", "EBIT", "Tax", "CAPEX", "Working capital", "Project CF", "Discounted CF"]
    for j, h in enumerate(hdr):
        c = ws.cell(row, 1 + j, h)
        c.font = BOLD
        c.fill = HEAD
    top = row + 1
    N = p.construction_years + p.lifetime_years
    for i in range(N):
        r = top + i
        ws.cell(r, 1, i)
        ws.cell(r, 2, f"=IF(A{r}<{R['ncon']},0,A{r}-{R['ncon']}+1)")
        cfrac = ws.cell(r, 3, prof[i] if i < p.construction_years else 0)
        cfrac.fill = INPUT
        ws.cell(r, 4, f"=IF(B{r}=0,0,{R['cap']}*IF(B{r}=1,{R['util1']},{R['util']}))")
        ws.cell(r, 5, f"=D{r}*{R['price']}")
        ws.cell(r, 6, f"=IF(B{r}=0,0,{R['uvar']}*D{r}+{R['fix0']}+({R['uvar']}*D{r}+{R['fix0']}-{R['lab']})*{R['odom']}*{R['vat']}*(1-{R['vrec']}))")
        ws.cell(r, 7, f"=E{r}-F{r}")
        ws.cell(r, 8, f"=IF(AND(B{r}>=1,B{r}<={R['depy']}),{R['FCI']}/{R['depy']},0)")
        ws.cell(r, 9, f"=G{r}-H{r}")
        ws.cell(r, 10, f"=IF(OR(B{r}=0,B{r}<={R['hol']}),0,MAX(0,I{r})*{R['tax']})")
        ws.cell(r, 11, f"=-C{r}*{R['FCI']}")
        ws.cell(r, 12, f"=IF(A{r}={R['ncon']}-1,-{R['wc']},IF(B{r}={R['life']},{R['wc']},0))")
        ws.cell(r, 13, f"=IF(B{r}=0,K{r}+L{r},G{r}-J{r}+L{r})")
        ws.cell(r, 14, f"=M{r}/(1+{R['disc']})^A{r}")
    bot = top + N - 1
    row = bot + 2
    ws.cell(row, 1, "RESULTS").font = BOLD
    row += 1
    res_cells = {}
    for label, formula in [
        ("NPV (OMR)", f"=SUM(N{top}:N{bot})"),
        ("IRR", f"=IRR(M{top}:M{bot})"),
        ("FCI (OMR)", f"={R['FCI']}"),
        ("TCI (OMR)", f"={R['TCI']}"),
        ("Unit production cost (OMR/t)", f"={R['uvar']}+({R['fix0']}+{R['FCI']}/{R['depy']})/{R['prodss']}"),
        ("Break-even capacity (t/y)", f"=({R['fix0']}+{R['FCI']}/{R['depy']})/({R['price']}-{R['uvar']})"),
    ]:
        ws.cell(row, 1, label)
        ws.cell(row, 2, formula)
        res_cells[label] = f"B{row}"
        row += 1

    # ---------------- comparison with Python engine
    pr = E.run_model(p, db)
    py = {
        "NPV (OMR)": pr["NPV"], "IRR": pr["IRR"], "FCI (OMR)": pr["FCI"], "TCI (OMR)": pr["TCI"],
        "Unit production cost (OMR/t)": pr["unit_production_cost"], "Break-even capacity (t/y)": pr["breakeven_t_y"],
    }
    row += 1
    for j, h in enumerate(["Check", "Excel (formulas)", "Python tool", "Difference (%)"]):
        c = ws.cell(row, 1 + j, h)
        c.font = BOLD
        c.fill = HEAD
    row += 1
    for label, val in py.items():
        ws.cell(row, 1, label)
        ws.cell(row, 2, f"={res_cells[label]}")
        ws.cell(row, 3, val)
        ws.cell(row, 4, f"=IF(C{row}=0,0,(B{row}-C{row})/ABS(C{row})*100)")
        row += 1
    ws.column_dimensions["A"].width = 38
    for col in "BCDEFGHIJKLMN":
        ws.column_dimensions[col].width = 16
    return py


def main():
    db = E.OmanDatabase(os.path.join(ROOT, "data"))
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Case1 Ammonia Duqm"
    p1 = E.inputs_from_dict(json.load(open(os.path.join(ROOT, "case_studies", "green_ammonia_duqm.json"))))
    build_sheet(ws1, p1, db, "Independent verification - Case 1: Green ammonia, Duqm (tax holiday covers project life)")
    ws2 = wb.create_sheet("Case2 Methanol Mainland")
    p2 = E.inputs_from_dict(json.load(open(os.path.join(ROOT, "case_studies", "methanol_salalah.json"))))
    p2.location = "Mainland (outside zones)"
    build_sheet(ws2, p2, db, "Independent verification - Case 2: Methanol at a mainland site (15% tax, 5% customs, VAT)")
    out = os.path.join(ROOT, "verification", "Independent_Verification.xlsx")
    wb.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
