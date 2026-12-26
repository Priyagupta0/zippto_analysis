# Zippto Night Owl — Midnight Delivery Economics & Experiment Analysis

End-to-end analytics submission for India AI Open — Round 2 (Data Analyst, Build) evaluating whether Zippto's midnight-to-4 AM IST delivery window (`00:00–04:00 IST`) builds durable customer habits or erodes contribution margin, and whether waiving delivery fees for a randomized half of users generates sustainable lift.

---

## Submission Links

| Deliverable | Link | Status |
| :--- | :--- | :--- |
| **GitHub Repository** | [https://github.com/Priyagupta0/zippto_analysis](https://github.com/Priyagupta0/zippto_analysis) | Public |
| **Live Streamlit Dashboard** | [https://zipptoanalysis-lwmhyarupurkjj76khmuzp.streamlit.app/](https://zipptoanalysis-lwmhyarupurkjj76khmuzp.streamlit.app/) | Live Link |
| **Executive Report & CFO Memo (PDF)** | [https://drive.google.com/file/d/1LRJ_HIlqSz9BZ4Dc083v26JsIyUNLGGQ/view?usp=drive_link](https://drive.google.com/file/d/1LRJ_HIlqSz9BZ4Dc083v26JsIyUNLGGQ/view?usp=drive_link) | PDF Drive Link |

---

## Executive Summary

* **Unit economics:** Post-launch night orders (`28 Sep – 22 Nov 2026`, 56 nights, 29,343 delivered orders) return **-₹21.52** contribution margin per order after ₹20,60,800 in fixed night-store overhead (16 night-enabled stores × 56 nights × ₹2,300), versus **+₹97.17** per daytime order.
* **City concentration:** Losses are heaviest in **Hyderabad (-₹52.14/order)** and **Gurugram (-₹50.65/order)**, ahead of **Mumbai (-₹9.41/order)** and **Bengaluru (-₹1.77/order)**.
* **Experiment novelty decay:** The `free_delivery` arm lifts night orders per assigned user by **+14.85%** overall (0.7467 vs. 0.6501, $p = 1.66 \times 10^{-10}$), but weekly lift decays from **+36.57%** (Week 9) to **-0.03%** (Week 16), with no statistically significant first-time conversion lift or daytime halo effect.
* **Data reconciliation:** Cleaned **340,249** raw rows down to **316,981** delivered orders across 16 weeks after shifting **102,224** UTC `legacy_pos` rows (`+330m` to IST), deduplicating **3,702** `(order_id, status)` rows, normalizing **102,359** city-spelling variants, dropping **917** test rows, and isolating `-R` refund rows by city and daypart.

---

## Repository Structure

```text
zippto_analysis/
├── README.md                                # Project overview, links, methodology & architecture
├── app.py                                   # Interactive Streamlit dashboard (M1–M7 + Bonus)
├── requirements.txt                         # Python dependencies for local & Streamlit Cloud runs
├── sql/
│   └── analysis.sql                         # SQL cleaning logic & Q1–Q12 query definitions
├── scripts/
│   └── run_analysis.py                      # ETL, Welch t-tests, novelty series, forecast & exports
├── reports/
│   ├── CFO_MEMO.md                          # Concise 1-page CFO decision memo
│   └── zippto_night_owl_report.pdf          # Full executive report, CFO memo & Q1–Q12 appendix
└── data_exports/
    ├── summary_kpis.json                    # Reconciled headline metrics
    ├── city_night_cm.csv                    # City-level night GMV, refunds & CM/order
    ├── data_quality_audit.csv               # Before/after cleaning audit table
    ├── experiment_readout.csv               # Welch t-tests, 95% CIs & p-values
    ├── weekly_experiment.csv                # Week 9–16 orders/user & lift series
    ├── forecast_17_20.csv                   # Weeks 17–20 demand forecast (80% interval)
    ├── delivered_clean.parquet                # Cleaned delivered orders dataset
    └── refunds_clean.parquet                # Reconciled refund rows (-R IDs)
```
---

## Data Quality Audit (M1)

| Issue | Raw Affected | After Fix | Root Cause & Resolution |
| --- | --- | --- | --- |
| **Mixed UTC / IST timestamps** | 102,224 (`legacy_pos`) | 0 unshifted | Shifted `Z`-suffixed timestamps `+330 minutes` to IST prior to daypart and launch filtering |
| **Duplicate `(order_id, status)`** | 3,702 | 0 | Deduplicated cross-system and exact duplicates after timestamp and city normalization |
| **Non-canonical city strings** | 102,359 | 0 | Mapped aliases and casing (`BLR`, `Bombay`, `Gurgaon`, `Hyd`, etc.) to 4 canonical cities |
| **Internal test orders** | 917 | 0 | Excluded rows where `is_test = TRUE` |
| **Refund IDs (`-R` suffix)** | 10,128 raw | 10,005 clean | Aggregated by city and daypart for Net GMV and refund rate; excluded from order counts |

---

## Unit Economics Build-Up (M2)

| Hour Band | Delivered Orders | AOV (GMV) | Net Revenue / Order | Rider Cost | Packaging | Pre-Store CM / Order | Fixed Store-Night Cost / Order | Net CM / Order |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **00:00–03:59 (Night)** | 29,343 | ₹475.08 | ₹113.71 | ₹58.00 | ₹7.00 | +₹48.71 | -₹70.23 | **-₹21.52** |
| **22:00–23:59 & 04:00–05:59 (Shoulder)** | 14,656 | ₹575.48 | ₹139.02 | ₹42.00 | ₹7.00 | +₹90.02 | ₹0.00 | **+₹90.02** |
| **06:00–21:59 (Day Core)** | 129,727 | ₹575.28 | ₹138.98 | ₹34.00 | ₹7.00 | +₹97.98 | ₹0.00 | **+₹97.98** |

---

## All 12 Business Questions & SQL Queries (M3)

| # | Question | Answer | SQL Query (`sql/analysis.sql`) |
| --- | --- | --- | --- |
| **Q1** | Delivered orders after cleaning (16w) | **316,981** | `SELECT COUNT(*) FROM clean_orders WHERE status = 'DELIVERED';` |
| **Q2** | Net GMV by city since launch (ranked) | **1. Bengaluru:** ₹3,21,19,888.75<br>

<br>**2. Mumbai:** ₹2,91,61,024.59<br>

<br>**3. Gurugram:** ₹1,70,13,914.02<br>

<br>**4. Hyderabad:** ₹1,68,12,980.89 | `SELECT city_clean, SUM(deliv_gmv) - SUM(refund_abs_gmv) AS net_gmv FROM launch_city_summary GROUP BY 1 ORDER BY 2 DESC;` |
| **Q3** | Night order share since launch (%) | **16.89%** (29,343 / 173,726) | `SELECT ROUND(100.0 * AVG(CASE WHEN hour_ist BETWEEN 0 AND 3 THEN 1.0 ELSE 0.0 END), 2) FROM launch_delivered;` |
| **Q4** | AOV (Night / Day) since launch | **₹475.08 / ₹575.30** | `SELECT daypart, ROUND(AVG(gmv), 2) FROM launch_delivered GROUP BY 1;` |
| **Q5** | On-time % (Night / Day) since launch | **80.31% / 66.58%** | `SELECT daypart, ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) FROM launch_delivered GROUP BY 1;` |
| **Q6** | CM / order (Night / Day) | **-₹21.52 / +₹97.17** | `SELECT daypart, ROUND((SUM(0.22*(gmv-discount)+delivery_fee) - SUM(rider_cost+7) - CASE WHEN daypart='Night' THEN 16*56*2300 ELSE 0 END)/COUNT(*), 2) FROM launch_delivered GROUP BY 1;` |
| **Q7** | Most negative night CM city | **Hyderabad** (-₹52.14) | `SELECT city_clean, ROUND((SUM(cm_pre_store) - 4*56*2300)/COUNT(*), 2) AS night_cm FROM launch_night GROUP BY 1 ORDER BY 2 ASC LIMIT 1;` |
| **Q8** | Night repeat rate (≥2 orders) | **85.72%** (7,687 / 8,968) | `SELECT ROUND(100.0 * AVG(CASE WHEN cnt >= 2 THEN 1.0 ELSE 0.0 END), 2) FROM (SELECT customer_id, COUNT(*) cnt FROM launch_night GROUP BY 1);` |
| **Q9** | Refund rate (Night / Day) | **3.71% / 1.66%** | `SELECT daypart, ROUND(100.0 * SUM(refund_abs_gmv) / SUM(gmv), 2) FROM launch_daypart_summary GROUP BY 1;` |
| **Q10** | Duplicate order rows removed | **3,702** | `SELECT COUNT(*) - COUNT(DISTINCT (order_id, status)) FROM orders;` |
| **Q11** | Raw UTC rows | **102,224** | `SELECT COUNT(*) FROM orders WHERE RIGHT(created_at, 1) = 'Z';` |
| **Q12** | Experiment lift (orders/user) | **+14.85%** (0.7467 vs. 0.6501, $p = 1.66 \times 10^{-10}$) | `SELECT e.experiment_group, ROUND(AVG(COALESCE(n.cnt, 0)), 4) FROM experiment_assignment e LEFT JOIN user_night_orders n USING (customer_id) GROUP BY 1;` |

---

## Experiment & Forecasting (M4 + Bonus)

* **Randomisation balance:** ~50/50 split across `control` (20,902 users) and `free_delivery` (21,098 users) across all four cities.
* **Treatment effects (Welch t-test, 95% CI):**
* **Night Conversion ($\ge 1$ order):** 21.53% vs. 21.18% (+0.35 pp, 95% CI `[-0.43 pp, +1.14 pp]`, $p = 0.377$ — not significant).
* **Night Orders / User:** 0.7467 vs. 0.6501 (+0.0966, 95% CI `[+0.0670, +0.1262]`, **+14.85%**, $p = 1.66 \times 10^{-10}$).
* **Night Pre-Store CM / User:** ₹27.82 vs. ₹40.30 (-₹12.48, 95% CI `[-₹14.16, -₹10.80]`, **-30.96%**, $p = 5.50 \times 10^{-48}$).
* **Daytime Orders / User (Halo Check):** 3.4539 vs. 3.4213 (+0.95%, $p = 0.275$ — no significant spillover).


* **4-week night demand forecast (Weeks 17–20):** Exported to `data_exports/forecast_17_20.csv` (Week 17: 3,436 | Week 18: 3,384 | Week 19: 3,332 | Week 20: 3,281 orders with 80% uncertainty bounds).

---

## Executive CFO Memo Summary (M6)

* **Decision:** End blanket free night delivery; consolidate or pause night operations in **Hyderabad** and **Gurugram**; pilot a **₹600 Minimum Order Value (MOV)** fee waiver in **Bengaluru** and **Mumbai**.
* **Risks & mitigations:** Watch for shoulder-hour (`22:00–23:59 IST`) rider congestion as fee-sensitive demand shifts earlier, and audit high-refund SKUs to bring night refunds closer to the 1.66% daytime baseline.

---

## AI Judgment & Verification (M7)

* **Where AI helped:** Accelerated schema profiling across 340,249 rows, drafted SQL/Python cleaning and Welch CI scaffolding, and structured the Streamlit dashboard tabs.
* **How it was verified:** Reconciled every intermediate count against independent queries and verified UTC-to-IST shifts against overlapping `app` and `legacy_pos` records.
* **Where AI was wrong:** Initial `order_id` joins missed `-R` refund suffixes (`O0000008-R`), returning zero refunds until aggregated by city and daypart.

---


```
