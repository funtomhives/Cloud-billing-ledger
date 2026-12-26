from __future__ import annotations

import glob
import hashlib
import os
from pathlib import Path
import pandas as pd

COLUMN_ALIASES: dict[str, list[str]] = {
    "provider_name": ["ProviderName", "provider_name", "ServiceProviderName", "HostProviderName"],
    "service_name": ["ServiceName", "service_name", "ConsumedService"],
    "service_category": ["ServiceCategory", "service_category", "MeterCategory"],
    "region_code": ["RegionName", "region_name", "RegionId", "ResourceLocation"],
    "charge_period_start": ["ChargePeriodStart", "charge_period_start", "BillingPeriodStart", "Date"],
    "charge_category": ["ChargeCategory", "charge_category"],
    "billing_currency": ["BillingCurrency", "billing_currency", "Currency"],
    "consumed_quantity": ["ConsumedQuantity", "consumed_quantity", "PricingQuantity"],
    "billed_cost": ["BilledCost", "billed_cost", "CostInBillingCurrency"],
    "effective_cost": ["EffectiveCost", "effective_cost", "BilledCost", "billed_cost"],
}
# mapping of normalized column names to possible variations in the raw data

def find_raw_file(raw_dir: Path = Path("data/raw")) -> Path:
    matches = sorted(
        p for p in glob.glob(str(raw_dir / "*"))
        if p.lower().endswith((".csv", ".csv.gz")) and not os.path.basename(p).startswith(".")
    )
    if not matches:
        raise FileNotFoundError(f"No .csv or .csv.gz file found in {raw_dir}")
    return Path(matches[0])
# finds the first CSV or CSV.GZ file in the specified directory, ignoring hidden files

def _pick_column(df: pd.DataFrame, candidates: list[str]) -> pd.Series | None:
    lower_map = {col.lower(): col for col in df.columns}
    for cand in candidates:
        if cand in df.columns:
            return df[cand]
        if cand.lower() in lower_map:
            return df[lower_map[cand.lower()]]
    return None
# picks the first matching column from the DataFrame based on a list of candidate names, case-insensitive so it goes from exact and then to lower-case matching

def _build_event_key(row: pd.Series) -> str:
    payload = "|".join([
        str(row["provider_name"]),
        str(row["service_name"]),
        str(row["region_code"]),
        str(row["charge_period_start"]),
        str(row["charge_category"]),
        f"{row['billed_cost']:.6f}",
        f"{row['effective_cost']:.6f}",
        f"{row['consumed_quantity']:.6f}",
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
# builds a unique event key by concatenating relevant fields from a row and hashing the result using SHA-256

# all the columns are normalized to a standard set of names, filling missing columns with NA values by using the above defined functions and column_alias
def transform_focus_file(
    run_id: str,
    raw_path: Path | None = None,
    processed_dir: Path = Path("data/processed"),
) -> tuple[Path, Path, dict[str, int]]:
    processed_dir.mkdir(parents=True, exist_ok=True)
    source = raw_path or find_raw_file()
    df = pd.read_csv(source, low_memory=False)
    rows_read = len(df)

    norm = pd.DataFrame(index=df.index) # create a new DataFrame with the same index as the original DataFrame to hold normalized data
    for target, candidates in COLUMN_ALIASES.items(): # here we iterate over the COLUMN_ALIASES dictionary to normalize the columns in the DataFrame
        series = _pick_column(df, candidates)
        norm[target] = series if series is not None else pd.NA # if no matching column is found, fill with NA values

    norm["provider_name"] = norm["provider_name"].fillna("Unknown").astype(str).str.strip()
    norm["service_name"] = norm["service_name"].fillna("").astype(str).str.strip()
    norm["service_category"] = norm["service_category"].fillna("Uncategorized").astype(str).str.strip()
    norm["region_code"] = norm["region_code"].fillna("global").astype(str).str.strip().replace("", "global")
    norm["charge_category"] = norm["charge_category"].fillna("Unknown").astype(str).str.strip()
    norm["billing_currency"] = norm["billing_currency"].fillna("USD").astype(str).str.strip().str.upper().str[:3]

    parsed_dt = pd.to_datetime(norm["charge_period_start"], errors="coerce", utc=True)
    norm["consumed_quantity"] = pd.to_numeric(norm["consumed_quantity"], errors="coerce").fillna(0.0)
    norm["billed_cost"] = pd.to_numeric(norm["billed_cost"], errors="coerce")
    norm["effective_cost"] = pd.to_numeric(norm["effective_cost"], errors="coerce")
    norm["effective_cost"] = norm["effective_cost"].fillna(norm["billed_cost"])

    reasons = pd.Series("", index=df.index, dtype="string")
    missing_service = norm["service_name"].eq("") | norm["service_name"].str.lower().isin({"nan", "none"})
    bad_date = parsed_dt.isna()
    bad_cost = norm["billed_cost"].isna() | norm["effective_cost"].isna()

    reasons = reasons.where(~missing_service, reasons + "missing_service;")
    reasons = reasons.where(~bad_date, reasons + "invalid_timestamp;")
    reasons = reasons.where(~bad_cost, reasons + "missing_cost;")

    quarantine_mask = reasons.str.len() > 0
    quarantined = df.loc[quarantine_mask].copy()
    quarantined["quarantine_reason"] = reasons.loc[quarantine_mask].str.rstrip(";")

    clean = norm.loc[~quarantine_mask].copy()
    clean["charge_period_start"] = parsed_dt.loc[~quarantine_mask].dt.tz_convert(None).dt.strftime("%Y-%m-%d %H:%M:%S")
    clean["run_id"] = run_id
    clean["event_key"] = clean.apply(_build_event_key, axis=1)
    clean = clean.drop_duplicates(subset=["event_key"], keep="first")

    clean_path = processed_dir / f"clean_{run_id}.csv"
    quarantine_path = processed_dir / f"quarantine_{run_id}.csv"
    clean.to_csv(clean_path, index=False)
    quarantined.to_csv(quarantine_path, index=False)

    stats = {
        "rows_read": rows_read,
        "rows_clean": len(clean),
        "rows_quarantined": len(quarantined),
    }
    return clean_path, quarantine_path, stats


if __name__ == "__main__":
    import uuid

    rid = f"run_{uuid.uuid4().hex[:10]}"
    c_path, q_path, summary = transform_focus_file(rid)
    print(f"Run {rid}: {summary}")
    print(f"Clean -> {c_path}\nQuarantine -> {q_path}")