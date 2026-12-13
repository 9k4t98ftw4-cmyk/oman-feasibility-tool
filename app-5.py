"""
AI-Enabled Techno-Economic Feasibility Assessment Tool for Industrial Projects in Oman
Run locally:   streamlit run app.py
"""
import io
import json
import os

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

import ai_assistant as ai
import charts
from help_text import HELP, GUIDE
import engine as E
import report

BASE = os.path.dirname(os.path.abspath(__file__))


def find_file(name, subfolder):
    """Look for a file in its subfolder first, then in the main folder (if files were uploaded flat)."""
    p = os.path.join(BASE, subfolder, name)
    return p if os.path.exists(p) else os.path.join(BASE, name)


DATA_FILES = {n: find_file(n, "data") for n in ("national_parameters.csv", "locations.csv", "sources.csv")}
CASES = {
    "Case 1 - OQ ammonia plant, Salalah (real project)": find_file("ammonia_salalah_oq.json", "case_studies"),
    "Case 2 - Methanol, Salalah": find_file("methanol_salalah.json", "case_studies"),
    "Case 3 - Green ammonia, Duqm (FYP design)": find_file("green_ammonia_duqm.json", "case_studies"),
    "New project (blank template)": None,
}

st.set_page_config(page_title="Oman Feasibility Tool", page_icon="🏭", layout="wide")


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def load_db_frames():
    if "db_nat" not in st.session_state:
        st.session_state.db_nat = pd.read_csv(DATA_FILES["national_parameters.csv"])
        st.session_state.db_loc = pd.read_csv(DATA_FILES["locations.csv"])
        st.session_state.db_src = pd.read_csv(DATA_FILES["sources.csv"])
    return st.session_state.db_nat, st.session_state.db_loc, st.session_state.db_src


def get_db():
    n, l, s = load_db_frames()
    return E.OmanDatabase.from_frames(n, l, s)


def load_case(name):
    path = CASES[name]
    if path is None:
        d = E.inputs_to_dict(E.ProjectInputs())
        d["_title"], d["_notes"] = "New project", "Enter your own inputs."
        return d
    with open(path) as f:
        return json.load(f)


def secret_key():
    try:
        return st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        return os.environ.get("GEMINI_API_KEY", "")


# ---------------------------------------------------------------------------
# Cached computations
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def compute_all(inp_json: str, nat_csv: str, loc_csv: str, src_csv: str, scen_json: str):
    db = E.OmanDatabase.from_frames(pd.read_csv(io.StringIO(nat_csv)), pd.read_csv(io.StringIO(loc_csv)),
                                    pd.read_csv(io.StringIO(src_csv)))
    p = E.inputs_from_dict(json.loads(inp_json))
    res = E.run_model(p, db)
    msp = E.minimum_selling_price(p, db)
    sc = E.scenarios(p, db, json.loads(scen_json))
    loc = E.compare_locations(p, db)
    return res, msp, sc, loc


@st.cache_data(show_spinner=False)
def compute_sensitivity(inp_json: str, nat_csv: str, loc_csv: str, src_csv: str, cfg_json: str):
    db = E.OmanDatabase.from_frames(pd.read_csv(io.StringIO(nat_csv)), pd.read_csv(io.StringIO(loc_csv)),
                                    pd.read_csv(io.StringIO(src_csv)))
    p = E.inputs_from_dict(json.loads(inp_json))
    cfg = json.loads(cfg_json)
    params = {lab: E.SENSITIVITY_PARAMS[lab] for lab in cfg["params"]}
    ranges = {lab: (cfg["ranges"][lab][0] / 100, cfg["ranges"][lab][1] / 100) for lab in cfg["params"]}
    sens = E.sensitivity(p, db, metric=cfg["metric"], params=params, ranges=ranges)
    r = cfg["spider_range"] / 100
    steps = [round(-r + i * 2 * r / 6, 4) for i in range(7)]
    sp = E.spider(p, db, steps=steps, params=params, metric=cfg["metric"])
    return sens, sp


def fmt_money(x):
    return "n/a" if x is None else f"{x/1e6:,.2f} M"


def fmt_pct(x):
    return "n/a" if x is None else f"{x*100:.2f}%"


def fmt_years(x):
    return "not recovered" if x is None else f"{x:.1f} y"


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
db = get_db()
st.sidebar.title("🏭 Oman Feasibility Tool")
case_name = st.sidebar.selectbox("Load a project", list(CASES.keys()))
if st.session_state.get("case_name") != case_name:
    st.session_state.case_name = case_name
    st.session_state.case = load_case(case_name)
    st.session_state.scen = json.loads(json.dumps(E.DEFAULT_SCENARIOS))
    st.session_state.chat = []
    st.session_state.ai_text = ""
case = st.session_state.case
K = case_name[:6]  # widget key prefix so widgets reset when the case changes

uploaded = st.sidebar.file_uploader("...or upload a saved project (.json)", type="json")
if uploaded is not None and st.sidebar.button("Load uploaded project"):
    st.session_state.case = json.load(uploaded)
    st.session_state.case_name = "uploaded"
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.subheader("🤖 AI settings")
key_default = secret_key()
api_key = st.sidebar.text_input("Google Gemini API key", value="", type="password",
                                help="Free key from aistudio.google.com. Leave empty to use the built-in analyst.")
api_key = api_key or key_default
model = st.sidebar.text_input("Gemini model", value=ai.DEFAULT_MODEL)
st.sidebar.caption("AI status: " + ("✅ Gemini connected" if api_key else "⚙️ Offline rule-based analyst"))
st.sidebar.markdown("---")
st.sidebar.caption("All values in Omani Rial (OMR). OMR 1 = USD 2.6. Preliminary (±30%) assessment.")

st.title("AI-Enabled Techno-Economic Feasibility Assessment Tool")
st.caption(f"**{case.get('_title', '')}** — {case.get('_notes', '')}")

tabs = st.tabs(["📝 Inputs", "📊 Results", "📈 Sensitivity & scenarios", "📍 Locations",
                "🤖 AI assistant", "🗄️ Oman database", "📄 Report", "ℹ️ Methodology"])

# ---------------------------------------------------------------------------
# 1. Inputs
# ---------------------------------------------------------------------------
with tabs[0]:
    c = case
    with st.expander("📋 New project? Start here: which numbers to enter", expanded=(case_name.startswith("New project"))):
        st.markdown("Fill at least the **★ required** inputs below. Hover over the **(?)** next to any field to see "
                    "what it means, its unit, a typical value and where to find it. Fields you leave at their default keep a "
                    "typical value; utility prices left at **0** use the official Oman tariff.")
        st.dataframe(pd.DataFrame(GUIDE, columns=["★ Input", "Where to find it", "Typical value / tip"]),
                     use_container_width=True, hide_index=True)
        st.info("Don't know the numbers? Open the **AI assistant → Data assistant** tab and type the product name: "
                "it suggests typical starting values that you then check and enter here.")
    with st.expander("1. Project specification", expanded=True):
        a, b, d = st.columns(3)
        product = a.text_input("Product", c["product"], key=K + "prod", help=HELP["prod"])
        location = b.selectbox("Location", db.location_names(),
                               index=db.location_names().index(c["location"]) if c["location"] in db.location_names() else 0,
                               key=K + "loc")
        capacity = d.number_input("Design capacity (t/y)", 1.0, 1e8, float(c["capacity_t_y"]), 1000.0, key=K + "cap", help=HELP["cap"])
        a, b, d, e = st.columns(4)
        hours = a.number_input("Operating hours (h/y)", 1000.0, 8760.0, float(c["operating_hours"]), 10.0, key=K + "hrs", help=HELP["hrs"])
        util = b.slider("Capacity utilization (%)", 10, 100, int(round(c["utilization"] * 100)), key=K + "util", help=HELP["util"]) / 100
        util1 = d.slider("First-year utilization (%)", 10, 100, int(round(c["first_year_utilization"] * 100)), key=K + "util1", help=HELP["util1"]) / 100
        life = e.number_input("Operating life (years)", 5, 40, int(c["lifetime_years"]), key=K + "life", help=HELP["life"])
        a, b = st.columns(2)
        ncon = a.number_input("Construction period (years)", 1, 5, int(c["construction_years"]), key=K + "ncon", help=HELP["ncon"])
        prof_default = ", ".join(str(x) for x in c.get("construction_profile", [1.0]))
        prof_txt = b.text_input("CAPEX spending profile per construction year (fractions)", prof_default, key=K + "prof", help=HELP["prof"])
        try:
            prof = [float(x) for x in prof_txt.split(",")]
        except ValueError:
            prof = [1.0 / ncon] * int(ncon)
            st.warning("Spending profile not understood - equal split used.")

    with st.expander("2. Capital expenditure (CAPEX)", expanded=True):
        a, b, d = st.columns(3)
        pec = a.number_input("Purchased equipment cost, PEC (OMR)", 0.0, 1e11, float(c["purchased_equipment_omr"]), 1e5, key=K + "pec", help=HELP["pec"])
        imp = b.slider("Imported share of equipment (%)", 0, 100, int(round(c.get("imported_equipment_share", 0.8) * 100)), key=K + "imp", help=HELP["imp"]) / 100
        dom = d.slider("Locally purchased share of FCI (VAT base, %)", 0, 100, int(round(c.get("domestic_capex_share", 0.3) * 100)), key=K + "dom", help=HELP["dom"]) / 100
        st.markdown("**Installation and indirect cost factors (fraction of PEC)** — defaults from Peters, Timmerhaus & West")
        f_default = c.get("capex_factors", E.DEFAULT_CAPEX_FACTORS)
        fdf = pd.DataFrame({"Item": list(f_default.keys()), "Factor": list(f_default.values())})
        fdf = st.data_editor(fdf, key=K + "factors", use_container_width=True, num_rows="dynamic")
        factors = {str(r["Item"]): float(r["Factor"]) for _, r in fdf.iterrows() if pd.notna(r["Factor"])}
        a, b, d, e = st.columns(4)
        cont = a.number_input("Contingency (% of direct+indirect)", 0.0, 100.0, float(c.get("contingency_pct", 0.15)) * 100, key=K + "cont", help=HELP["cont"]) / 100
        locf = b.number_input("Location / construction factor", 0.5, 2.0, float(c.get("location_factor", 1.0)), 0.05, key=K + "locf", help=HELP["locf"])
        wcm = d.number_input("Working capital (months of OPEX)", 0.0, 12.0, float(c.get("working_capital_months_opex", 2.0)), 0.5, key=K + "wc")
        land = e.number_input("Land area (m²)", 0.0, 1e8, float(c.get("land_area_m2", 100000)), 1000.0, key=K + "land", help=HELP["land"])

    with st.expander("3. Operating expenditure (OPEX)", expanded=True):
        st.markdown("**Raw materials** (quantity per tonne of product)")
        rm_default = pd.DataFrame(c.get("raw_materials", []) or [{"name": "", "qty_per_t": 0.0, "unit": "t", "price_omr_per_unit": 0.0, "imported": False}])
        st.caption("ℹ️ " + HELP["rm"])
        rm_df = st.data_editor(rm_default, key=K + "rm", num_rows="dynamic", use_container_width=True)
        raw = [dict(name=str(r.get("name", "")), qty_per_t=float(r.get("qty_per_t", 0) or 0), unit=str(r.get("unit", "")),
                    price_omr_per_unit=float(r.get("price_omr_per_unit", 0) or 0), imported=bool(r.get("imported", False)))
               for _, r in rm_df.iterrows() if float(r.get("qty_per_t", 0) or 0) > 0]
        st.markdown("**Utilities** — leave the price at 0 to use the Oman database tariff")
        a, b, d, e = st.columns(4)
        elec = a.number_input("Electricity (kWh/t)", 0.0, 1e6, float(c.get("electricity_kwh_per_t", 0)), key=K + "elec", help=HELP["elec"])
        elecp = a.number_input(f"Electricity price (OMR/kWh) [db: {db.nat('electricity_tariff')}]", 0.0, 1.0,
                               float(c.get("electricity_price_omr_kwh") or 0.0), 0.0005, format="%.4f", key=K + "elecp", help=HELP["elecp"])
        water = b.number_input("Water (m³/t)", 0.0, 1e4, float(c.get("water_m3_per_t", 0)), key=K + "water", help=HELP["water"])
        waterp = b.number_input(f"Water price (OMR/m³) [db: {db.nat('water_tariff')}]", 0.0, 10.0,
                                float(c.get("water_price_omr_m3") or 0.0), 0.01, key=K + "waterp", help=HELP["waterp"])
        gas = d.number_input("Natural gas (MMBtu/t)", 0.0, 1e4, float(c.get("gas_mmbtu_per_t", 0)), key=K + "gas", help=HELP["gas"])
        gasp = d.number_input(f"Gas price (USD/MMBtu) [db: {db.nat('natural_gas_price')}]", 0.0, 50.0,
                              float(c.get("gas_price_usd_mmbtu") or 0.0), 0.05, key=K + "gasp", help=HELP["gasp"])
        lpg = e.number_input("LPG (t/t)", 0.0, 100.0, float(c.get("lpg_t_per_t", 0)), 0.01, format="%.3f", key=K + "lpg", help=HELP["lpg"])
        lpgp = e.number_input(f"LPG price (USD/t) [db: {db.nat('lpg_price')}]", 0.0, 5000.0,
                              float(c.get("lpg_price_usd_t") or 0.0), 5.0, key=K + "lpgp", help=HELP["lpgp"])
        a, b = st.columns(2)
        othv = a.number_input("Other variable cost (OMR/t) — catalysts, chemicals", 0.0, 1e5, float(c.get("other_variable_omr_per_t", 0)), key=K + "othv", help=HELP["othv"])
        logi = b.number_input("Logistics (OMR/t)", 0.0, 1e5, float(c.get("logistics_omr_per_t", 0)), key=K + "logi", help=HELP["logi"])
        st.markdown("**Manpower and fixed costs**")
        a, b, d, e = st.columns(4)
        om = a.number_input("Omani staff", 0, 10000, int(c.get("omani_staff", 50)), key=K + "om", help=HELP["om"])
        oms = b.number_input(f"Omani salary (OMR/month, min {db.nat('min_wage_omani'):.0f})", 0.0, 1e5, float(c.get("omani_salary_omr_month", 820)), key=K + "oms", help=HELP["oms"])
        ex = d.number_input("Expatriate staff", 0, 10000, int(c.get("expat_staff", 50)), key=K + "ex", help=HELP["ex"])
        exs = e.number_input("Expatriate salary (OMR/month)", 0.0, 1e5, float(c.get("expat_salary_omr_month", 700)), key=K + "exs", help=HELP["exs"])
        tot_staff = om + ex
        L = db.loc(location)
        if tot_staff and om / tot_staff * 100 < float(L["omanisation_pct"]):
            st.warning(f"Omanisation is {om/tot_staff*100:.0f}% — below the {L['omanisation_pct']}% reference for {location}.")
        a, b, d, e = st.columns(4)
        maint = a.number_input("Maintenance (% of FCI/y)", 0.0, 20.0, float(c.get("maintenance_pct_fci", 0.03)) * 100, key=K + "maint", help=HELP["maint"]) / 100
        ins = b.number_input("Insurance (% of FCI/y)", 0.0, 10.0, float(c.get("insurance_pct_fci", 0.01)) * 100, key=K + "ins", help=HELP["ins"]) / 100
        ovh = d.number_input("Overhead (% of labour)", 0.0, 200.0, float(c.get("overhead_pct_labour", 0.5)) * 100, key=K + "ovh", help=HELP["ovh"]) / 100
        othf = e.number_input("Other fixed costs (OMR/y)", 0.0, 1e9, float(c.get("other_fixed_omr_y", 0)), key=K + "othf", help=HELP["othf"])

    with st.expander("4. Revenue", expanded=True):
        a, b, d = st.columns(3)
        price = a.number_input("Product selling price (OMR/t)", 0.0, 1e6, float(c["product_price_omr_t"]), 1.0, key=K + "price", help=HELP["price"])
        b.metric("Equivalent price", f"USD {price*db.nat('usd_per_omr'):,.0f}/t")
        pesc = d.number_input("Annual price escalation (%)", -10.0, 10.0, float(c.get("price_escalation", 0)) * 100, key=K + "pesc", help=HELP["pesc"]) / 100
        cesc = d.number_input("Annual cost escalation (%)", -10.0, 10.0, float(c.get("cost_escalation", 0)) * 100, key=K + "cesc", help=HELP["cesc"]) / 100
        st.markdown("**By-products** (quantity per tonne of main product)")
        bp_default = pd.DataFrame(c.get("byproducts", []) or [{"name": "", "qty_per_t": 0.0, "price_omr_per_unit": 0.0}])
        st.caption("ℹ️ " + HELP["byp"])
        bp_df = st.data_editor(bp_default, key=K + "bp", num_rows="dynamic", use_container_width=True)
        byp = [dict(name=str(r.get("name", "")), qty_per_t=float(r.get("qty_per_t", 0) or 0),
                    price_omr_per_unit=float(r.get("price_omr_per_unit", 0) or 0))
               for _, r in bp_df.iterrows() if float(r.get("qty_per_t", 0) or 0) > 0]

    with st.expander("5. Financing, taxation and economics", expanded=True):
        a, b, d, e = st.columns(4)
        debt = a.slider("Debt share of FCI (%)", 0, 90, int(round(c.get("debt_fraction", 0.6) * 100)), key=K + "debt", help=HELP["debt"]) / 100
        rate = b.number_input(f"Interest rate (%) [CBO avg {db.nat('bank_lending_rate')}%]", 0.0, 30.0, float(c.get("interest_rate", 0.0533)) * 100, key=K + "rate", help=HELP["rate"]) / 100
        tenor = d.number_input("Loan tenor (years)", 1, 30, int(c.get("loan_tenor_years", 12)), key=K + "tenor", help=HELP["tenor"])
        disc = e.number_input("Discount rate (%)", 0.0, 40.0, float(c.get("discount_rate", 0.10)) * 100, key=K + "disc", help=HELP["disc"]) / 100
        a, b, d, e = st.columns(4)
        depy = a.number_input("Depreciation period (years, straight line)", 1, 40, int(c.get("depreciation_years", 15)), key=K + "depy", help=HELP["depy"])
        vatrec = b.slider("Recoverable share of input VAT (%)", 0, 100, int(round(c.get("vat_recoverable_fraction", 1.0) * 100)), key=K + "vatrec", help=HELP["vatrec"]) / 100
        hol_default = int(L["tax_holiday_years"])
        hol = d.number_input(f"Tax holiday (years) [zone default {hol_default}]", 0, 60, hol_default, key=K + "hol" + location, help="Years with no corporate tax. The default comes from the zone (e.g. Duqm and Salalah up to 30 years, Madayn 5, mainland 0).")
        taxr = e.number_input(f"Corporate tax rate (%) [db {db.nat('corporate_tax_rate')}]", 0.0, 60.0, db.nat("corporate_tax_rate"), key=K + "taxr", help=HELP["taxr"])
        st.info(f"**{location}** — {L['zone_type']}. Tax holiday: {L['tax_holiday_note']}. "
                f"Customs on imported equipment: {L['customs_on_imported_capex_pct']}%. "
                f"VAT applies: {'yes' if int(L['vat_applies']) else 'no (special zone)'}. "
                f"Land rent: OMR {L['land_rent_omr_m2_y']}/m²/y. {L['notes']}")

    inp = E.ProjectInputs(
        product=product, location=location, capacity_t_y=capacity, operating_hours=hours, utilization=util,
        first_year_utilization=util1, lifetime_years=int(life), construction_years=int(ncon), construction_profile=prof,
        purchased_equipment_omr=pec, capex_factors=factors, imported_equipment_share=imp, domestic_capex_share=dom,
        contingency_pct=cont, location_factor=locf, working_capital_months_opex=wcm, land_area_m2=land,
        raw_materials=raw, electricity_kwh_per_t=elec, electricity_price_omr_kwh=elecp or None,
        water_m3_per_t=water, water_price_omr_m3=waterp or None, gas_mmbtu_per_t=gas, gas_price_usd_mmbtu=gasp or None,
        lpg_t_per_t=lpg, lpg_price_usd_t=lpgp or None,
        other_variable_omr_per_t=othv, logistics_omr_per_t=logi, omani_staff=int(om), expat_staff=int(ex),
        omani_salary_omr_month=oms, expat_salary_omr_month=exs, maintenance_pct_fci=maint, insurance_pct_fci=ins,
        overhead_pct_labour=ovh, other_fixed_omr_y=othf, product_price_omr_t=price, byproducts=byp,
        price_escalation=pesc, cost_escalation=cesc, debt_fraction=debt, interest_rate=rate, loan_tenor_years=int(tenor),
        discount_rate=disc, depreciation_years=int(depy), vat_recoverable_fraction=vatrec,
        tax_rate_override=taxr, tax_holiday_override=int(hol),
    )
    save = E.inputs_to_dict(inp)
    save["_title"], save["_notes"] = case.get("_title", "Saved project"), case.get("_notes", "")
    st.download_button("💾 Save project inputs (.json)", json.dumps(save, indent=2), file_name="project_inputs.json")

    # ---- live input check
    st.markdown("#### ✅ Input check")
    var_cost_t = (sum(r["qty_per_t"] * r["price_omr_per_unit"] for r in raw) + othv + logi)
    checks = [
        ("Product name entered", product.strip() not in ("", "Product")),
        ("Design capacity entered", capacity > 0),
        ("Equipment cost (PEC) entered", pec > 0),
        ("Raw materials or utilities entered", bool(raw) or elec > 0 or gas > 0 or lpg > 0 or water > 0),
        ("Selling price entered", price > 0),
        ("Selling price is above the raw material and other variable costs per tonne", price > var_cost_t),
        ("Staff entered", (om + ex) > 0),
        ("Discount rate entered", disc > 0),
    ]
    done = sum(ok for _, ok in checks)
    st.progress(done / len(checks), text=f"{done} of {len(checks)} checks passed")
    cols = st.columns(2)
    for i, (label, ok) in enumerate(checks):
        cols[i % 2].markdown(("✅ " if ok else "⚠️ ") + label)
    if done < len(checks):
        st.warning("Some inputs look missing or unrealistic. The results will still be calculated, but check the ⚠️ items.")

# ---------------------------------------------------------------------------
# Run the model
# ---------------------------------------------------------------------------
n_df, l_df, s_df = load_db_frames()
with st.spinner("Calculating..."):
    inp_json = json.dumps(E.inputs_to_dict(inp), default=str)
    res, msp, sc, loc_df = compute_all(inp_json, n_df.to_csv(index=False), l_df.to_csv(index=False),
                                       s_df.to_csv(index=False), json.dumps(st.session_state.scen))
    # sensitivity settings chosen by the user in the Sensitivity tab (kept in session state)
    if "sens_cfg" not in st.session_state:
        st.session_state.sens_cfg = {
            "metric": "NPV", "spider_range": 30,
            "params": list(E.DEFAULT_SENSITIVITY),
            "ranges": {lab: [-20.0, 20.0] for lab in E.SENSITIVITY_PARAMS}}
    sens, sp = compute_sensitivity(inp_json, n_df.to_csv(index=False), l_df.to_csv(index=False),
                                   s_df.to_csv(index=False), json.dumps(st.session_state.sens_cfg))
summary = ai.results_summary(res, loc_df, sens, sc, msp)

# ---------------------------------------------------------------------------
# 2. Results
# ---------------------------------------------------------------------------
with tabs[1]:
    verdict_ok = res["NPV"] > 0
    (st.success if verdict_ok else st.error)(
        f"{'✅ Economically attractive' if verdict_ok else '❌ Not viable'} under current assumptions — "
        f"NPV {fmt_money(res['NPV'])} OMR at {inp.discount_rate*100:.1f}% discount rate.")
    m = st.columns(4)
    m[0].metric("Total capital investment (TCI)", fmt_money(res["TCI"]))
    m[1].metric("NPV", fmt_money(res["NPV"]))
    m[2].metric("IRR (project)", fmt_pct(res["IRR"]))
    m[3].metric("Equity IRR", fmt_pct(res["equity_IRR"]))
    m = st.columns(4)
    m[0].metric("Annual revenue", fmt_money(res["annual_revenue"]))
    m[1].metric("Annual net profit (avg)", fmt_money(res["annual_net_profit"]))
    m[2].metric("ROI", fmt_pct(res["ROI"]))
    m[3].metric("Simple / discounted payback", f"{fmt_years(res['payback_simple'])} / {fmt_years(res['payback_discounted'])}")
    m = st.columns(4)
    m[0].metric("Annual variable OPEX", fmt_money(res["annual_variable_opex"]))
    m[1].metric("Annual fixed OPEX", fmt_money(res["annual_fixed_opex"]))
    m[2].metric("Unit production cost", f"OMR {res['unit_production_cost']:,.1f}/t")
    m[3].metric("LCOP / Min. selling price", "n/a" if msp is None else f"OMR {msp:,.1f}/t")
    st.metric("Break-even production", f"{res['breakeven_t_y']:,.0f} t/y ({res['breakeven_pct_capacity']*100:.1f}% of capacity)")
    st.caption("Payback is counted from the start of construction (year 0). NPV/IRR use unlevered project cash flows; "
               "financing only affects equity IRR, net profit and ROI (no double counting).")

    # ---- quick what-if panel (instant, does not change the saved inputs)
    st.markdown("#### 🎛️ Quick what-if: move the sliders and watch the results change")
    w1, w2, w3, w4 = st.columns(4)
    d_price = w1.slider("Product price (%)", -50, 50, 0, 5, key=K + "wi_price")
    d_util = w2.slider("Utilization (%)", -50, 10, 0, 5, key=K + "wi_util")
    d_pec = w3.slider("Equipment cost (%)", -50, 50, 0, 5, key=K + "wi_pec")
    d_energy = w4.slider("Energy prices (%)", -50, 50, 0, 5, key=K + "wi_energy",
                         help="Changes electricity, gas and LPG prices together.")
    if any([d_price, d_util, d_pec, d_energy]):
        q = inp.copy()
        q.product_price_omr_t *= 1 + d_price / 100
        q.utilization = min(1.0, q.utilization * (1 + d_util / 100))
        q.purchased_equipment_omr *= 1 + d_pec / 100
        for key_ in ("_electricity", "_gas", "_lpg"):
            E._apply_change(q, key_, 1 + d_energy / 100, db)
        wr = E.run_model(q, db)
        wm = st.columns(4)
        wm[0].metric("NPV (what-if)", fmt_money(wr["NPV"]), fmt_money(wr["NPV"] - res["NPV"]))
        wm[1].metric("IRR (what-if)", fmt_pct(wr["IRR"]),
                     None if (wr["IRR"] is None or res["IRR"] is None) else f"{(wr['IRR'] - res['IRR']) * 100:+.1f} pts")
        wm[2].metric("Unit cost (what-if)", f"OMR {wr['unit_production_cost']:,.1f}/t",
                     f"{wr['unit_production_cost'] - res['unit_production_cost']:+,.1f}", delta_color="inverse")
        wm[3].metric("Payback (what-if)", fmt_years(wr["payback_simple"]))
        (st.success if wr["NPV"] > 0 else st.error)(
            "With these changes the project is " + ("**profitable** ✅" if wr["NPV"] > 0 else "**not profitable** ❌") + ".")
    else:
        st.caption("All sliders at 0 % = the base case above.")

    # ---- interactive charts (hover, zoom)
    st.markdown("#### 📈 Cumulative cash flow (interactive: hover to read values)")
    cf = res["cashflow"].set_index("Year")[["Cumulative project cash flow", "Cumulative discounted cash flow"]] / 1e6
    st.line_chart(cf, y_label="million OMR", x_label="Year")
    st.markdown("#### 💰 Yearly operating cost by item (million OMR)")
    op = {**res["opex_ss"]["variable"], **res["opex_ss"]["fixed"]}
    op = pd.DataFrame({"Item": list(op), "million OMR": [v / 1e6 for v in op.values()]})
    st.bar_chart(op[op["million OMR"] > 0].set_index("Item").sort_values("million OMR", ascending=False), horizontal=True)
    with st.expander("Static charts (same as in the PDF report)"):
        g1, g2 = st.columns(2)
        g1.pyplot(charts.cashflow_chart(res["cashflow"]))
        g2.pyplot(charts.opex_chart(res["opex_ss"]))
    g1, g2 = st.columns(2)
    g1.pyplot(charts.capex_pie(res["capex"]))
    with g2:
        st.markdown("**CAPEX breakdown (OMR)**")
        st.dataframe(pd.DataFrame({"Item": list(res["capex"].keys()), "OMR": [round(v) for v in res["capex"].values()]}),
                     use_container_width=True, hide_index=True)
    plt.close("all")
    st.markdown("**Annual cash flow table (OMR)**")
    st.dataframe(res["cashflow"].round(0), use_container_width=True, hide_index=True)
    st.download_button("⬇️ Download cash flow table (CSV)", res["cashflow"].to_csv(index=False), "cash_flow.csv")

# ---------------------------------------------------------------------------
# 3. Sensitivity & scenarios
# ---------------------------------------------------------------------------
with tabs[2]:
    st.subheader("Sensitivity analysis")
    cfg = st.session_state.sens_cfg
    st.caption("Choose the output, the parameters and how much each one changes. "
               "Plant capacity uses the six-tenths rule for equipment cost (sizing).")
    c1, c2 = st.columns(2)
    metric = c1.selectbox("Output to analyse", list(E.SENSITIVITY_METRICS),
                          index=list(E.SENSITIVITY_METRICS).index(cfg["metric"]),
                          format_func=lambda m: E.SENSITIVITY_METRICS[m])
    spider_range = c2.slider("Range of the spider chart (± %)", 5, 50, int(cfg["spider_range"]), 5)
    cfg_df = pd.DataFrame({"Parameter": list(E.SENSITIVITY_PARAMS),
                           "Include": [lab in cfg["params"] for lab in E.SENSITIVITY_PARAMS],
                           "Low change (%)": [cfg["ranges"][lab][0] for lab in E.SENSITIVITY_PARAMS],
                           "High change (%)": [cfg["ranges"][lab][1] for lab in E.SENSITIVITY_PARAMS]})
    edited = st.data_editor(cfg_df, key=K + "sens_editor", hide_index=True, use_container_width=True,
                            disabled=["Parameter"],
                            column_config={"Low change (%)": st.column_config.NumberColumn(min_value=-90.0, max_value=0.0, step=5.0),
                                           "High change (%)": st.column_config.NumberColumn(min_value=0.0, max_value=200.0, step=5.0)})
    a, b = st.columns(2)
    if a.button("Apply sensitivity settings"):
        chosen = [r["Parameter"] for _, r in edited.iterrows() if r["Include"]]
        if not chosen:
            st.warning("Select at least one parameter.")
        else:
            st.session_state.sens_cfg = {
                "metric": metric, "spider_range": spider_range, "params": chosen,
                "ranges": {r["Parameter"]: [float(r["Low change (%)"]), float(r["High change (%)"])]
                           for _, r in edited.iterrows()}}
            st.rerun()
    if b.button("Reset to default (±20 %)"):
        del st.session_state["sens_cfg"]
        st.rerun()
    g1, g2 = st.columns(2)
    g1.pyplot(charts.tornado_chart(sens, cfg["metric"]))
    g2.pyplot(charts.spider_chart(sp, cfg["metric"]))
    plt.close("all")
    st.dataframe(sens.sort_values("Swing", ascending=False).drop(columns=["Base"]).round(4 if cfg["metric"] == "IRR" else 1),
                 use_container_width=True, hide_index=True)
    st.download_button("⬇️ Download sensitivity table (CSV)", sens.to_csv(index=False), "sensitivity.csv")

    st.subheader("Scenario analysis")
    st.caption("Multipliers applied to the base case (1.0 = unchanged). Edit them, or let the AI propose them.")
    keys = ai.SCENARIO_KEYS
    labels = {"product_price_omr_t": "Product price", "purchased_equipment_omr": "Equipment cost",
              "_raw_materials": "Raw material prices", "_electricity": "Electricity price", "_gas": "Gas price",
              "utilization": "Utilization", "_labour": "Labour cost", "discount_rate": "Discount rate"}
    sdf = pd.DataFrame({name: [st.session_state.scen.get(name, {}).get(k, 1.0) for k in keys]
                        for name in ["Optimistic", "Realistic", "Pessimistic"]}, index=[labels[k] for k in keys])
    sdf = st.data_editor(sdf, key=K + "scen_editor", use_container_width=True)
    a, b = st.columns(2)
    if a.button("Apply scenario multipliers"):
        st.session_state.scen = {name: {k: float(sdf.loc[labels[k], name]) for k in keys
                                        if float(sdf.loc[labels[k], name]) != 1.0}
                                 for name in sdf.columns}
        st.rerun()
    ctx = b.text_input("Describe the main risks for the AI (optional)", "Volatile product prices and equipment cost overruns")
    if b.button("🤖 Generate scenarios with AI"):
        if not api_key:
            st.warning("Add a Gemini API key in the sidebar to generate scenarios with AI.")
        else:
            try:
                out = ai.generate_scenarios(summary, ctx, api_key, model)
                st.session_state.scen_rationale = out.pop("_rationale", "")
                st.session_state.scen = out
                st.rerun()
            except Exception as ex:
                st.error(f"AI request failed: {ex}")
    if st.session_state.get("scen_rationale"):
        st.info("AI rationale: " + st.session_state.scen_rationale)
    st.pyplot(charts.scenario_chart(sc))
    st.dataframe(pd.DataFrame([{"Scenario": k, "NPV (OMR)": round(v["NPV"]), "IRR": fmt_pct(v["IRR"]),
                                "Payback": fmt_years(v["payback_simple"]), "Net profit (avg)": round(v["annual_net_profit"])}
                               for k, v in sc.items()]), use_container_width=True, hide_index=True)
    plt.close("all")

# ---------------------------------------------------------------------------
# 4. Locations
# ---------------------------------------------------------------------------
with tabs[3]:
    st.subheader("Same project evaluated at each location")
    st.caption("Uses each location's land rent, tax holiday, customs and VAT treatment from the Oman database.")
    sel = st.radio("Compare by", ["NPV (OMR)", "IRR"], horizontal=True, key=K + "loc_metric")
    ld = loc_df.set_index("Location")[[sel]]
    if sel == "NPV (OMR)":
        ld = ld / 1e6
        ld.columns = ["NPV (million OMR)"]
    else:
        ld = ld * 100
        ld.columns = ["IRR (%)"]
    st.bar_chart(ld, horizontal=True)
    show = loc_df.copy()
    show["IRR"] = show["IRR"].apply(fmt_pct)
    st.dataframe(show.round(1), use_container_width=True, hide_index=True)
    best = loc_df.iloc[0]
    st.success(f"Highest NPV: **{best['Location']}** (NPV {fmt_money(best['NPV (OMR)'])} OMR).")
    plt.close("all")

# ---------------------------------------------------------------------------
# 5. AI assistant
# ---------------------------------------------------------------------------
with tabs[4]:
    st.subheader("Result interpretation and decision support")
    if st.button("🤖 Interpret results"):
        with st.spinner("Analysing..."):
            try:
                st.session_state.ai_text = ai.interpret(summary, api_key, model)
            except Exception as ex:
                st.error(f"AI request failed ({ex}). Showing the built-in analyst instead.")
                st.session_state.ai_text = ai.rule_based_interpretation(summary)
    if st.session_state.get("ai_text"):
        st.markdown(st.session_state.ai_text)

    st.subheader("Ask about this project")
    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    q = st.chat_input("e.g. Why is the NPV negative? What price makes the project viable?")
    if q:
        st.session_state.chat.append({"role": "user", "content": q})
        try:
            ans = ai.chat(q, summary, st.session_state.chat, api_key, model)
        except Exception as ex:
            ans = f"AI request failed: {ex}"
        st.session_state.chat.append({"role": "assistant", "content": ans})
        st.rerun()

    st.subheader("Data assistant")
    st.caption("Suggests typical literature ranges for a new product. Always verify before use.")
    if st.button("🤖 Suggest typical inputs for this product"):
        try:
            st.markdown(ai.data_assistant(inp.product, inp.capacity_t_y, api_key, model))
        except Exception as ex:
            st.error(f"AI request failed: {ex}")

# ---------------------------------------------------------------------------
# 6. Database
# ---------------------------------------------------------------------------
with tabs[5]:
    st.subheader("Oman-specific economic and regulatory database")
    st.caption("Edit values here to test updates; download the CSV files to make permanent updates in the /data folder.")
    st.markdown("**National parameters**")
    st.session_state.db_nat = st.data_editor(st.session_state.db_nat, key="ed_nat", use_container_width=True)
    st.markdown("**Location-specific parameters**")
    st.session_state.db_loc = st.data_editor(st.session_state.db_loc, key="ed_loc", use_container_width=True, num_rows="dynamic")
    st.markdown("**Sources**")
    st.dataframe(st.session_state.db_src, use_container_width=True, hide_index=True)
    a, b, d = st.columns(3)
    a.download_button("⬇️ national_parameters.csv", st.session_state.db_nat.to_csv(index=False), "national_parameters.csv")
    b.download_button("⬇️ locations.csv", st.session_state.db_loc.to_csv(index=False), "locations.csv")
    d.download_button("⬇️ sources.csv", st.session_state.db_src.to_csv(index=False), "sources.csv")
    if st.button("Reset database to saved files"):
        for k in ("db_nat", "db_loc", "db_src"):
            st.session_state.pop(k, None)
        st.rerun()

# ---------------------------------------------------------------------------
# 7. Report
# ---------------------------------------------------------------------------
with tabs[6]:
    st.subheader("Downloadable preliminary feasibility report")
    include_ai = st.checkbox("Include AI interpretation", value=True)
    if st.button("📄 Generate PDF report"):
        with st.spinner("Building report..."):
            txt = st.session_state.get("ai_text") or ai.rule_based_interpretation(summary)
            pdf = report.build_report(res, msp, sens, sc, loc_df, get_db(), txt if include_ai else "")
            st.session_state.pdf = pdf
    if st.session_state.get("pdf"):
        st.download_button("⬇️ Download report (PDF)", st.session_state.pdf,
                           file_name=f"feasibility_report_{inp.product.split()[0].lower()}.pdf", mime="application/pdf")

# ---------------------------------------------------------------------------
# 8. Methodology
# ---------------------------------------------------------------------------
with tabs[7]:
    st.markdown("""
### Calculation framework
- **FCI** = PEC × (1 + Σ installation/indirect factors) + customs on imported equipment + contingency + non-recoverable VAT (factored method, Peters, Timmerhaus & West).
- **TCI** = FCI + working capital (months of cash OPEX).
- **OPEX** = variable (raw materials, electricity, water, gas, logistics, other) + fixed (labour incl. employer social security for Omanis, overhead, maintenance, insurance, land rent, other).
- **Tax**: corporate income tax on EBIT (project view) or EBT (equity view) after the zone tax holiday; losses carried forward for up to 5 years.
- **Project cash flow** = EBITDA − tax − CAPEX − Δworking capital (unlevered, used for NPV, IRR, payback, MSP).
- **Equity cash flow** adds loan drawdown, interest and annuity principal repayment (used for equity IRR and net profit).
- **NPV** = Σ CFₜ/(1+i)ᵗ, t = 0 at start of construction; **IRR**: NPV = 0 (bisection).
- **ROI** = average annual net profit / TCI. **Unit cost** = (OPEX + depreciation)/production.
- **Break-even capacity** = (fixed OPEX + depreciation)/(price + by-product credit − unit variable cost).
- **LCOP (levelized cost of production) = MSP** = product price giving NPV = 0 at the discount rate (covers capital, operating cost, tax and return on capital).
- **Sensitivity**: ±20% one-at-a-time; **scenarios**: multipliers on several inputs at once; **location comparison**: the same project re-evaluated with each location's database values.

### AI integration
Google Gemini (optional API key) interprets results, generates scenario multipliers from the user's risk description,
suggests typical inputs for new products and answers questions. All numbers come from the deterministic engine; the AI
never changes calculations. Without a key, a transparent rule-based analyst provides the interpretation.
""")
