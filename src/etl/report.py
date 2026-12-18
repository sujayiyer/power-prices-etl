"""Static HTML findings report from the DuckDB marts (the Pages fallback for the dashboard).

Reads marts and reports only, like the Looker Studio dashboard.
"""

from __future__ import annotations

import base64
import html
import io
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Reference categorical palette, fixed order (validated light-mode slots).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update(
    {
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": TEXT_2,
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.axisbelow": True,
        "figure.dpi": 110,
        "savefig.bbox": "tight",
    }
)


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def _bar(labels, values, ylabel, fmt="{:,.0f}") -> str:
    fig, ax = plt.subplots(figsize=(7, 3.2))
    bars = ax.bar([str(x) for x in labels], values, color=SERIES[0], width=0.6)
    ax.bar_label(bars, labels=[fmt.format(v) for v in values], color=TEXT, fontsize=9, padding=2)
    ax.set_ylabel(ylabel)
    ax.grid(axis="x", visible=False)
    return _png(fig)


def _table(rows: list[tuple], headers: list[str]) -> str:
    def cell(v):
        if isinstance(v, float):
            return f"{v:,.1f}"
        return html.escape(str(v))

    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell(v)}</td>" for v in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def build_report(db_path: Path, out: Path) -> Path:
    con = duckdb.connect(str(db_path), read_only=True)

    def q(sql: str) -> list[tuple]:
        return con.execute(sql).fetchall()

    span = q("select min(date_key), max(date_key), count(*) from marts.fct_power_hourly")[0]
    neg_year = q("""
        select year_number, count(*) from reports.rpt_negative_price_hours
        group by 1 order by 1""")
    neg_month = q("""
        select strftime(month_start_date, '%Y-%m'), count(*) from reports.rpt_negative_price_hours
        group by 1 order by 1""")
    by_share = q("""
        select least(floor(renewable_share * 10), 9) * 10 as bucket,
               avg(price_eur_mwh), count(*)
        from marts.fct_power_hourly where renewable_share is not null and price_eur_mwh is not null
        group by 1 order by 1""")
    hi_lo = q("""
        select case when renewable_share >= 0.6 then 'high (>= 60%)'
                    when renewable_share < 0.3 then 'low (< 30%)' end as band,
               avg(price_eur_mwh), count(*)
        from marts.fct_power_hourly where renewable_share is not null
        group by 1 having band is not null order by 1""")
    by_hour = q("""
        select year(date_key) as y, hour_of_day, avg(price_eur_mwh)
        from marts.fct_power_hourly group by 1, 2 order by 1, 2""")
    mix = q("""
        select strftime(f.date_key, '%Y-%m') as m,
               case when s.fuel_group in ('bioenergy', 'hydro', 'other renewables')
                    then 'bio, hydro, other RE'
                    when s.fuel_group in ('storage', 'other conventional', 'nuclear')
                    then 'other' else s.fuel_group end as grp,
               sum(f.generation_mwh) / 1e6 as twh
        from marts.fct_generation_by_source f
        join marts.dim_energy_source s using (energy_source)
        group by 1, 2 order by 1, 2""")
    latest = q("""
        select date_key, day_name, avg_price_eur_mwh, min_price_eur_mwh, max_price_eur_mwh,
               negative_price_hours, renewable_share * 100
        from reports.rpt_daily_summary order by date_key desc limit 14""")
    con.close()

    charts = {}
    if neg_year:
        charts["neg_year"] = _bar(
            [r[0] for r in neg_year], [r[1] for r in neg_year], "hours with price < 0"
        )
    if by_share:
        charts["share"] = _bar(
            [f"{int(r[0])}-{int(r[0]) + 10}%" for r in by_share],
            [r[1] for r in by_share],
            "avg price, EUR/MWh",
        )
    if by_hour:
        fig, ax = plt.subplots(figsize=(7, 3.4))
        years = sorted({r[0] for r in by_hour})[-4:]
        for i, y in enumerate(years):
            pts = [(r[1], r[2]) for r in by_hour if r[0] == y]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=SERIES[i], lw=2)
            ax.annotate(
                str(y),
                (pts[-1][0], pts[-1][1]),
                xytext=(4, 0),
                textcoords="offset points",
                va="center",
                color=TEXT,
                fontsize=9,
            )
        ax.set_xticks(range(0, 24, 3))
        ax.set_xlabel("hour of day (German time)")
        ax.set_ylabel("avg price, EUR/MWh")
        charts["hour"] = _png(fig)
    if mix:
        months = sorted({r[0] for r in mix})
        groups = ["wind", "solar", "bio, hydro, other RE", "gas", "coal", "other"]
        vals = {g: [0.0] * len(months) for g in groups}
        for m, g, twh in mix:
            vals[g][months.index(m)] = twh or 0.0
        fig, ax = plt.subplots(figsize=(8, 3.6))
        ax.stackplot(
            range(len(months)),
            *[vals[g] for g in groups],
            labels=groups,
            colors=SERIES[: len(groups)],
            edgecolor="white",
            linewidth=1,
        )
        step = max(1, len(months) // 8)
        ax.set_xticks(range(0, len(months), step), months[::step])
        ax.set_ylabel("TWh per month")
        ax.legend(loc="upper left", bbox_to_anchor=(1, 1), frameon=False)
        charts["mix"] = _png(fig)

    def img(key: str, alt: str) -> str:
        if key not in charts:
            return "<p>No data.</p>"
        return f'<img alt="{alt}" src="data:image/png;base64,{charts[key]}">'

    hi_lo_txt = "; ".join(f"{b}: {p:,.1f} EUR/MWh over {n:,} hours" for b, p, n in hi_lo)
    neg_txt = ", ".join(f"{y}: {n:,}" for y, n in neg_year) or "none"
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>German power prices: wind, solar and negative prices</title>
<style>
body {{ font: 15px/1.5 system-ui, sans-serif; color: {TEXT}; max-width: 880px;
       margin: 2rem auto; padding: 0 1rem; }}
h1 {{ font-size: 1.6rem; margin-bottom: .2rem; }} h2 {{ margin-top: 2.2rem; font-size: 1.2rem; }}
.muted {{ color: {TEXT_2}; }} img {{ max-width: 100%; }}
table {{ border-collapse: collapse; font-size: .9rem; width: 100%; }}
th, td {{ border-bottom: 1px solid {GRID}; padding: .3rem .5rem; text-align: right; }}
th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) {{ text-align: left; }}
</style></head><body>
<h1>How much do wind and solar lower German power prices?</h1>
<p class="muted">Day-ahead prices DE-LU, {span[0]} to {span[1]} ({span[2]:,} hours).
Static fallback for the Looker Studio dashboard, built from DuckDB by CI.
Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC.
<a href="../">dbt docs and lineage</a>.</p>

<h2>Key findings</h2>
<ul>
<li>Negative-price hours per year: {neg_txt}.</li>
<li>Average price at high vs low renewable share: {hi_lo_txt or "n/a"}.</li>
</ul>

<h2>Price falls as the renewable share rises</h2>
{img("share", "Average price by renewable share bucket")}
<h2>Negative-price hours per year</h2>
{img("neg_year", "Negative price hours per year")}
<h2>Average price by hour of day: the midday solar dip</h2>
{img("hour", "Average price by hour of day per year")}
<h2>Generation mix by month</h2>
{img("mix", "Monthly generation by fuel group")}
<h2>Negative-price hours per month</h2>
{_table(neg_month[-24:], ["month", "negative hours"])}
<h2>Latest 14 days</h2>
{_table(latest, ["date", "day", "avg EUR/MWh", "min", "max", "neg. hours", "renewable %"])}
<p class="muted">Data: Bundesnetzagentur | SMARD.de (CC BY 4.0); weather: Open-Meteo.com
(CC BY 4.0).</p>
</body></html>
"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return out
