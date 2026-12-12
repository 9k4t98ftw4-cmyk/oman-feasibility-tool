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
