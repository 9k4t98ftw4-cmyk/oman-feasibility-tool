"""Matplotlib charts shared by the Streamlit app and the PDF report."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd

ACCENT = "#1f6fd1"
GREY = "#9aa3ad"
GOOD = "#2e8b57"
BAD = "#c0392b"


def _m(x, pos=None):
    return f"{x/1e6:,.0f}"


def _style(ax, title, ylabel=None):
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)


def cashflow_chart(cf: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(8, 4))
    colors = [GOOD if v >= 0 else BAD for v in cf["Project cash flow"]]
    ax.bar(cf["Year"], cf["Project cash flow"], color=colors, alpha=0.75, label="Annual project cash flow")
    ax.plot(cf["Year"], cf["Cumulative project cash flow"], color=ACCENT, lw=2, label="Cumulative cash flow")
    ax.plot(cf["Year"], cf["Cumulative discounted cash flow"], color=ACCENT, lw=1.5, ls="--",
            label="Cumulative discounted cash flow")
    ax.axhline(0, color="black", lw=0.8)
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(_m))
    ax.set_xlabel("Year (0 = start of construction)")
    _style(ax, "Annual and cumulative project cash flow", "Million OMR")
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    return fig


def capex_pie(capex: dict):
    items = {k: v for k, v in capex.items() if k != "Fixed capital investment (FCI)" and v > 0}
    s = pd.Series(items).sort_values(ascending=True)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(s.index, s.values, color=GREY)
    ax.barh(s.index[-1:], s.values[-1:], color=ACCENT)
    ax.xaxis.set_major_formatter(mtick.FuncFormatter(_m))
    ax.set_xlabel("Million OMR")
    ax.set_title("Fixed capital investment breakdown", loc="left", fontsize=11, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def opex_chart(opex_ss: dict):
    items = {**opex_ss["variable"], **opex_ss["fixed"]}
    s = pd.Series({k: v for k, v in items.items() if v > 0}).sort_values(ascending=True)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(s.index, s.values, color=GREY)
    if len(s):
        ax.barh(s.index[-1:], s.values[-1:], color=ACCENT)
    ax.xaxis.set_major_formatter(mtick.FuncFormatter(lambda x, p: f"{x/1e6:,.1f}"))
    ax.set_xlabel("Million OMR per year (steady state)")
    ax.set_title("Annual operating cost breakdown", loc="left", fontsize=11, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def _metric_fmt(metric: str):
    if metric == "IRR":
        return mtick.FuncFormatter(lambda v, _: f"{v*100:.1f}%"), "Project IRR"
    if metric == "unit_production_cost":
        return mtick.FuncFormatter(lambda v, _: f"{v:,.0f}"), "Unit production cost (OMR/t)"
    if metric == "payback_simple":
        return mtick.FuncFormatter(lambda v, _: f"{v:.1f}"), "Simple payback (years)"
    return mtick.FuncFormatter(_m), "NPV (million OMR)"


def tornado_chart(sens: pd.DataFrame, metric: str = None):
    low_col = [c for c in sens.columns if c.endswith("at low")][0]
    metric = metric or low_col[:-len(" at low")]
    high_col = [c for c in sens.columns if c.endswith("at high")][0]
    base = sens["Base"].iloc[0]
    fmt, label = _metric_fmt(metric)
    fig, ax = plt.subplots(figsize=(8, max(3.0, 0.45 * len(sens) + 1.2)))
    for i, r in sens.iterrows():
        ax.barh(i, r[low_col] - base, left=base, color=BAD, alpha=0.7)
        ax.barh(i, r[high_col] - base, left=base, color=GOOD, alpha=0.7)
    ax.set_yticks(range(len(sens)))
    ax.set_yticklabels([f"{r['Parameter']} ({r['Low change (%)']:+.0f}% / {r['High change (%)']:+.0f}%)"
                        for _, r in sens.iterrows()], fontsize=8)
    ax.axvline(base, color="black", lw=1)
    ax.xaxis.set_major_formatter(fmt)
    ax.set_xlabel(f"{label}; red = low value of parameter, green = high value")
    ax.set_title(f"Sensitivity of {label}", loc="left", fontsize=11, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def spider_chart(sp: pd.DataFrame, metric: str = "NPV"):
    fmt, label = _metric_fmt(metric)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for name, g in sp.groupby("Parameter"):
        ax.plot(g["Change (%)"], g[metric], marker="o", ms=3, label=name)
    if metric == "NPV":
        ax.axhline(0, color="black", lw=0.8)
    ax.yaxis.set_major_formatter(fmt)
    ax.set_xlabel("Change in parameter (%)")
    _style(ax, f"{label} response to parameter changes", label)
    ax.legend(fontsize=7, frameon=False, ncol=2)
    fig.tight_layout()
    return fig


def scenario_chart(sc: dict):
    names = list(sc.keys())
    npvs = [sc[n]["NPV"] for n in names]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    colors = [GOOD if v >= 0 else BAD for v in npvs]
    ax.bar(names, npvs, color=colors, alpha=0.8)
    for i, v in enumerate(npvs):
        irr = sc[names[i]]["IRR"]
        ax.text(i, v, f"{v/1e6:,.1f} M\nIRR {irr*100:.1f}%" if irr is not None else f"{v/1e6:,.1f} M",
                ha="center", va="bottom" if v >= 0 else "top", fontsize=8)
    ax.axhline(0, color="black", lw=0.8)
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(_m))
    _style(ax, "NPV under investment scenarios", "NPV (million OMR)")
    fig.tight_layout()
    return fig


def location_chart(loc_df: pd.DataFrame):
    df = loc_df.sort_values("NPV (OMR)")
    fig, ax = plt.subplots(figsize=(8, 3.6))
    colors = [ACCENT if i == len(df) - 1 else GREY for i in range(len(df))]
    ax.barh(df["Location"], df["NPV (OMR)"], color=colors)
    ax.axvline(0, color="black", lw=0.8)
    ax.xaxis.set_major_formatter(mtick.FuncFormatter(_m))
    ax.set_xlabel("NPV (million OMR)")
    ax.set_title("Location comparison - NPV of the same project", loc="left", fontsize=11, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def _fmt_flow(v: float, unit: str) -> str:
    if v >= 1e6:
        return f"{v/1e6:,.2f} M {unit}"
    if v >= 1e3:
        return f"{v/1e3:,.1f} k {unit}"
    return f"{v:,.1f} {unit}"


def bfd_chart(p):
    """Block flow diagram built from the inputs: feeds and utilities in, product and by-products out.
    Flows are yearly, at the steady-state utilization."""
    from matplotlib.patches import FancyBboxPatch
    prod = p.capacity_t_y * p.utilization
    feeds = [(r["name"] or "Raw material", r["qty_per_t"] * prod, r.get("unit") or "t") for r in p.raw_materials]
    utils = []
    if p.electricity_kwh_per_t > 0:
        utils.append(("Electricity", p.electricity_kwh_per_t * prod / 1000, "MWh/y"))
    if p.water_m3_per_t > 0:
        utils.append(("Water", p.water_m3_per_t * prod, "m³/y"))
    if p.gas_mmbtu_per_t > 0:
        utils.append(("Natural gas", p.gas_mmbtu_per_t * prod, "MMBtu/y"))
    if getattr(p, "lpg_t_per_t", 0) > 0:
        utils.append(("LPG", p.lpg_t_per_t * prod, "t/y"))
    outs = [(p.product or "Product", prod, "t/y", True)] + \
           [(b["name"] or "By-product", b["qty_per_t"] * prod, b.get("unit") or "t", False) for b in p.byproducts]

    n_left = max(len(feeds), 1)
    n_right = max(len(outs), 1)
    H = max(4.0, 1.1 * max(n_left, n_right) + 2.4)
    fig, ax = plt.subplots(figsize=(10, H))
    ax.set_xlim(0, 10); ax.set_ylim(0, H); ax.axis("off")

    def box(x, y, w, h, text, fc="white", ec="#5f6b70", bold=False, fs=9):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc=fc, ec=ec, lw=1.4))
        ax.text(x, y, text, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", wrap=True)

    def arrow(x1, y1, x2, y2, color="#5f6b70"):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.4))

    cy = (H - 1.2) / 2
    # plant
    box(5, cy, 2.6, 1.6, f"{p.product or 'Product'} plant\n{p.capacity_t_y:,.0f} t/y design\n{p.location}",
        fc="#e8f1fb", ec=ACCENT, bold=True, fs=9.5)
    # feeds
    if feeds:
        ys = [cy + (len(feeds) - 1) / 2 * 1.1 - i * 1.1 for i in range(len(feeds))]
        for (name, q, unit), y in zip(feeds, ys):
            box(1.4, y, 2.3, 0.8, f"{name}\n{_fmt_flow(q, unit + '/y')}")
            arrow(2.55, y, 3.7, cy + (y - cy) * 0.3)
    else:
        box(1.4, cy, 2.3, 0.8, "No raw materials\nentered", ec=GREY, fs=8.5)
    # utilities on top
    if utils:
        xs = [5 + (i - (len(utils) - 1) / 2) * 2.05 for i in range(len(utils))]
        for (name, q, unit), x in zip(utils, xs):
            box(x, H - 0.55, 1.9, 0.7, f"{name}\n{_fmt_flow(q, unit)}", fc="#fdf3e6", ec="#e0a458", fs=8.5)
            arrow(x, H - 0.9, 5 + (x - 5) * 0.3, cy + 0.8, color="#e0a458")
    # outputs
    ys = [cy + (len(outs) - 1) / 2 * 1.1 - i * 1.1 for i in range(len(outs))]
    for (name, q, unit, main), y in zip(outs, ys):
        box(8.6, y, 2.3, 0.8, f"{name}\n{_fmt_flow(q, unit if unit.endswith('/y') else unit + '/y')}",
            fc="#eaf6ee" if main else "white", ec=GOOD if main else "#5f6b70", bold=main)
        arrow(6.3, cy + (y - cy) * 0.3, 7.45, y, color=GOOD if main else "#5f6b70")
    ax.text(0.1, 0.15, f"Yearly flows at {p.utilization*100:.0f}% utilization. Feeds left, utilities top, products right.",
            fontsize=8, color="#5f6b70")
    fig.tight_layout()
    return fig
