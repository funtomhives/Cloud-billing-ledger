from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
import matplotlib.pyplot as plt
import mysql.connector
import pandas as pd


DAILY_QUERY = """
SELECT
    DATE(charge_period_start) AS usage_date,
    SUM(effective_cost) AS daily_effective_cost
FROM fact_usage_events
GROUP BY DATE(charge_period_start)
ORDER BY usage_date;
"""

VARIANCE_QUERY = """
SELECT
    s.service_name,
    SUM(f.billed_cost) AS total_billed,
    SUM(f.effective_cost) AS total_effective
FROM fact_usage_events f
JOIN dim_services s ON f.service_id = s.service_id
GROUP BY s.service_id, s.service_name;
"""


def get_connection():
    load_dotenv()
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DATABASE", "cloud_billing_ledger"),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
    )


def fetch_df(conn, query: str) -> pd.DataFrame:
    cursor = conn.cursor()
    try:
        cursor.execute(query)
        rows = cursor.fetchall()
        cols = [desc[0] for desc in cursor.description]
        return pd.DataFrame(rows, columns=cols)
    finally:
        cursor.close()


def plot_daily_spend(df: pd.DataFrame, out_dir: Path) -> None:
    if df.empty:
        return
    df = df.copy()
    df["usage_date"] = pd.to_datetime(df["usage_date"])
    df["daily_effective_cost"] = pd.to_numeric(df["daily_effective_cost"], errors="coerce")

    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(df["usage_date"], df["daily_effective_cost"], marker="o", linewidth=2)
    ax.set_title("Daily Effective Cloud Spend (FOCUS 1.0)")
    ax.set_xlabel("Usage Date")
    ax.set_ylabel("Effective Cost")
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(out_dir / "daily_spend.png", dpi=150)
    plt.close(fig)


def plot_cumulative_spend(df: pd.DataFrame, out_dir: Path) -> None:
    if df.empty:
        return
    df = df.copy()
    df["usage_date"] = pd.to_datetime(df["usage_date"])
    df["daily_effective_cost"] = pd.to_numeric(df["daily_effective_cost"], errors="coerce").fillna(0.0)
    df["cumulative_cost"] = df["daily_effective_cost"].cumsum()

    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(df["usage_date"], df["cumulative_cost"], linewidth=2.2)
    ax.fill_between(df["usage_date"], df["cumulative_cost"], alpha=0.15)
    ax.set_title("Cumulative Effective Spend Trajectory")
    ax.set_xlabel("Usage Date")
    ax.set_ylabel("Cumulative Effective Cost")
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(out_dir / "cumulative_spend.png", dpi=150)
    plt.close(fig)


def plot_billed_vs_effective(df: pd.DataFrame, out_dir: Path) -> None:
    if df.empty:
        return
    df = df.copy()
    df["total_billed"] = pd.to_numeric(df["total_billed"], errors="coerce").fillna(0.0)
    df["total_effective"] = pd.to_numeric(df["total_effective"], errors="coerce").fillna(0.0)

    fig, ax = plt.subplots(figsize=(7.5, 6))
    ax.scatter(df["total_billed"], df["total_effective"], alpha=0.85, s=65)

    max_val = max(df["total_billed"].max(), df["total_effective"].max(), 1.0)
    ax.plot([0, max_val], [0, max_val], linestyle="--", linewidth=1.2, label="Parity (Billed = Effective)")

    ax.set_title("Service Billed vs. Effective Cost")
    ax.set_xlabel("Total Billed Cost")
    ax.set_ylabel("Total Effective Cost")
    ax.legend()
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(out_dir / "billed_vs_effective.png", dpi=150)
    plt.close(fig)


def main() -> None:
    out_dir = Path("assets")
    out_dir.mkdir(parents=True, exist_ok=True)

    conn = get_connection()
    try:
        daily_df = fetch_df(conn, DAILY_QUERY)
        variance_df = fetch_df(conn, VARIANCE_QUERY)
    finally:
        conn.close()

    plot_daily_spend(daily_df, out_dir)
    plot_cumulative_spend(daily_df, out_dir)
    plot_billed_vs_effective(variance_df, out_dir)
    print("Saved charts -> assets/daily_spend.png, cumulative_spend.png, billed_vs_effective.png")


if __name__ == "__main__":
    main()