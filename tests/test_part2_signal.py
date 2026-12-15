"""Unit tests for the Part 2 causal cross-account shared-device signal."""

from pathlib import Path

from src.part1_analysis import load_transactions
from src.part2_signal import detect_shared_device_signal

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_causal_shared_device_signal_on_case_dataset():
    transactions = load_transactions(ROOT_DIR / "data" / "transactions.csv")
    alerts = detect_shared_device_signal(transactions, window_days=30)
    flagged_ids = [a["tx_id"] for a in alerts]

    # Thao #2 is the first observation on A8:20..., so it cannot be flagged causally.
    # Lan #17-#19 trigger on prior Thao #2; Thao #8 (20:42) triggers 6 min after Lan #19;
    # Lan #20 triggers at 20:50.
    assert flagged_ids == [17, 18, 19, 8, 20]
    by_id = {a["tx_id"]: a for a in alerts}
    assert by_id[17]["prior_other_customers"] == ["Thao"]
    assert by_id[8]["prior_other_customers"] == ["Lan"]


def test_window_expiration_respects_time_cutoff():
    transactions = load_transactions(ROOT_DIR / "data" / "transactions.csv")
    # 7-day window expires the Sep 5 -> Sep 19 link from Thao #2,
    # so Lan #17-#20 only see Lan, whereas Thao #8 (11 min after Lan #17) still fires.
    alerts = detect_shared_device_signal(transactions, window_days=7)
    assert [a["tx_id"] for a in alerts] == [8, 20]


def test_single_customer_device_reuse_never_flags():
    txs = [
        {
            "tx_id": 1,
            "customer": "Minh",
            "time_gmt7": "2020-09-03 09:10",
            "amount_vnd": 350000,
            "vendor": "Grab",
            "device_id": "3C:22:FB:10:4A:91",
        },
        {
            "tx_id": 2,
            "customer": "Minh",
            "time_gmt7": "2020-09-03 21:05",
            "amount_vnd": 1800000,
            "vendor": "Changi",
            "device_id": "3C:22:FB:10:4A:91",
        },
    ]
    assert detect_shared_device_signal(txs, window_days=30) == []
