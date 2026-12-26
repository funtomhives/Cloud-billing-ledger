# Cloud Billing Ledger (FOCUS 1.0 FinOps Pipeline)

An end-to-end FinOps pipeline and SQL analytics project built around the **FOCUS 1.0** cloud billing standard. It normalizes raw billing exports, quarantines malformed records, loads idempotent facts into MySQL, and generates line and scatter visuals for cost and variance analysis.

## Architecture

1. **Transform (`src/transform.py`)**: Maps FOCUS column aliases, normalizes text, numeric, and UTC timestamp fields, quarantines invalid rows with reasons, and generates a deterministic SHA-256 `event_key`.
2. **Load (`src/load_mysql.py`)**: Records pipeline runs in `etl_runs`, upserts `dim_services` and `dim_regions`, and batch-loads `fact_usage_events` using `ON DUPLICATE KEY UPDATE` with transaction rollback on failure.
3. **SQL Analytics (`sql/01_schema.sql`, `sql/02_analytics.sql`)**: Covers Pareto spend ranking (`DENSE_RANK` and cumulative share), billed-vs.-effective variance, daily burn deltas, regional noise, and run reconciliation.
4. **Visualize (`src/visualize.py`)**: Reads aggregated MySQL outputs and writes charts into `assets/`.

## Visuals

![Daily Effective Spend](assets/daily_spend.png)
![Cumulative Effective Spend](assets/cumulative_spend.png)
![Service Billed vs. Effective Cost](assets/billed_vs_effective.png)

## Key Findings

- **Sample load:** 990 rows loaded cleanly (`0` quarantined on the verified run).
- **Idempotency:** Re-running `python -m src.load_mysql` keeps `fact_usage_events` deduplicated while recording a new `success` entry in `etl_runs`.
- **Spend & variance:** Replace this line with your top service/provider and biggest billed-vs.-effective gap from `sql/02_analytics.sql`.

## Data Caveats

- Built and verified on a sample FOCUS 1.0 slice; check raw column aliases and currency/fallback assumptions before running on production exports.
- Local `.env` credentials and virtual environments are excluded from Git.

## How to Run

1. Create and activate a virtual environment, then install dependencies:
   ```bash
   pip install pandas matplotlib mysql-connector-python python-dotenv