import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

DATA_DIR = Path("data")
OUT_DIR = Path("data_exports")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}


def main():
    orders = pd.read_csv(DATA_DIR / "orders.csv")
    customers = pd.read_csv(DATA_DIR / "customers.csv")
    stores = pd.read_csv(DATA_DIR / "stores.csv")
    riders = pd.read_csv(DATA_DIR / "riders.csv")
    exp = pd.read_csv(DATA_DIR / "experiment_assignment.csv")
    rider_costs = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv")
    with open(DATA_DIR / "cost_sheet.json", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    raw_rows = len(orders)
    utc_rows = int(orders["created_at"].str.endswith("Z").sum())
    orders["city_clean"] = orders["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
    non_canonical_city_rows = int((orders["city"] != orders["city_clean"]).sum())
    dup_order_status = int(orders.duplicated(subset=["order_id", "status"]).sum())
    exact_dups = int(orders.duplicated().sum())

    is_utc = orders["created_at"].str.endswith("Z")
    dt_naive = pd.to_datetime(orders["created_at"].str.replace("Z", "", regex=False), format="mixed")
    orders["created_at_ist"] = dt_naive + pd.to_timedelta(np.where(is_utc, 330, 0), unit="m")

    test_rows = int(orders["is_test"].sum())
    raw_delivered = int((orders["status"] == "DELIVERED").sum())
    raw_refunded = int((orders["status"] == "REFUNDED").sum())
    raw_cancelled = int((orders["status"] == "CANCELLED").sum())

    clean = (
        orders.sort_values(["order_id", "status", "source_system"])
        .drop_duplicates(subset=["order_id", "status"], keep="first")
    )
    clean = clean[~clean["is_test"]].copy()

    delivered = clean[clean["status"] == "DELIVERED"].copy()
    refunds = clean[clean["status"] == "REFUNDED"].copy()

    delivered["hour_ist"] = delivered["created_at_ist"].dt.hour
    delivered["is_night"] = delivered["hour_ist"].between(0, 3)
    delivered["daypart"] = np.where(delivered["is_night"], "Night", "Day")
    delivered["hour_band"] = np.select(
        [delivered["hour_ist"].between(0, 3), delivered["hour_ist"].isin([4, 5, 22, 23])],
        ["00-03 (Night)", "22-05 (Shoulder)"],
        default="06-21 (Day)",
    )
    launch_ts = pd.Timestamp("2026-09-28 00:00:00")
    delivered["since_launch"] = delivered["created_at_ist"] >= launch_ts
    delivered["date_ist"] = delivered["created_at_ist"].dt.date
    delivered["week_num"] = ((delivered["created_at_ist"] - pd.Timestamp("2026-08-03 00:00:00")).dt.days // 7) + 1

    rider_map = dict(zip(rider_costs["hour"], rider_costs["rider_cost_per_order"]))
    delivered["rider_cost"] = delivered["hour_ist"].map(rider_map)
    delivered["packaging_cost"] = cost_sheet["packaging_cost_per_order"]
    delivered["net_revenue"] = (
        cost_sheet["gross_margin_on_goods"] * (delivered["gmv"] - delivered["discount"])
        + delivered["delivery_fee"]
    )
    delivered["var_cost"] = delivered["rider_cost"] + delivered["packaging_cost"]
    delivered["cm_pre_store"] = delivered["net_revenue"] - delivered["var_cost"]
    delivered["on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    refunds["hour_ist"] = refunds["created_at_ist"].dt.hour
    refunds["is_night"] = refunds["hour_ist"].between(0, 3)
    refunds["daypart"] = np.where(refunds["is_night"], "Night", "Day")
    refunds["since_launch"] = refunds["created_at_ist"] >= launch_ts
    refunds["refund_abs_gmv"] = refunds["gmv"].abs()

    delivered_exp = delivered.merge(
        exp[["customer_id", "experiment_group"]], on="customer_id", how="left"
    )
    dash_cols = [
        "order_id", "customer_id", "store_id", "city_clean", "created_at_ist",
        "week_num", "hour_ist", "is_night", "daypart", "hour_band", "since_launch",
        "gmv", "discount", "delivery_fee", "net_revenue", "rider_cost",
        "packaging_cost", "var_cost", "cm_pre_store", "on_time", "experiment_group",
    ]
    delivered_exp[dash_cols].to_parquet(OUT_DIR / "delivered_clean.parquet", index=False)
    refunds[["order_id", "city_clean", "is_night", "daypart", "since_launch", "refund_abs_gmv"]].to_parquet(
        OUT_DIR / "refunds_clean.parquet", index=False
    )

    launch_d = delivered_exp[delivered_exp["since_launch"]].copy()
    launch_r = refunds[refunds["since_launch"]].copy()
    n_nights = int(launch_d["date_ist"].nunique())
    night_stores = stores[stores["night_enabled"]]

    # City-level night CM including all store-nights
    city_rows = []
    for city, grp in launch_d[launch_d["is_night"]].groupby("city_clean"):
        n_st = int((night_stores["city"] == city).sum())
        st_cost = n_st * n_nights * cost_sheet["night_store_cost_per_store_per_night_inr"]
        ref_gmv = float(launch_r[launch_r["city_clean"] == city]["refund_abs_gmv"].sum())
        gmv_sum = float(grp["gmv"].sum())
        cm_total = float(grp["cm_pre_store"].sum()) - st_cost
        city_rows.append({
            "city": city,
            "night_orders": int(len(grp)),
            "gmv": round(gmv_sum, 2),
            "refund_abs_gmv": round(ref_gmv, 2),
            "net_gmv": round(gmv_sum - ref_gmv, 2),
            "night_stores": n_st,
            "store_night_cost": round(st_cost, 2),
            "cm_pre_store_total": round(float(grp["cm_pre_store"].sum()), 2),
            "cm_after_store_total": round(cm_total, 2),
            "cm_after_store_per_order": round(cm_total / len(grp), 2),
        })
    city_df = pd.DataFrame(city_rows).sort_values("cm_after_store_per_order")
    city_df.to_csv(OUT_DIR / "city_night_cm.csv", index=False)

    # Experiment metrics & novelty decay
    night_d = launch_d[launch_d["is_night"]]
    day_d = launch_d[~launch_d["is_night"]]

    exp_night = exp.merge(
        night_d.groupby("customer_id").agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_cm_pre_store=("cm_pre_store", "sum"),
        ),
        on="customer_id", how="left"
    ).fillna({"night_orders": 0, "night_gmv": 0, "night_cm_pre_store": 0})
    exp_night["converted"] = (exp_night["night_orders"] > 0).astype(int)

    exp_day = exp.merge(
        day_d.groupby("customer_id")["order_id"].count().rename("day_orders"),
        on="customer_id", how="left"
    ).fillna({"day_orders": 0})

    def welch_row(df_sub, col, label):
        c = df_sub.loc[df_sub["experiment_group"] == "control", col]
        t = df_sub.loc[df_sub["experiment_group"] == "free_delivery", col]
        diff = float(t.mean() - c.mean())
        se = float(np.sqrt(c.var(ddof=1) / len(c) + t.var(ddof=1) / len(t)))
        _, p = stats.ttest_ind(t, c, equal_var=False)
        return {
            "metric": label,
            "control": round(float(c.mean()), 4),
            "free_delivery": round(float(t.mean()), 4),
            "diff": round(diff, 4),
            "ci_95_low": round(diff - 1.96 * se, 4),
            "ci_95_high": round(diff + 1.96 * se, 4),
            "lift_pct": round(100.0 * diff / float(c.mean()), 2) if c.mean() else 0.0,
            "p_value": float(p),
        }

    exp_table = pd.DataFrame([
        welch_row(exp_night, "converted", "Night Conversion (>=1 order)"),
        welch_row(exp_night, "night_orders", "Night Orders / User"),
        welch_row(exp_night, "night_gmv", "Night GMV / User (INR)"),
        welch_row(exp_night, "night_cm_pre_store", "Night Pre-Store CM / User (INR)"),
        welch_row(exp_day, "day_orders", "Daytime Orders / User (Halo)"),
    ])
    exp_table.to_csv(OUT_DIR / "experiment_readout.csv", index=False)

    users_by_grp = exp.groupby("experiment_group")["customer_id"].nunique()
    wk = night_d.groupby(["week_num", "experiment_group"])["order_id"].count().unstack(fill_value=0)
    wk_df = pd.DataFrame({
        "week_num": wk.index,
        "control_orders": wk["control"].values,
        "free_delivery_orders": wk["free_delivery"].values,
        "control_per_user": wk["control"].values / users_by_grp["control"],
        "free_delivery_per_user": wk["free_delivery"].values / users_by_grp["free_delivery"],
    })
    wk_df["lift_pct"] = 100.0 * (wk_df["free_delivery_per_user"] - wk_df["control_per_user"]) / wk_df["control_per_user"]
    wk_df.to_csv(OUT_DIR / "weekly_experiment.csv", index=False)

    # Bonus: 4-week night demand forecast (Weeks 17-20)
    wk_total = night_d.groupby("week_num")["order_id"].count().sort_index()
    slope, intercept = np.polyfit(wk_total.index.astype(float), wk_total.values.astype(float), 1)
    resid_std = float(np.std(wk_total.values - (slope * wk_total.index.values + intercept), ddof=1))
    forecast_rows = []
    for w in range(17, 21):
        pred = float(slope * w + intercept)
        forecast_rows.append({
            "week_num": w,
            "forecast_orders": round(pred, 0),
            "low_80": round(pred - 1.28 * resid_std, 0),
            "high_80": round(pred + 1.28 * resid_std, 0),
        })
    pd.DataFrame(forecast_rows).to_csv(OUT_DIR / "forecast_17_20.csv", index=False)

    # Data quality audit table
    dq_table = pd.DataFrame([
        {"issue": "Mixed UTC/IST timestamps", "raw_affected": utc_rows, "after_fix": 0, "fix": "Shift legacy_pos (Z) +330m to IST"},
        {"issue": "Duplicate (order_id, status)", "raw_affected": dup_order_status, "after_fix": 0, "fix": "Deduplicate after IST & city normalization"},
        {"issue": "Non-canonical city spellings", "raw_affected": non_canonical_city_rows, "after_fix": 0, "fix": "Map variants to 4 canonical cities"},
        {"issue": "Internal test orders", "raw_affected": test_rows, "after_fix": 0, "fix": "Filter out is_test == True"},
        {"issue": "Refund rows (-R IDs)", "raw_affected": raw_refunded, "after_fix": int(len(refunds)), "fix": "Aggregate by city & daypart, do not count as orders"},
    ])
    dq_table.to_csv(OUT_DIR / "data_quality_audit.csv", index=False)

    store_cost_total = len(night_stores) * n_nights * cost_sheet["night_store_cost_per_store_per_night_inr"]
    night_cm = (night_d["cm_pre_store"].sum() - store_cost_total) / len(night_d)
    day_cm = day_d["cm_pre_store"].mean()
    night_cust = night_d.groupby("customer_id")["order_id"].count()
    repeat_rate = 100.0 * (night_cust >= 2).mean()

    summary = {
        "raw_rows": raw_rows,
        "raw_delivered": raw_delivered,
        "raw_refunded": raw_refunded,
        "raw_cancelled": raw_cancelled,
        "exact_duplicates": exact_dups,
        "clean_delivered_16w": int(len(delivered)),
        "duplicates_removed": dup_order_status,
        "utc_rows": utc_rows,
        "non_canonical_city_rows": non_canonical_city_rows,
        "test_rows_removed": test_rows,
        "launch_orders": int(len(launch_d)),
        "launch_nights": n_nights,
        "night_store_cost_total": round(float(store_cost_total), 2),
        "night_share_pct": round(100.0 * len(night_d) / len(launch_d), 2),
        "night_aov": round(float(night_d["gmv"].mean()), 2),
        "day_aov": round(float(day_d["gmv"].mean()), 2),
        "night_ontime_pct": round(100.0 * float(night_d["on_time"].mean()), 2),
        "day_ontime_pct": round(100.0 * float(day_d["on_time"].mean()), 2),
        "night_cm_per_order": round(float(night_cm), 2),
        "day_cm_per_order": round(float(day_cm), 2),
        "night_repeat_rate_pct": round(float(repeat_rate), 2),
        "night_refund_rate_pct": round(100.0 * float(launch_r[launch_r["is_night"]]["refund_abs_gmv"].sum() / night_d["gmv"].sum()), 2),
        "day_refund_rate_pct": round(100.0 * float(launch_r[~launch_r["is_night"]]["refund_abs_gmv"].sum() / day_d["gmv"].sum()), 2),
        "exp_control_per_user": float(exp_table.loc[exp_table["metric"] == "Night Orders / User", "control"].iloc[0]),
        "exp_free_deliv_per_user": float(exp_table.loc[exp_table["metric"] == "Night Orders / User", "free_delivery"].iloc[0]),
        "exp_lift_pct": float(exp_table.loc[exp_table["metric"] == "Night Orders / User", "lift_pct"].iloc[0]),
        "exp_p_value": float(exp_table.loc[exp_table["metric"] == "Night Orders / User", "p_value"].iloc[0]),
        "customers_total": int(len(customers)),
        "riders_total": int(len(riders)),
    }
    (OUT_DIR / "summary_kpis.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()