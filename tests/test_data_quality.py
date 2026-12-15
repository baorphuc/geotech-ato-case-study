"""Unit tests for data-quality checks and Part 1 geo-velocity calculations."""

from pathlib import Path

from src.data_quality import (
    classify_device_id,
    haversine_km,
    is_valid_ipv4,
    is_valid_latitude,
    is_valid_longitude,
    validate_transaction,
)
from src.part1_analysis import (
    compute_geo_velocity,
    load_customers,
    load_transactions,
    run_shared_devices_sql,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_coordinate_validation():
    assert is_valid_latitude(90.0)
    assert is_valid_latitude(-90.0)
    assert not is_valid_latitude(-92.253425)  # tx #7
    assert not is_valid_latitude("not_a_number")

    assert is_valid_longitude(180.0)
    assert is_valid_longitude(-180.0)
    assert not is_valid_longitude(180.1)


def test_ipv4_validation():
    assert is_valid_ipv4("156.33.242.12")
    assert is_valid_ipv4("13.32.32.0")
    assert not is_valid_ipv4("156.33.341.9")  # tx #9 octet > 255
    assert not is_valid_ipv4("999.0.0.1")
    assert not is_valid_ipv4("")


def test_device_id_classification_accepts_mac_and_uuid():
    assert classify_device_id("F4:5C:89:A3:03:A7") == "mac"
    assert classify_device_id("BE084451-3CC0-46FB-8CCE-F29D2C48B68D") == "uuid"
    assert classify_device_id("86310E68-9C9A-437E-9EA7-58CCD3DEB168") == "uuid"
    assert classify_device_id("E892B60A-05EB-4F56-9C1D-AE6C08FF1E55") == "uuid"
    assert classify_device_id("bad-device-id") == "unknown"


def test_validate_transaction_flags_dataset_errors():
    transactions = {t["tx_id"]: t for t in load_transactions(ROOT_DIR / "data" / "transactions.csv")}

    assert validate_transaction(transactions[1]) == []
    assert validate_transaction(transactions[5]) == []  # UUID is valid format
    assert validate_transaction(transactions[7]) == ["invalid_latitude"]
    assert validate_transaction(transactions[9]) == ["invalid_ipv4"]


def test_haversine_and_geo_velocity_on_dataset():
    assert haversine_km(21.0285, 105.8542, 21.0285, 105.8542) == 0.0

    customers = load_customers(ROOT_DIR / "data" / "customers.csv")
    transactions = load_transactions(ROOT_DIR / "data" / "transactions.csv")
    by_id = {r["tx_id"]: r for r in compute_geo_velocity(transactions, customers)}

    # tx #7 has invalid latitude, so both #7 and #8 have None primary distance/speed
    assert by_id[7]["distance_km_from_prev"] is None
    assert by_id[7]["implied_speed_kmh"] is None
    assert by_id[8]["distance_km_from_prev"] is None
    assert by_id[8]["implied_speed_kmh"] is None
    # Secondary reference from last valid geo (#6) is populated for #8
    assert by_id[8]["last_valid_geo_tx_id"] == 6
    assert by_id[8]["distance_km_from_last_valid_geo"] is not None

    # Speed rule trap on Lan: #17 (~45 km/h over 12 days) vs #21 (~1,169 km/h after fraud)
    assert 44.0 < by_id[17]["implied_speed_kmh"] < 46.0
    assert 1160.0 < by_id[21]["implied_speed_kmh"] < 1180.0


def test_shared_devices_sql_finds_cross_account_device():
    transactions = load_transactions(ROOT_DIR / "data" / "transactions.csv")
    rows = run_shared_devices_sql(transactions, ROOT_DIR / "sql" / "shared_devices.sql")
    assert len(rows) == 1
    assert rows[0]["device_id"] == "A8:20:66:58:8D:41"
    assert rows[0]["customer_count"] == 2
    assert set(rows[0]["customers"].split(",")) == {"Thao", "Lan"}
    assert rows[0]["tx_count"] == 6
