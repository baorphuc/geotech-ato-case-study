"""Part 2 proposed detection signal: causal cross-account shared-device check."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from src.data_quality import parse_timestamp
from src.part1_analysis import DEFAULT_TRANSACTIONS_CSV, load_transactions


def detect_shared_device_signal(
    transactions: list[dict[str, Any]],
    window_days: int | None = 30,
) -> list[dict[str, Any]]:
    """Flag transactions whose device was previously used by another customer.

    Strictly causal: only transactions with timestamp strictly earlier than the
    current transaction are visible (no future data leakage).
    """
    ordered = sorted(
        transactions,
        key=lambda tx: (
            parse_timestamp(tx["time_gmt7"]) or datetime.min,
            int(tx["tx_id"]),
        ),
    )

    # Map device_id -> {customer: latest_seen_datetime_before_curr}
    device_history: dict[str, dict[str, datetime]] = {}
    flagged: list[dict[str, Any]] = []

    for tx in ordered:
        ts = parse_timestamp(tx["time_gmt7"])
        if ts is None:
            continue

        device_id = str(tx["device_id"]).strip()
        customer = str(tx["customer"]).strip()
        seen_by = device_history.get(device_id, {})

        prior_other_customers: list[str] = []
        for other_cust, last_seen in seen_by.items():
            if other_cust == customer or last_seen >= ts:
                continue
            if window_days is None or (ts - last_seen) <= timedelta(days=window_days):
                prior_other_customers.append(other_cust)

        if prior_other_customers:
            flagged.append(
                {
                    "tx_id": tx["tx_id"],
                    "customer": customer,
                    "time_gmt7": tx["time_gmt7"],
                    "amount_vnd": tx["amount_vnd"],
                    "vendor": tx["vendor"],
                    "device_id": device_id,
                    "prior_other_customers": sorted(prior_other_customers),
                }
            )

        prev_seen = seen_by.get(customer)
        if prev_seen is None or ts > prev_seen:
            device_history.setdefault(device_id, {})[customer] = ts

    return flagged


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run causal cross-account shared-device signal (Part 2)"
    )
    parser.add_argument("--transactions", type=Path, default=DEFAULT_TRANSACTIONS_CSV)
    parser.add_argument("--window-days", type=int, default=30)
    args = parser.parse_args()

    transactions = load_transactions(args.transactions)
    alerts = detect_shared_device_signal(transactions, window_days=args.window_days)

    print(
        f"=== PART 2 SIGNAL: CAUSAL CROSS-ACCOUNT SHARED DEVICE "
        f"(window={args.window_days}d) ==="
    )
    for alert in alerts:
        print(
            f"FLAG tx #{alert['tx_id']:>2} | {alert['time_gmt7']} | "
            f"{alert['customer']:<4} | {alert['amount_vnd']:>9,} VND | "
            f"{alert['vendor']:<8} | dev={alert['device_id']} | "
            f"prior_customers={','.join(alert['prior_other_customers'])}"
        )


if __name__ == "__main__":
    main()
