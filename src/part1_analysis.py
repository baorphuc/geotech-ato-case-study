"""Part 1 analysis: data-quality checks, geo-velocity, and SQLite device sharing."""

from __future__ import annotations

import argparse
import csv
import sqlite3
from pathlib import Path
from typing import Any

from src.data_quality import (
    classify_device_id,
    haversine_km,
    is_valid_latitude,
    is_valid_longitude,
    parse_float,
    parse_timestamp,
    validate_transaction,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CUSTOMERS_CSV = ROOT_DIR / "data" / "customers.csv"
DEFAULT_TRANSACTIONS_CSV = ROOT_DIR / "data" / "transactions.csv"
DEFAULT_SHARED_DEVICES_SQL = ROOT_DIR / "sql" / "shared_devices.sql"


def load_customers(path: Path) -> dict[str, dict[str, str]]:
    """Load customer baseline metadata keyed by customer name."""
    with path.open("r", encoding="utf-8", newline="") as f:
        return {row["customer"]: row for row in csv.DictReader(f)}


def load_transactions(path: Path) -> list[dict[str, Any]]:
    """Load transaction rows from CSV without altering raw values."""
    with path.open("r", encoding="utf-8", newline="") as f:
        rows: list[dict[str, Any]] = []
        for row in csv.DictReader(f):
            rows.append(
                {
                    "tx_id": int(row["tx_id"]),
                    "customer": row["customer"].strip(),
                    "time_gmt7": row["time_gmt7"].strip(),
                    "amount_vnd": int(float(row["amount_vnd"])),
                    "vendor": row["vendor"].strip(),
                    "latitude": row["latitude"].strip(),
                    "longitude": row["longitude"].strip(),
                    "ip_address": row["ip_address"].strip(),
                    "device_id": row["device_id"].strip(),
                }
            )
        return rows


def _has_valid_coords(tx: dict[str, Any]) -> bool:
    return is_valid_latitude(tx["latitude"]) and is_valid_longitude(tx["longitude"])


def _compute_pair_metrics(
    curr_tx: dict[str, Any], ref_tx: dict[str, Any]
) -> tuple[float | None, float | None, float | None]:
    """Return (hours, distance_km, implied_speed_kmh) from ref_tx to curr_tx."""
    t_curr = parse_timestamp(curr_tx["time_gmt7"])
    t_ref = parse_timestamp(ref_tx["time_gmt7"])
    if t_curr is None or t_ref is None:
        return None, None, None

    hours = (t_curr - t_ref).total_seconds() / 3600.0
    if not (_has_valid_coords(curr_tx) and _has_valid_coords(ref_tx)):
        return hours, None, None

    lat1 = parse_float(ref_tx["latitude"])
    lon1 = parse_float(ref_tx["longitude"])
    lat2 = parse_float(curr_tx["latitude"])
    lon2 = parse_float(curr_tx["longitude"])
    assert lat1 is not None and lon1 is not None and lat2 is not None and lon2 is not None

    dist_km = haversine_km(lat1, lon1, lat2, lon2)
    speed_kmh = (dist_km / hours) if hours > 0 else None
    return hours, dist_km, speed_kmh


def compute_geo_velocity(
    transactions: list[dict[str, Any]],
    customers: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    """Compute data-quality flags, distance, and implied speed per customer.

    Primary metrics are strictly computed from each customer's immediately
    previous chronological transaction (returning None when either coordinate
    is invalid). Secondary fallback metrics from the last valid-coordinate
    transaction are populated only when the immediately previous transaction
    had invalid coordinates.
    """
    by_customer: dict[str, list[dict[str, Any]]] = {}
    for tx in transactions:
        by_customer.setdefault(tx["customer"], []).append(tx)

    enriched: list[dict[str, Any]] = []
    for customer_name, cust_txs in by_customer.items():
        cust_txs.sort(
            key=lambda r: (parse_timestamp(r["time_gmt7"]) or parse_timestamp("1970-01-01 00:00"), r["tx_id"])
        )
        usual_device = customers.get(customer_name, {}).get("usual_device", "")

        prev_tx: dict[str, Any] | None = None
        last_valid_geo_tx: dict[str, Any] | None = None

        for tx in cust_txs:
            dq_errors = validate_transaction(tx)
            curr_valid_geo = _has_valid_coords(tx)

            hours_prev: float | None = None
            dist_prev: float | None = None
            speed_prev: float | None = None
            dist_last_valid: float | None = None
            speed_last_valid: float | None = None

            if prev_tx is not None:
                hours_prev, dist_prev, speed_prev = _compute_pair_metrics(tx, prev_tx)
                if (
                    curr_valid_geo
                    and not _has_valid_coords(prev_tx)
                    and last_valid_geo_tx is not None
                ):
                    _, dist_last_valid, speed_last_valid = _compute_pair_metrics(
                        tx, last_valid_geo_tx
                    )

            enriched.append(
                {
                    **tx,
                    "dq_errors": dq_errors,
                    "device_type": classify_device_id(tx["device_id"]),
                    "is_usual_device": tx["device_id"] == usual_device,
                    "prev_tx_id": prev_tx["tx_id"] if prev_tx else None,
                    "hours_since_prev": hours_prev,
                    "distance_km_from_prev": dist_prev,
                    "implied_speed_kmh": speed_prev,
                    "last_valid_geo_tx_id": (
                        last_valid_geo_tx["tx_id"]
                        if (prev_tx and not _has_valid_coords(prev_tx) and last_valid_geo_tx)
                        else None
                    ),
                    "distance_km_from_last_valid_geo": dist_last_valid,
                    "speed_kmh_from_last_valid_geo": speed_last_valid,
                }
            )

            prev_tx = tx
            if curr_valid_geo:
                last_valid_geo_tx = tx

    enriched.sort(key=lambda r: r["tx_id"])
    return enriched


def run_shared_devices_sql(
    transactions: list[dict[str, Any]],
    sql_path: Path = DEFAULT_SHARED_DEVICES_SQL,
) -> list[dict[str, Any]]:
    """Load transactions into in-memory SQLite and execute shared_devices.sql."""
    query = sql_path.read_text(encoding="utf-8")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            """
            CREATE TABLE transactions (
                tx_id INTEGER PRIMARY KEY,
                customer TEXT NOT NULL,
                time_gmt7 TEXT NOT NULL,
                amount_vnd INTEGER NOT NULL,
                vendor TEXT NOT NULL,
                latitude TEXT NOT NULL,
                longitude TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                device_id TEXT NOT NULL
            )
            """
        )
        conn.executemany(
            """
            INSERT INTO transactions (
                tx_id, customer, time_gmt7, amount_vnd, vendor,
                latitude, longitude, ip_address, device_id
            ) VALUES (
                :tx_id, :customer, :time_gmt7, :amount_vnd, :vendor,
                :latitude, :longitude, :ip_address, :device_id
            )
            """,
            transactions,
        )
        rows = conn.execute(query).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def find_shared_ips(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return IP addresses seen across more than one customer."""
    by_ip: dict[str, list[dict[str, Any]]] = {}
    for tx in transactions:
        by_ip.setdefault(tx["ip_address"], []).append(tx)

    shared: list[dict[str, Any]] = []
    for ip, txs in sorted(by_ip.items()):
        custs = sorted({t["customer"] for t in txs})
        if len(custs) > 1:
            shared.append(
                {
                    "ip_address": ip,
                    "customers": ",".join(custs),
                    "tx_ids": [t["tx_id"] for t in txs],
                }
            )
    return shared


def _fmt_num(val: float | None, decimals: int = 1) -> str:
    return "-" if val is None else f"{val:,.{decimals}f}"


def main() -> None:
    parser = argparse.ArgumentParser(description="GeoTech Part 1 fraud evidence analysis")
    parser.add_argument("--transactions", type=Path, default=DEFAULT_TRANSACTIONS_CSV)
    parser.add_argument("--customers", type=Path, default=DEFAULT_CUSTOMERS_CSV)
    parser.add_argument("--sql", type=Path, default=DEFAULT_SHARED_DEVICES_SQL)
    args = parser.parse_args()

    customers = load_customers(args.customers)
    transactions = load_transactions(args.transactions)
    results = compute_geo_velocity(transactions, customers)
    shared_devices = run_shared_devices_sql(transactions, args.sql)
    shared_ips = find_shared_ips(transactions)

    print("=== 1. DATA QUALITY FLAGS ===")
    flagged = [r for r in results if r["dq_errors"]]
    if not flagged:
        print("None")
    else:
        for r in flagged:
            print(
                f"tx #{r['tx_id']:>2} ({r['customer']:<4}) | errors={','.join(r['dq_errors'])} "
                f"| lat={r['latitude']} lon={r['longitude']} ip={r['ip_address']}"
            )

    print("\n=== 2. PER-TRANSACTION GEO-VELOCITY (FROM IMMEDIATELY PREVIOUS TX) ===")
    header = (
        f"{'ID':>2} | {'Cust':<4} | {'Time (GMT+7)':<16} | {'Amount':>10} | {'Vendor':<16} | "
        f"{'UsualDev':<8} | {'DevType':<4} | {'Prev':>4} | {'Hrs':>6} | {'Dist(km)':>9} | "
        f"{'Speed(km/h)':>11} | {'Notes'}"
    )
    print(header)
    print("-" * len(header))
    for r in results:
        notes: list[str] = []
        if r["dq_errors"]:
            notes.append("DQ:" + ",".join(r["dq_errors"]))
        if r["distance_km_from_last_valid_geo"] is not None:
            notes.append(
                f"from #{r['last_valid_geo_tx_id']}: "
                f"{r['distance_km_from_last_valid_geo']:,.1f} km, "
                f"{r['speed_kmh_from_last_valid_geo']:,.1f} km/h"
            )
        print(
            f"{r['tx_id']:>2} | {r['customer']:<4} | {r['time_gmt7']:<16} | "
            f"{r['amount_vnd']:>10,} | {r['vendor']:<16} | "
            f"{str(r['is_usual_device']):<8} | {r['device_type']:<4} | "
            f"{str(r['prev_tx_id'] or '-'):>4} | {_fmt_num(r['hours_since_prev'], 2):>6} | "
            f"{_fmt_num(r['distance_km_from_prev'], 1):>9} | "
            f"{_fmt_num(r['implied_speed_kmh'], 1):>11} | {'; '.join(notes)}"
        )

    print("\n=== 3. SQLITE QUERY: DEVICES USED BY >1 CUSTOMER ===")
    for row in shared_devices:
        print(
            f"device={row['device_id']} | customers={row['customers']} "
            f"({row['customer_count']}) | tx_count={row['tx_count']} "
            f"| window={row['first_seen']} .. {row['last_seen']}"
        )

    print("\n=== 4. REFERENCE: IPS SHARED BY >1 CUSTOMER ===")
    for row in shared_ips:
        print(
            f"ip={row['ip_address']} | customers={row['customers']} | tx_ids={row['tx_ids']}"
        )


if __name__ == "__main__":
    main()
