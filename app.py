import json
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl — Unit Economics & Experiment Dashboard")
st.caption("India AI Open Round 2 · Midnight-to-4 AM IST delivery evaluation (Weeks 1–16, launch 28 Sep 2026)")

EXPORT_DIR = Path("data_exports")
required = [
    "summary_kpis.json",
    "delivered_clean.parquet",
    "refunds_clean.parquet",
    "city_night_cm.csv",
    "experiment_readout.csv",
    "weekly_experiment.csv",
    "forecast_17_20.csv",
    "data_quality_audit.csv",
]
if not all((EXPORT_DIR / f).exists() for f in required):
    st.error("Run `python scripts/run_analysis.py` first to generate all `data_exports/` files.")
    st.stop()


@st.cache_data
def load_bundle():
    kpis = json.loads((EXPORT_DIR / "summary_kpis.json").read_text(encoding="utf-8"))
    df = pd.read_parquet(EXPORT_DIR / "delivered_clean.parquet")
    df["created_at_ist"] = pd.to_datetime(df["created_at_ist"])
    refunds = pd.read_parquet(EXPORT_DIR / "refunds_clean.parquet")
    city_cm = pd.read_csv(EXPORT_DIR / "city_night_cm.csv")
    exp_tbl = pd.read_csv(EXPORT_DIR / "experiment_readout.csv")
    wk_exp = pd.read_csv(EXPORT_DIR / "weekly_experiment.csv")
    forecast = pd.read_csv(EXPORT_DIR / "forecast_17_20.csv")
    dq_tbl = pd.read_csv(EXPORT_DIR / "data_quality_audit.csv")
    return kpis, df, refunds, city_cm, exp_tbl, wk_exp, forecast, dq_tbl


kpis, df, refunds, city_cm, exp_tbl, wk_exp, forecast, dq_tbl = load_bundle()

# Sidebar filters (safe defaults)
all_cities = sorted(df["city_clean"].dropna().unique())
all_bands = ["00-03 (Night)", "22-05 (Shoulder)", "06-21 (Day)"]
min_wk, max_wk = int(df["week_num"].min()), int(df["week_num"].max())
all_groups = ["All"] + sorted(df["experiment_group"].dropna().unique())

cities = st.sidebar.multiselect("City", all_cities, default=all_cities)
bands = st.sidebar.multiselect("Hour Band", all_bands, default=all_bands)
weeks = st.sidebar.slider("Week Range", min_wk, max_wk, (min_wk, max_wk))
exp_group = st.sidebar.selectbox("Experiment Group", all_groups)

f = df[
    df["city_clean"].isin(cities)
    & df["hour_band"].isin(bands)
    & df["week_num"].between(weeks[0], weeks[1])
]
if exp_group != "All":
    f = f[f["experiment_group"] == exp_group]

# Top KPI strip
c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Clean Delivered (16w)", f"{kpis['clean_delivered_16w']:,}")
c2.metric("Night Share (Launch)", f"{kpis['night_share_pct']}%")
c3.metric("Night CM / Order", f"₹{kpis['night_cm_per_order']}")
c4.metric("Day CM / Order", f"₹{kpis['day_cm_per_order']}")
c5.metric("Night Repeat Rate", f"{kpis['night_repeat_rate_pct']}%")
c6.metric("Free-Deliv Lift", f"+{kpis['exp_lift_pct']}%")

# Filtered overview
st.subheader("Filtered Overview")
if len(f) == 0:
    st.warning("No rows match the current filter selection.")
else:
    f_repeat = f[f["daypart"] == "Night"].groupby("customer_id")["order_id"].count()
    rep_pct = f"{(f_repeat >= 2).mean() * 100:.2f}%" if len(f_repeat) else "N/A"
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("Orders", f"{len(f):,}")
    m2.metric("GMV", f"₹{f['gmv'].sum():,.0f}")
    m3.metric("AOV", f"₹{f['gmv'].mean():,.2f}")
    m4.metric("Pre-Store CM / Order", f"₹{f['cm_pre_store'].mean():,.2f}")
    m5.metric("On-Time %", f"{f['on_time'].mean() * 100:.2f}%")
    m6.metric("Night Repeat %", rep_pct)

tabs = st.tabs([
    "M3: 12 Questions",
    "M1: Data Quality",
    "M2: Unit Economics",
    "M4: Experiment",
    "M5: Store Drill-Down",
    "M6–M7: Memo & AI",
    "Bonus: Forecast & Ask",
])

with tabs[0]:
    launch_d = df[df["since_launch"]]
    launch_r = refunds[refunds["since_launch"]]
    net_city = (
        launch_d.groupby("city_clean")["gmv"].sum()
        - launch_r.groupby("city_clean")["refund_abs_gmv"].sum()
    ).sort_values(ascending=False)
    most_neg = city_cm.iloc[0]

    q_rows = [
        ("Q1", "Delivered orders (16w)", f"{kpis['clean_delivered_16w']:,}", "SELECT COUNT(*) FROM clean_delivered_16w;"),
        ("Q2", "Net GMV by city (ranked)", " | ".join([f"{i+1}. {c}: ₹{v:,.0f}" for i, (c, v) in enumerate(net_city.items())]), "SELECT city, gmv - refund_abs_gmv FROM launch GROUP BY 1 ORDER BY 2 DESC;"),
        ("Q3", "Night order share (%)", f"{kpis['night_share_pct']}%", "SELECT 100.0*AVG(is_night) FROM launch_delivered;"),
        ("Q4", "AOV night / day", f"₹{kpis['night_aov']} / ₹{kpis['day_aov']}", "SELECT daypart, AVG(gmv) FROM launch_delivered GROUP BY 1;"),
        ("Q5", "On-time % night / day", f"{kpis['night_ontime_pct']}% / {kpis['day_ontime_pct']}%", "SELECT daypart, 100.0*AVG(on_time) FROM launch_delivered GROUP BY 1;"),
        ("Q6", "CM/order night / day", f"₹{kpis['night_cm_per_order']} / ₹{kpis['day_cm_per_order']}", "SELECT (SUM(net_rev)-SUM(var_cost)-store_cost)/COUNT(*) FROM launch_night;"),
        ("Q7", "Most negative night CM city", f"{most_neg['city']} (₹{most_neg['cm_after_store_per_order']:.2f})", "SELECT city FROM city_night_cm ORDER BY cm_after_store_per_order ASC LIMIT 1;"),
        ("Q8", "Night repeat rate (>=2)", f"{kpis['night_repeat_rate_pct']}%", "SELECT 100.0*AVG(cnt>=2) FROM night_customer_counts;"),
        ("Q9", "Refund rate night / day", f"{kpis['night_refund_rate_pct']}% / {kpis['day_refund_rate_pct']}%", "SELECT daypart, 100.0*SUM(refund_abs_gmv)/SUM(gmv) FROM launch GROUP BY 1;"),
        ("Q10", "Duplicate rows removed", f"{kpis['duplicates_removed']:,}", "SELECT COUNT(*)-COUNT(DISTINCT (order_id,status)) FROM orders;"),
        ("Q11", "Raw UTC rows", f"{kpis['utc_rows']:,}", "SELECT COUNT(*) FROM orders WHERE RIGHT(created_at,1)='Z';"),
        ("Q12", "Exp orders/user & lift", f"Ctrl {kpis['exp_control_per_user']} vs Trt {kpis['exp_free_deliv_per_user']} (+{kpis['exp_lift_pct']}%)", "LEFT JOIN experiment_assignment ... GROUP BY experiment_group;"),
    ]
    st.dataframe(pd.DataFrame(q_rows, columns=["#", "Question", "Answer", "SQL Query"]), use_container_width=True, hide_index=True)

with tabs[1]:
    st.markdown("**Data Quality Audit (Before vs. After Cleaning)**")
    st.dataframe(dq_tbl, use_container_width=True, hide_index=True)
    st.caption(f"Raw rows: {kpis['raw_rows']:,} | Exact duplicates: {kpis['exact_duplicates']:,} | Test rows dropped: {kpis['test_rows_removed']:,}")

with tabs[2]:
    st.markdown("**Hour-Band Margin Build-Up (Since Launch)**")
    hb = df[df["since_launch"]].groupby("hour_band").agg(
        orders=("order_id", "count"),
        aov=("gmv", "mean"),
        discount=("discount", "mean"),
        delivery_fee=("delivery_fee", "mean"),
        net_rev=("net_revenue", "mean"),
        rider_cost=("rider_cost", "mean"),
        packaging_cost=("packaging_cost", "mean"),
        cm_pre_store=("cm_pre_store", "mean"),
    ).round(2)
    st.dataframe(hb, use_container_width=True)
    st.markdown(f"**Night City Contribution Margin (incl. ₹{kpis['night_store_cost_total']:,.0f} fixed store-night cost across {kpis['launch_nights']} nights)**")
    st.dataframe(city_cm, use_container_width=True, hide_index=True)
    st.bar_chart(city_cm.set_index("city")["cm_after_store_per_order"])

with tabs[3]:
    st.markdown("**Experiment Readout (Welch t-test, 95% CI)**")
    st.dataframe(exp_tbl, use_container_width=True, hide_index=True)
    st.markdown("**Weekly Novelty Decay (Night Orders per Assigned User, Weeks 9–16)**")
    st.line_chart(wk_exp.set_index("week_num")[["control_per_user", "free_delivery_per_user"]])
    st.dataframe(wk_exp.round(4), use_container_width=True, hide_index=True)

with tabs[4]:
    if len(f):
        store_tbl = f.groupby(["city_clean", "store_id"]).agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            on_time_pct=("on_time", lambda s: round(100 * s.mean(), 2)),
            cm_pre_store_per_order=("cm_pre_store", "mean"),
        ).reset_index().sort_values("orders", ascending=False)
        st.dataframe(store_tbl.round(2), use_container_width=True, hide_index=True)

with tabs[5]:
    memo_path = Path("reports/CFO_MEMO.md")
    if memo_path.exists():
        st.markdown(memo_path.read_text(encoding="utf-8"))
    st.divider()
    st.markdown("### AI Judgment (M7)")
    st.markdown(
        "- **Where AI helped:** Profiling 340k rows, SQL/Python cleaning scaffolding, and novelty-decay analysis.\n"
        "- **How verified:** Reconciled raw vs. deduplicated counts, UTC `+330m` shifts, and Welch CIs.\n"
        "- **Where AI was wrong:** Initial `order_id` join missed `-R` refund IDs, zeroing refunds until aggregated by city and daypart."
    )

with tabs[6]:
    st.markdown("**Bonus 1: 4-Week Night Demand Forecast (Weeks 17–20)**")
    st.dataframe(forecast, use_container_width=True, hide_index=True)
    st.line_chart(forecast.set_index("week_num")[["low_80", "forecast_orders", "high_80"]])
    st.divider()
    st.markdown("**Bonus 2: Ask the Data**")
    q = st.text_input("Ask a question (e.g., margin, experiment, refunds, forecast, city)")
    if q:
        ql = q.lower()
        if "margin" in ql or "cm" in ql:
            st.write(f"Night CM/order is **₹{kpis['night_cm_per_order']}** vs Day **₹{kpis['day_cm_per_order']}**. Most negative: **{city_cm.iloc[0]['city']}**.")
        elif "exp" in ql or "lift" in ql or "free" in ql:
            st.write(f"Free delivery lift is **+{kpis['exp_lift_pct']}%** overall, decaying to **{wk_exp.iloc[-1]['lift_pct']:.2f}%** in Week 16.")
        elif "refund" in ql:
            st.write(f"Refund rate is **{kpis['night_refund_rate_pct']}%** at night vs **{kpis['day_refund_rate_pct']}%** by day.")
        elif "forecast" in ql or "week 17" in ql:
            st.write(f"Week 17 forecast: **{forecast.iloc[0]['forecast_orders']:.0f}** night orders (80% band: {forecast.iloc[0]['low_80']:.0f}–{forecast.iloc[0]['high_80']:.0f}).")
        else:
            st.write(f"Clean delivered orders: **{kpis['clean_delivered_16w']:,}**; night share since launch: **{kpis['night_share_pct']}%**.")