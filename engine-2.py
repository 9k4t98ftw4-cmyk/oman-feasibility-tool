"""
Techno-economic calculation engine for the Oman Feasibility Assessment Tool.

All money values are in Omani Rial (OMR). Time step = 1 year.
Year index 0 .. (construction_years - 1) are construction years,
then operating years follow. Discounting uses end-of-year convention
with year 0 = first construction year (t = 0).

Two cash-flow views are produced to avoid double counting financing:
  * Project (unlevered) cash flow -> NPV, IRR, payback, MSP
        CF = -CAPEX - dWC + (Revenue - OPEX - Tax_on_EBIT)
  * Equity (levered) cash flow    -> equity IRR, net profit, ROI
        includes loan drawdown, interest and principal repayment
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


# ----------------------------------------------------------------------------
# Financial helper functions
# ----------------------------------------------------------------------------
def npv(rate: float, cashflows) -> float:
    cf = np.asarray(cashflows, dtype=float)
    t = np.arange(len(cf))
    return float(np.sum(cf / (1.0 + rate) ** t))


def irr(cashflows, lo: float = -0.99, hi: float = 5.0, tol: float = 1e-7) -> Optional[float]:
    """IRR by bisection. Returns None if no sign change exists."""
    cf = np.asarray(cashflows, dtype=float)
    f_lo, f_hi = npv(lo, cf), npv(hi, cf)
    if np.isnan(f_lo) or np.isnan(f_hi) or f_lo * f_hi > 0:
        return None
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        f_mid = npv(mid, cf)
        if abs(f_mid) < tol:
            return mid
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return 0.5 * (lo + hi)


def payback(cashflows, rate: float = 0.0) -> Optional[float]:
    """Years from t=0 until cumulative (discounted) cash flow turns positive,
    with linear interpolation inside the year. None if never recovered."""
    cf = np.asarray(cashflows, dtype=float)
    disc = cf / (1.0 + rate) ** np.arange(len(cf))
    cum = np.cumsum(disc)
    for i in range(1, len(cum)):
        if cum[i - 1] < 0 <= cum[i]:
            return (i - 1) + (-cum[i - 1] / disc[i])
    return None


def annuity_payment(principal: float, rate: float, n: int) -> float:
    if n <= 0 or principal <= 0:
        return 0.0
    if rate == 0:
        return principal / n
    return principal * rate / (1 - (1 + rate) ** (-n))


# ----------------------------------------------------------------------------
# Input structure
# ----------------------------------------------------------------------------
DEFAULT_CAPEX_FACTORS = {
    # fractions of purchased equipment cost (PEC) - typical ranges from
    # Peters, Timmerhaus & West, Plant Design and Economics for Chemical Engineers
    "installation": 0.40,
    "instrumentation_piping": 0.50,
    "electrical": 0.10,
    "buildings": 0.20,
    "site_infrastructure": 0.15,
    "engineering_supervision": 0.30,
    "construction_expenses": 0.20,
}


@dataclass
class ProjectInputs:
    # --- project specification
    product: str = "Product"
    location: str = "Duqm (SEZAD)"
    capacity_t_y: float = 100_000.0          # design capacity, t/y
    operating_hours: float = 8_000.0         # h/y (information only)
    utilization: float = 0.90                # capacity utilization (0-1)
    first_year_utilization: float = 0.70     # ramp-up in first operating year
    lifetime_years: int = 20                 # operating years
    construction_years: int = 2
    construction_profile: List[float] = field(default_factory=lambda: [0.4, 0.6])

    # --- CAPEX
    purchased_equipment_omr: float = 50_000_000.0
    capex_factors: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_CAPEX_FACTORS))
    imported_equipment_share: float = 0.80   # share of PEC imported (customs)
    domestic_capex_share: float = 0.30       # share of FCI bought locally (VAT)
    contingency_pct: float = 0.15            # of direct + indirect cost
    location_factor: float = 1.00
    working_capital_months_opex: float = 2.0  # months of cash OPEX
    land_area_m2: float = 100_000.0

    # --- OPEX (per tonne of product unless stated)
    raw_materials: List[Dict] = field(default_factory=list)   # {name, qty_per_t, unit, price_omr_per_unit, imported}
    electricity_kwh_per_t: float = 0.0
    electricity_price_omr_kwh: Optional[float] = None        # None -> national tariff
    water_m3_per_t: float = 0.0
    water_price_omr_m3: Optional[float] = None
    gas_mmbtu_per_t: float = 0.0
    gas_price_usd_mmbtu: Optional[float] = None
    lpg_t_per_t: float = 0.0                  # LPG used as fuel/feed, tonnes per tonne of product
    lpg_price_usd_t: Optional[float] = None   # None = Oman database value
    other_variable_omr_per_t: float = 0.0
    logistics_omr_per_t: float = 0.0
    omani_staff: int = 50
    expat_staff: int = 50
    omani_salary_omr_month: float = 820.0
    expat_salary_omr_month: float = 700.0
    maintenance_pct_fci: float = 0.03
    insurance_pct_fci: float = 0.01
    overhead_pct_labour: float = 0.50
    other_fixed_omr_y: float = 0.0
    opex_domestic_share: float = 0.50        # share of OPEX subject to VAT (mainland)

    # --- revenue
    product_price_omr_t: float = 200.0
    byproducts: List[Dict] = field(default_factory=list)     # {name, qty_per_t, price_omr_per_unit}
    price_escalation: float = 0.0
    cost_escalation: float = 0.0

    # --- financing and economics
    debt_fraction: float = 0.60
    interest_rate: float = 0.0533
    loan_tenor_years: int = 12
    discount_rate: float = 0.10
    depreciation_years: int = 15
    vat_recoverable_fraction: float = 1.0    # 1 = fully recoverable input VAT
    tax_rate_override: Optional[float] = None
    tax_holiday_override: Optional[int] = None

    def copy(self) -> "ProjectInputs":
        return copy.deepcopy(self)


# ----------------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------------
class OmanDatabase:
    def __init__(self, data_dir: str = "data"):
        self.national = pd.read_csv(f"{data_dir}/national_parameters.csv")
        self.locations = pd.read_csv(f"{data_dir}/locations.csv")
        self.sources = pd.read_csv(f"{data_dir}/sources.csv")

    @classmethod
    def from_frames(cls, national: pd.DataFrame, locations: pd.DataFrame, sources: pd.DataFrame) -> "OmanDatabase":
        obj = cls.__new__(cls)
        obj.national, obj.locations, obj.sources = national.copy(), locations.copy(), sources.copy()
        return obj

    def _index(self):
        key = (id(self.national), id(self.locations), len(self.national), len(self.locations))
        if getattr(self, "_key", None) != key:
            self._nat = {str(r["parameter"]): float(r["value"]) for _, r in self.national.iterrows()}
            self._loc = {str(r["location"]): r for _, r in self.locations.iterrows()}
            self._key = key

    def nat(self, name: str) -> float:
        self._index()
        if name not in self._nat:
            raise KeyError(name)
        return self._nat[name]

    def loc(self, name: str) -> pd.Series:
        self._index()
        if name not in self._loc:
            raise KeyError(f"Unknown location: {name}")
        return self._loc[name]

    def location_names(self) -> List[str]:
        return list(self.locations["location"])


# ----------------------------------------------------------------------------
# Core model
# ----------------------------------------------------------------------------
def capex_breakdown(p: ProjectInputs, db: OmanDatabase) -> Dict[str, float]:
    L = db.loc(p.location)
    pec = p.purchased_equipment_omr * p.location_factor * float(L["construction_cost_factor"])
    items = {"Purchased equipment": pec}
    for k, f in p.capex_factors.items():
        items[k.replace("_", " ").capitalize()] = pec * f
    direct_indirect = sum(items.values())
    customs = pec * p.imported_equipment_share * float(L["customs_on_imported_capex_pct"]) / 100.0
    items["Customs duty on imported equipment"] = customs
    contingency = (direct_indirect + customs) * p.contingency_pct
    items["Contingency"] = contingency
    fci_before_vat = direct_indirect + customs + contingency
    vat_rate = db.nat("vat_rate") / 100.0 if int(L["vat_applies"]) == 1 else 0.0
    nonrec_vat = fci_before_vat * p.domestic_capex_share * vat_rate * (1 - p.vat_recoverable_fraction)
    items["Non-recoverable VAT"] = nonrec_vat
    items["Fixed capital investment (FCI)"] = fci_before_vat + nonrec_vat
    return items


def annual_opex(p: ProjectInputs, db: OmanDatabase, production_t: float, fci: float,
                esc_factor: float = 1.0) -> Dict[str, float]:
    L = db.loc(p.location)
    usd = db.nat("usd_per_omr")
    elec_price = p.electricity_price_omr_kwh if p.electricity_price_omr_kwh is not None else db.nat("electricity_tariff")
    water_price = p.water_price_omr_m3 if p.water_price_omr_m3 is not None else db.nat("water_tariff")
    gas_usd = p.gas_price_usd_mmbtu if p.gas_price_usd_mmbtu is not None else db.nat("natural_gas_price")
    lpg_usd = p.lpg_price_usd_t if p.lpg_price_usd_t is not None else db.nat("lpg_price")
    customs_inputs = float(L["customs_on_imported_inputs_pct"]) / 100.0

    rm = 0.0
    for r in p.raw_materials:
        unit_cost = float(r["price_omr_per_unit"]) * (1 + (customs_inputs if r.get("imported") else 0.0))
        rm += float(r["qty_per_t"]) * unit_cost * production_t
    var = {
        "Raw materials": rm * esc_factor,
        "Electricity": p.electricity_kwh_per_t * elec_price * production_t * esc_factor,
        "Water": p.water_m3_per_t * water_price * production_t * esc_factor,
        "Natural gas": p.gas_mmbtu_per_t * (gas_usd / usd) * production_t * esc_factor,
        "LPG": p.lpg_t_per_t * (lpg_usd / usd) * production_t * esc_factor,
        "Logistics": p.logistics_omr_per_t * production_t * esc_factor,
        "Other variable": p.other_variable_omr_per_t * production_t * esc_factor,
    }
    ss = db.nat("employer_social_security") / 100.0
    labour = (p.omani_staff * p.omani_salary_omr_month * (1 + ss) + p.expat_staff * p.expat_salary_omr_month) * 12
    fixed = {
        "Labour": labour * esc_factor,
        "Overhead": labour * p.overhead_pct_labour * esc_factor,
        "Maintenance": fci * p.maintenance_pct_fci * esc_factor,
        "Insurance": fci * p.insurance_pct_fci,
        "Land rent": p.land_area_m2 * float(L["land_rent_omr_m2_y"]) * esc_factor,
        "Other fixed": p.other_fixed_omr_y * esc_factor,
    }
    vat_rate = db.nat("vat_rate") / 100.0 if int(L["vat_applies"]) == 1 else 0.0
    base = sum(var.values()) + sum(fixed.values()) - fixed["Labour"]
    fixed["Non-recoverable VAT on OPEX"] = base * p.opex_domestic_share * vat_rate * (1 - p.vat_recoverable_fraction)
    return {"variable": var, "fixed": fixed}


def run_model(p: ProjectInputs, db: OmanDatabase) -> Dict:
    L = db.loc(p.location)
    # tax_rate_override is given in percent (e.g. 15)
    tax_rate = (p.tax_rate_override if p.tax_rate_override is not None else db.nat("corporate_tax_rate")) / 100.0
    holiday = int(p.tax_holiday_override if p.tax_holiday_override is not None else L["tax_holiday_years"])

    cap = capex_breakdown(p, db)
    fci = cap["Fixed capital investment (FCI)"]
    nC, nO = int(p.construction_years), int(p.lifetime_years)
    prof = np.asarray(p.construction_profile[:nC], dtype=float)
    if len(prof) != nC or prof.sum() <= 0:
        prof = np.ones(nC) / nC
    prof = prof / prof.sum()
    N = nC + nO
    years = np.arange(N)

    # steady-state OPEX (used for working capital)
    prod_ss = p.capacity_t_y * p.utilization
    opex_ss = annual_opex(p, db, prod_ss, fci)
    cash_opex_ss = sum(opex_ss["variable"].values()) + sum(opex_ss["fixed"].values())
    wc = cash_opex_ss * p.working_capital_months_opex / 12.0
    tci = fci + wc

    cols = ["Year", "Phase", "Production (t)", "Revenue", "Variable OPEX", "Fixed OPEX", "Total OPEX",
            "EBITDA", "Depreciation", "EBIT", "Interest", "EBT", "Tax (project)", "Tax (equity)",
            "Net profit", "CAPEX", "Working capital change", "Project cash flow", "Loan drawdown",
            "Principal repayment", "Equity cash flow"]
    rows = []
    debt = fci * p.debt_fraction
    pay = annuity_payment(debt, p.interest_rate, p.loan_tenor_years)
    balance = 0.0
    loss_cf_proj: List[List[float]] = []   # [amount, year_created]
    loss_cf_eq: List[List[float]] = []
    dep_annual = fci / max(1, p.depreciation_years)

    def taxable_after_losses(ebt, pool, op_year):
        """Oman: losses carried forward up to 5 years (FIFO). Returns taxable income."""
        pool[:] = [x for x in pool if op_year - x[1] <= 5]
        if ebt <= 0:
            if ebt < 0:
                pool.append([-ebt, op_year])
            return 0.0
        remaining = ebt
        for x in pool:
            use = min(x[0], remaining)
            x[0] -= use
            remaining -= use
            if remaining <= 0:
                break
        pool[:] = [x for x in pool if x[0] > 1e-9]
        return remaining

    for y in years:
        r = dict.fromkeys(cols, 0.0)
        r["Year"] = int(y)
        if y < nC:
            r["Phase"] = "Construction"
            capex_y = fci * prof[y]
            r["CAPEX"] = -capex_y
            draw = debt * prof[y]
            r["Loan drawdown"] = draw
            balance += draw
            r["Project cash flow"] = -capex_y
            r["Equity cash flow"] = -capex_y + draw
            if y == nC - 1:
                r["Working capital change"] = -wc
                r["Project cash flow"] -= wc
                r["Equity cash flow"] -= wc
            rows.append(r)
            continue

        op = y - nC + 1  # operating year number (1-based)
        r["Phase"] = "Operation"
        util = p.first_year_utilization if op == 1 else p.utilization
        prod = p.capacity_t_y * util
        price_f = (1 + p.price_escalation) ** (op - 1)
        cost_f = (1 + p.cost_escalation) ** (op - 1)
        by_rev = sum(float(b["qty_per_t"]) * float(b["price_omr_per_unit"]) for b in p.byproducts) * prod
        revenue = (prod * p.product_price_omr_t + by_rev) * price_f
        ox = annual_opex(p, db, prod, fci, cost_f)
        var_c = sum(ox["variable"].values())
        fix_c = sum(ox["fixed"].values())
        ebitda = revenue - var_c - fix_c
        dep = dep_annual if op <= p.depreciation_years else 0.0
        ebit = ebitda - dep
        interest = balance * p.interest_rate if op <= p.loan_tenor_years else 0.0
        principal = (pay - interest) if op <= p.loan_tenor_years else 0.0
        principal = min(principal, balance)
        balance -= principal
        ebt = ebit - interest

        in_holiday = op <= holiday
        taxable_p = taxable_after_losses(ebit, loss_cf_proj, op)
        taxable_e = taxable_after_losses(ebt, loss_cf_eq, op)
        tax_p = 0.0 if in_holiday else taxable_p * tax_rate
        tax_e = 0.0 if in_holiday else taxable_e * tax_rate
        net = ebt - tax_e

        wc_change = wc if op == nO else 0.0  # recover working capital at end of life
        proj_cf = ebitda - tax_p + wc_change
        eq_cf = ebitda - interest - principal - tax_e + wc_change

        r.update({"Production (t)": prod, "Revenue": revenue, "Variable OPEX": var_c, "Fixed OPEX": fix_c,
                  "Total OPEX": var_c + fix_c, "EBITDA": ebitda, "Depreciation": dep, "EBIT": ebit,
                  "Interest": interest, "EBT": ebt, "Tax (project)": tax_p, "Tax (equity)": tax_e,
                  "Net profit": net, "Working capital change": wc_change, "Project cash flow": proj_cf,
                  "Principal repayment": principal, "Equity cash flow": eq_cf})
        rows.append(r)

    cf = pd.DataFrame(rows, columns=cols)
    cf["Cumulative project cash flow"] = cf["Project cash flow"].cumsum()
    cf["Discounted project cash flow"] = cf["Project cash flow"] / (1 + p.discount_rate) ** cf["Year"]
    cf["Cumulative discounted cash flow"] = cf["Discounted project cash flow"].cumsum()

    proj = cf["Project cash flow"].values
    eq = cf["Equity cash flow"].values
    op_rows = cf[cf["Phase"] == "Operation"]
    ss_rows = op_rows.iloc[1:] if len(op_rows) > 1 else op_rows

    # steady-state (average of normal operating years, excluding ramp-up year)
    avg_prod = ss_rows["Production (t)"].mean()
    avg_rev = ss_rows["Revenue"].mean()
    avg_var = ss_rows["Variable OPEX"].mean()
    avg_fix = ss_rows["Fixed OPEX"].mean()
    avg_net = op_rows["Net profit"].mean()
    unit_var = avg_var / avg_prod if avg_prod else float("nan")
    unit_cost = (avg_var + avg_fix + dep_annual) / avg_prod if avg_prod else float("nan")
    by_unit = sum(float(b["qty_per_t"]) * float(b["price_omr_per_unit"]) for b in p.byproducts)
    margin = p.product_price_omr_t + by_unit - unit_var
    be_t = (avg_fix + dep_annual) / margin if margin > 0 else float("nan")

    res = {
        "inputs": p,
        "capex": cap,
        "FCI": fci,
        "working_capital": wc,
        "TCI": tci,
        "debt": debt,
        "equity_investment": tci - debt,
        "opex_ss": opex_ss,
        "annual_variable_opex": avg_var,
        "annual_fixed_opex": avg_fix,
        "annual_revenue": avg_rev,
        "annual_net_profit": avg_net,
        "unit_production_cost": unit_cost,
        "unit_variable_cost": unit_var,
        "NPV": npv(p.discount_rate, proj),
        "IRR": irr(proj),
        "equity_IRR": irr(eq),
        "ROI": avg_net / tci if tci else float("nan"),
        "payback_simple": payback(proj, 0.0),
        "payback_discounted": payback(proj, p.discount_rate),
        "breakeven_t_y": be_t,
        "breakeven_pct_capacity": be_t / p.capacity_t_y if p.capacity_t_y else float("nan"),
        "tax_rate": tax_rate,
        "tax_holiday": holiday,
        "cashflow": cf,
    }
    return res


# ----------------------------------------------------------------------------
# Derived analyses
# ----------------------------------------------------------------------------
def minimum_selling_price(p: ProjectInputs, db: OmanDatabase, tol: float = 0.01) -> Optional[float]:
    """Product price (OMR/t) that gives project NPV = 0 at the discount rate (secant + bisection fallback)."""
    def f(price):
        q = p.copy()
        q.product_price_omr_t = price
        return run_model(q, db)["NPV"]
    x0 = max(1.0, p.product_price_omr_t)
    x1 = x0 * 1.2
    f0, f1 = f(x0), f(x1)
    for _ in range(30):
        if f1 == f0:
            break
        x2 = x1 - f1 * (x1 - x0) / (f1 - f0)
        if x2 < 0:
            x2 = 0.5 * x1
        x0, f0, x1 = x1, f1, x2
        f1 = f(x1)
        if abs(x1 - x0) < tol:
            return x1
    # bisection fallback
    lo, hi = 0.0, max(10.0, p.product_price_omr_t * 10)
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        return None
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if flo * fm <= 0:
            hi = mid
        else:
            lo, flo = mid, fm
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)


SENSITIVITY_PARAMS = {
    "Product price": "product_price_omr_t",
    "Purchased equipment cost": "purchased_equipment_omr",
    "Capacity utilization": "utilization",
    "Raw material prices": "_raw_materials",
    "Electricity price": "_electricity",
    "Natural gas price": "_gas",
    "LPG price": "_lpg",
    "Discount rate": "discount_rate",
    "Labour cost": "_labour",
    "Water price": "_water",
    "Plant capacity": "capacity_t_y",
    "Logistics cost": "logistics_omr_per_t",
    "Maintenance cost": "maintenance_pct_fci",
    "Corporate tax rate": "_tax",
}

# parameters shown by default in the sensitivity analysis (the user can add or remove any)
DEFAULT_SENSITIVITY = ["Product price", "Purchased equipment cost", "Capacity utilization",
                       "Raw material prices", "Electricity price", "Natural gas price",
                       "Discount rate", "Labour cost"]

# output indicators the sensitivity analysis can be run on
SENSITIVITY_METRICS = {"NPV": "NPV (OMR)", "IRR": "Project IRR",
                       "unit_production_cost": "Unit production cost (OMR/t)",
                       "payback_simple": "Simple payback (years)"}


def _apply_change(q: ProjectInputs, key: str, factor: float, db: OmanDatabase) -> None:
    if key == "_raw_materials":
        for r in q.raw_materials:
            r["price_omr_per_unit"] = float(r["price_omr_per_unit"]) * factor
    elif key == "_electricity":
        base = q.electricity_price_omr_kwh if q.electricity_price_omr_kwh is not None else db.nat("electricity_tariff")
        q.electricity_price_omr_kwh = base * factor
    elif key == "_lpg":
        base = q.lpg_price_usd_t if q.lpg_price_usd_t is not None else db.nat("lpg_price")
        q.lpg_price_usd_t = base * factor
    elif key == "_gas":
        base = q.gas_price_usd_mmbtu if q.gas_price_usd_mmbtu is not None else db.nat("natural_gas_price")
        q.gas_price_usd_mmbtu = base * factor
    elif key == "_water":
        base = q.water_price_omr_m3 if q.water_price_omr_m3 is not None else db.nat("water_tariff")
        q.water_price_omr_m3 = base * factor
    elif key == "_tax":
        base = q.tax_rate_override if q.tax_rate_override is not None else db.nat("corporate_tax_rate")
        q.tax_rate_override = base * factor
    elif key == "_labour":
        q.omani_salary_omr_month *= factor
        q.expat_salary_omr_month *= factor
    elif key == "capacity_t_y":
        # plant sizing: equipment cost follows the six-tenths rule, PEC2 = PEC1 * (Q2/Q1)^0.6
        q.capacity_t_y *= factor
        q.purchased_equipment_omr *= factor ** 0.6
    elif key == "utilization":
        q.utilization = min(1.0, q.utilization * factor)
        q.first_year_utilization = min(1.0, q.first_year_utilization * factor)
    else:
        setattr(q, key, getattr(q, key) * factor)


def _metric_value(r: Dict, metric: str) -> float:
    v = r.get(metric)
    return float("nan") if v is None else float(v)


def sensitivity(p: ProjectInputs, db: OmanDatabase, delta: float = 0.20, metric: str = "NPV",
                params: Optional[Dict[str, str]] = None,
                ranges: Optional[Dict[str, tuple]] = None) -> pd.DataFrame:
    """One-at-a-time sensitivity.

    params : {label: key} of the parameters to test (default: DEFAULT_SENSITIVITY).
    ranges : {label: (low_change, high_change)} as fractions, e.g. (-0.3, 0.1).
             Parameters without an entry use (-delta, +delta).
    metric : 'NPV', 'IRR', 'unit_production_cost' or 'payback_simple'.
    """
    if params is None:
        params = {k: SENSITIVITY_PARAMS[k] for k in DEFAULT_SENSITIVITY}
    ranges = ranges or {}
    base = _metric_value(run_model(p, db), metric)
    out = []
    for label, key in params.items():
        lo, hi = ranges.get(label, (-delta, delta))
        vals = {}
        for tag, ch in (("low", lo), ("high", hi)):
            q = p.copy()
            _apply_change(q, key, 1 + ch, db)
            vals[tag] = _metric_value(run_model(q, db), metric)
        out.append({"Parameter": label, "Low change (%)": lo * 100, "High change (%)": hi * 100,
                    f"{metric} at low": vals["low"], f"{metric} at high": vals["high"],
                    "Swing": abs(vals["high"] - vals["low"]), "Base": base})
    return pd.DataFrame(out).sort_values("Swing", ascending=True).reset_index(drop=True)


def spider(p: ProjectInputs, db: OmanDatabase, steps=(-0.3, -0.2, -0.1, 0, 0.1, 0.2, 0.3),
           params: Optional[Dict[str, str]] = None, metric: str = "NPV") -> pd.DataFrame:
    if params is None:
        params = {k: SENSITIVITY_PARAMS[k] for k in DEFAULT_SENSITIVITY}
    rows = []
    for label, key in params.items():
        for s_ in steps:
            q = p.copy()
            _apply_change(q, key, 1 + s_, db)
            rows.append({"Parameter": label, "Change (%)": s_ * 100,
                         metric: _metric_value(run_model(q, db), metric)})
    return pd.DataFrame(rows)


DEFAULT_SCENARIOS = {
    "Optimistic": {"product_price_omr_t": 1.10, "purchased_equipment_omr": 0.90, "_raw_materials": 0.90,
                   "_electricity": 0.90, "_gas": 0.90, "utilization": 1.05},
    "Realistic": {},
    "Pessimistic": {"product_price_omr_t": 0.90, "purchased_equipment_omr": 1.15, "_raw_materials": 1.10,
                    "_electricity": 1.10, "_gas": 1.10, "utilization": 0.90},
}


def scenarios(p: ProjectInputs, db: OmanDatabase, definitions: Optional[Dict[str, Dict[str, float]]] = None) -> Dict[str, Dict]:
    definitions = definitions or DEFAULT_SCENARIOS
    out = {}
    for name, changes in definitions.items():
        q = p.copy()
        for key, fac in changes.items():
            _apply_change(q, key, fac, db)
        out[name] = run_model(q, db)
    return out


def compare_locations(p: ProjectInputs, db: OmanDatabase, locations: Optional[List[str]] = None,
                      with_msp: bool = True) -> pd.DataFrame:
    locations = locations or db.location_names()
    rows = []
    for loc in locations:
        q = p.copy()
        q.location = loc
        q.tax_holiday_override = None
        r = run_model(q, db)
        L = db.loc(loc)
        rows.append({
            "Location": loc,
            "Zone type": L["zone_type"],
            "Tax holiday (y)": r["tax_holiday"],
            "Land rent (OMR/y)": r["opex_ss"]["fixed"]["Land rent"],
            "FCI (OMR)": r["FCI"],
            "TCI (OMR)": r["TCI"],
            "NPV (OMR)": r["NPV"],
            "IRR": r["IRR"],
            "Payback (y)": r["payback_simple"],
            "MSP (OMR/t)": minimum_selling_price(q, db) if with_msp else None,
        })
    return pd.DataFrame(rows).sort_values("NPV (OMR)", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------
# Serialization helpers (case studies)
# ----------------------------------------------------------------------------
def inputs_from_dict(d: Dict) -> ProjectInputs:
    p = ProjectInputs()
    for k, v in d.items():
        if hasattr(p, k):
            setattr(p, k, copy.deepcopy(v))
    return p


def inputs_to_dict(p: ProjectInputs) -> Dict:
    return copy.deepcopy(p.__dict__)
