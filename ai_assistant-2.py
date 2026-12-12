"""
AI layer of the tool.

* If a Google Gemini API key is available (Streamlit secrets or the sidebar),
  results are sent to the Gemini REST API for interpretation, scenario
  generation, data assistance and Q&A.
* Without a key, a transparent rule-based analyst produces the
  interpretation, so the tool still works offline.

The AI never changes the economic calculations: it only explains results,
proposes inputs (which the user must review) and answers questions.
"""
from __future__ import annotations

import json
import re
from typing import Dict, List, Optional

import requests

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
DEFAULT_MODEL = "gemini-2.5-flash"

SYSTEM_PROMPT = (
    "You are an engineering-economics assistant inside a techno-economic feasibility tool for industrial "
    "projects in Oman. Use only the numbers provided in the context. Do not invent data, prices or sources. "
    "If information is missing, say so. Keep answers concise and practical for an investor. Currency is OMR."
)


def _fmt(x, pct=False, money=True):
    if x is None:
        return "n/a"
    if pct:
        return f"{x*100:.1f}%"
    if money:
        return f"OMR {x/1e6:,.2f} million"
    return f"{x:,.2f}"


def results_summary(res: Dict, loc_df=None, sens_df=None, sc=None, msp=None) -> Dict:
    p = res["inputs"]
    s = {
        "product": p.product,
        "location": p.location,
        "capacity_t_per_year": p.capacity_t_y,
        "utilization": p.utilization,
        "project_life_years": p.lifetime_years,
        "discount_rate": p.discount_rate,
        "TCI_OMR": round(res["TCI"]),
        "FCI_OMR": round(res["FCI"]),
        "annual_revenue_OMR": round(res["annual_revenue"]),
        "annual_variable_opex_OMR": round(res["annual_variable_opex"]),
        "annual_fixed_opex_OMR": round(res["annual_fixed_opex"]),
        "annual_net_profit_OMR": round(res["annual_net_profit"]),
        "unit_production_cost_OMR_per_t": round(res["unit_production_cost"], 2),
        "product_price_OMR_per_t": p.product_price_omr_t,
        "minimum_selling_price_OMR_per_t": round(msp, 2) if msp else None,
        "LCOP_levelized_cost_of_production_OMR_per_t (same as MSP)": round(msp, 2) if msp else None,
        "NPV_OMR": round(res["NPV"]),
        "IRR": res["IRR"],
        "equity_IRR": res["equity_IRR"],
        "ROI": res["ROI"],
        "simple_payback_years_from_start_of_construction": res["payback_simple"],
        "discounted_payback_years": res["payback_discounted"],
        "breakeven_fraction_of_capacity": res["breakeven_pct_capacity"],
        "tax_holiday_years": res["tax_holiday"],
        "largest_opex_items": sorted({**res["opex_ss"]["variable"], **res["opex_ss"]["fixed"]}.items(),
                                     key=lambda kv: -kv[1])[:4],
    }
    if sens_df is not None:
        s["sensitivity_ranked_by_NPV_swing"] = list(sens_df.sort_values("Swing", ascending=False)["Parameter"])
        low_col = [c for c in sens_df.columns if c.endswith("at low")]
        s["sensitivity_output"] = low_col[0][:-len(" at low")] if low_col else "NPV"
    if loc_df is not None:
        s["location_ranking_by_NPV"] = [(r["Location"], round(r["NPV (OMR)"])) for _, r in loc_df.iterrows()]
    if sc is not None:
        s["scenario_NPV_OMR"] = {k: round(v["NPV"]) for k, v in sc.items()}
    return s


# ----------------------------------------------------------------------------
# Gemini
# ----------------------------------------------------------------------------
def call_gemini(prompt: str, api_key: str, model: str = DEFAULT_MODEL, timeout: int = 60) -> str:
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3},
    }
    r = requests.post(GEMINI_URL.format(model=model, key=api_key), json=body, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini API error {r.status_code}: {r.text[:300]}")
    data = r.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError):
        raise RuntimeError(f"Unexpected Gemini response: {json.dumps(data)[:300]}")


def interpret(summary: Dict, api_key: Optional[str], model: str = DEFAULT_MODEL) -> str:
    if api_key:
        prompt = (
            "Interpret these feasibility results for an investor. Give: (1) an overall verdict, "
            "(2) the three main drivers of the result, (3) key risks, (4) what would need to change to make "
            "the project viable (if it is not), (5) a recommended location with reason. Use bullet points.\n\n"
            f"RESULTS (JSON):\n{json.dumps(summary, default=str)}"
        )
        return call_gemini(prompt, api_key, model)
    return rule_based_interpretation(summary)


def chat(question: str, summary: Dict, history: List[Dict], api_key: Optional[str], model: str = DEFAULT_MODEL) -> str:
    if not api_key:
        return ("The AI chat needs a Google Gemini API key (free tier available at aistudio.google.com). "
                "Add it in the sidebar. The built-in analyst interpretation is shown above.")
    convo = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in history[-6:])
    prompt = (f"Current project results (JSON): {json.dumps(summary, default=str)}\n\n"
              f"Conversation so far:\n{convo}\n\nUSER QUESTION: {question}")
    return call_gemini(prompt, api_key, model)


SCENARIO_KEYS = ["product_price_omr_t", "purchased_equipment_omr", "_raw_materials", "_electricity", "_gas",
                 "utilization", "_labour", "discount_rate"]


def generate_scenarios(summary: Dict, context: str, api_key: Optional[str], model: str = DEFAULT_MODEL) -> Dict:
    """Ask the AI to propose scenario multipliers. Returns {name: {key: factor}}."""
    if not api_key:
        return {}
    prompt = (
        "Propose three investment scenarios (Optimistic, Realistic, Pessimistic) for this project as "
        "MULTIPLIERS applied to the base inputs (1.0 = unchanged). Allowed keys: "
        f"{SCENARIO_KEYS}. Base the multipliers on the risks described by the user and typical market "
        "volatility; keep them within 0.5-1.5. Return ONLY JSON of the form "
        '{"Optimistic": {"key": factor, ...}, "Realistic": {...}, "Pessimistic": {...}, "rationale": "..."}.\n\n'
        f"User context: {context}\nResults: {json.dumps(summary, default=str)}"
    )
    text = call_gemini(prompt, api_key, model)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError("AI did not return JSON")
    data = json.loads(m.group(0))
    out = {}
    for name in ("Optimistic", "Realistic", "Pessimistic"):
        d = data.get(name, {}) or {}
        out[name] = {k: max(0.5, min(1.5, float(v))) for k, v in d.items() if k in SCENARIO_KEYS}
    out["_rationale"] = data.get("rationale", "")
    return out


def data_assistant(product: str, capacity: float, api_key: Optional[str], model: str = DEFAULT_MODEL) -> str:
    if not api_key:
        return "Add a Gemini API key in the sidebar to use the data assistant."
    prompt = (
        f"An investor wants a preliminary estimate for a {product} plant of {capacity:,.0f} t/y in Oman. "
        "List typical ranges (with units) for: main raw materials per tonne of product, electricity kWh/t, "
        "water m3/t, natural gas MMBtu/t, typical staffing, and typical purchased equipment cost order of "
        "magnitude. Clearly label these as indicative literature ranges that the user must verify, and suggest "
        "what kind of source to check (e.g. process design textbooks, licensor data, IRENA/IEA reports). "
        "Do not present them as Oman-specific data."
    )
    return call_gemini(prompt, api_key, model)


# ----------------------------------------------------------------------------
# Offline rule-based analyst (transparent rules, no external calls)
# ----------------------------------------------------------------------------
def rule_based_interpretation(s: Dict) -> str:
    lines = []
    npv, irr, dr = s["NPV_OMR"], s["IRR"], s["discount_rate"]
    if npv > 0:
        lines.append(f"**Verdict: economically attractive.** NPV is {_fmt(npv)} at a {dr*100:.1f}% discount rate"
                     + (f" and the IRR ({_fmt(irr, pct=True)}) exceeds the hurdle rate." if irr else "."))
    else:
        lines.append(f"**Verdict: not viable under the current assumptions.** NPV is {_fmt(npv)} at a "
                     f"{dr*100:.1f}% discount rate" + (f"; the IRR ({_fmt(irr, pct=True)}) is below the hurdle rate." if irr is not None else "; no IRR exists."))
    price, msp = s["product_price_OMR_per_t"], s.get("minimum_selling_price_OMR_per_t")
    if msp:
        gap = (msp - price) / price
        if gap > 0:
            lines.append(f"- The levelized cost of production (LCOP = minimum selling price) is **OMR {msp:,.1f}/t**, {gap*100:.1f}% above the assumed "
                         f"price of OMR {price:,.1f}/t. A price premium or offtake agreement at or above the MSP is needed.")
        else:
            lines.append(f"- The product price (OMR {price:,.1f}/t) is {abs(gap)*100:.1f}% above the LCOP / minimum selling "
                         f"price (OMR {msp:,.1f}/t), which gives a safety margin against price falls.")
    top = s.get("largest_opex_items", [])
    if top:
        tot = s["annual_variable_opex_OMR"] + s["annual_fixed_opex_OMR"]
        name, val = top[0]
        lines.append(f"- The largest operating cost is **{name}** ({val/tot*100:.0f}% of annual OPEX); "
                     "securing a long-term supply contract for it is the most effective cost lever.")
    if s.get("sensitivity_ranked_by_NPV_swing"):
        r = s["sensitivity_ranked_by_NPV_swing"][:3]
        out = {"NPV": "NPV", "IRR": "IRR", "unit_production_cost": "The unit production cost",
               "payback_simple": "The payback period"}.get(s.get("sensitivity_output", "NPV"), "NPV")
        tail = f", followed by {', '.join(r[1:])}" if len(r) > 1 else ""
        lines.append(f"- {out} is most sensitive to **{r[0]}**{tail}.")
    be = s.get("breakeven_fraction_of_capacity")
    if be is not None and be == be:
        risk = "high" if be > 0.8 else "moderate" if be > 0.6 else "low"
        lines.append(f"- Break-even production is {be*100:.0f}% of design capacity, so the operating risk is **{risk}**.")
    pb = s.get("simple_payback_years_from_start_of_construction")
    lines.append(f"- Simple payback: {pb:.1f} years from the start of construction." if pb else
                 "- The investment is not paid back within the project life.")
    if s.get("location_ranking_by_NPV"):
        best = s["location_ranking_by_NPV"][0]
        lines.append(f"- Best location for this project: **{best[0]}** (highest NPV), mainly due to its tax "
                     "holiday, customs/VAT treatment and land rent.")
    if s.get("scenario_NPV_OMR"):
        sc = s["scenario_NPV_OMR"]
        pos = [k for k, v in sc.items() if v > 0]
        lines.append(f"- Scenarios with positive NPV: {', '.join(pos) if pos else 'none'}.")
    lines.append("\n*Generated by the built-in rule-based analyst (no API key). Add a Gemini key for a fuller AI interpretation.*")
    return "\n".join(lines)
