from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import uuid
from dotenv import load_dotenv
import mysql.connector
import pandas as pd

from src.transform import find_raw_file, transform_focus_file

BATCH_SIZE = 1000


def get_connection():
    load_dotenv()
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DATABASE", "cloud_billing_ledger"),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
    )


def upsert_dimensions(cursor, df: pd.DataFrame) -> tuple[dict[tuple[str, str], int], dict[str, int]]:
    services = (
        df[["provider_name", "service_name", "service_category"]]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    )
    service_rows = list(services)
    if service_rows:
        cursor.executemany(
            """
            INSERT INTO dim_services (provider_name, service_name, service_category)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE service_category = VALUES(service_category)
            """,
            service_rows,
        )

    regions = (
        df[["region_code", "provider_name"]]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    )
    region_rows = list(regions)
    if region_rows:
        cursor.executemany(
            """
            INSERT INTO dim_regions (region_code, cloud_provider)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE cloud_provider = VALUES(cloud_provider)
            """,
            region_rows,
        )

    cursor.execute("SELECT service_id, provider_name, service_name FROM dim_services")
    service_map = {(prov, svc): sid for sid, prov, svc in cursor.fetchall()}

    cursor.execute("SELECT region_id, region_code FROM dim_regions")
    region_map = {code: rid for rid, code in cursor.fetchall()}

    return service_map, region_map


def run_pipeline(raw_path: Path | None = None) -> None:
    run_id = f"run_{uuid.uuid4().hex[:10]}"
    started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    source_file = str(raw_path or find_raw_file())

    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO etl_runs (run_id, source_file, started_at, status)
            VALUES (%s, %s, %s, 'running')
            """,
            (run_id, source_file, started_at),
        )
        conn.commit()

        clean_path, _, stats = transform_focus_file(run_id=run_id, raw_path=Path(source_file))
        df = pd.read_csv(clean_path)

        service_map, region_map = upsert_dimensions(cursor, df)

        fact_rows = []
        for row in df.itertuples(index=False):
            sid = service_map[(row.provider_name, row.service_name)]
            rid = region_map[row.region_code]
            fact_rows.append((
                row.event_key,
                run_id,
                sid,
                rid,
                row.charge_period_start,
                row.charge_category,
                row.billing_currency,
                float(row.consumed_quantity),
                float(row.billed_cost),
                float(row.effective_cost),
            ))

        insert_sql = """
            INSERT INTO fact_usage_events (
                event_key, run_id, service_id, region_id,
                charge_period_start, charge_category, billing_currency,
                consumed_quantity, billed_cost, effective_cost
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                run_id = VALUES(run_id),
                consumed_quantity = VALUES(consumed_quantity),
                billed_cost = VALUES(billed_cost),
                effective_cost = VALUES(effective_cost)
        """

        for i in range(0, len(fact_rows), BATCH_SIZE):
            cursor.executemany(insert_sql, fact_rows[i:i + BATCH_SIZE])

        finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        cursor.execute(
            """
            UPDATE etl_runs
            SET finished_at = %s,
                rows_read = %s,
                rows_loaded = %s,
                rows_quarantined = %s,
                status = 'success'
            WHERE run_id = %s
            """,
            (finished_at, stats["rows_read"], len(fact_rows), stats["rows_quarantined"], run_id),
        )
        conn.commit()
        print(f"Loaded {len(fact_rows)} rows for {run_id} (quarantined: {stats['rows_quarantined']})")

    except Exception:
        conn.rollback()
        finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        cursor.execute(
            """
            UPDATE etl_runs
            SET finished_at = %s, status = 'failed'
            WHERE run_id = %s
            """,
            (finished_at, run_id),
        )
        conn.commit()
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_pipeline()