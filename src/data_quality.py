"""Data-quality validation and geospatial helper functions."""

from __future__ import annotations

import ipaddress
import math
import re
from datetime import datetime

MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
UUID_RE = re.compile(
    r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$"
)
TIME_FORMAT = "%Y-%m-%d %H:%M"
EARTH_RADIUS_KM = 6371.0


def parse_float(value: object) -> float | None:
    """Parse a finite float value, returning None when invalid."""
    try:
        parsed = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def is_valid_latitude(lat: object) -> bool:
    """Return True iff lat is a finite number within [-90, 90]."""
    val = parse_float(lat)
    return val is not None and -90.0 <= val <= 90.0


def is_valid_longitude(lon: object) -> bool:
    """Return True iff lon is a finite number within [-180, 180]."""
    val = parse_float(lon)
    return val is not None and -180.0 <= val <= 180.0


def is_valid_ipv4(ip: object) -> bool:
    """Return True iff ip is a syntactically valid IPv4 address."""
    if ip is None:
        return False
    try:
        ipaddress.IPv4Address(str(ip).strip())
        return True
    except ipaddress.AddressValueError:
        return False


def classify_device_id(device_id: object) -> str:
    """Classify a device identifier as 'mac', 'uuid', or 'unknown'.

    Both MAC addresses and standard 8-4-4-4-12 UUIDs are treated as valid
    client/platform identifiers rather than formatting errors.
    """
    if device_id is None:
        return "unknown"
    text = str(device_id).strip()
    if MAC_RE.match(text):
        return "mac"
    if UUID_RE.match(text):
        return "uuid"
    return "unknown"


def parse_timestamp(ts: object) -> datetime | None:
    """Parse a GMT+7 timestamp string ('YYYY-MM-DD HH:MM')."""
    if ts is None:
        return None
    try:
        return datetime.strptime(str(ts).strip(), TIME_FORMAT)
    except ValueError:
        return None


def validate_transaction(row: dict[str, object]) -> list[str]:
    """Return deterministic data-quality error codes for a transaction row."""
    errors: list[str] = []

    if parse_timestamp(row.get("time_gmt7")) is None:
        errors.append("invalid_timestamp")

    amount = parse_float(row.get("amount_vnd"))
    if amount is None or amount <= 0:
        errors.append("invalid_amount")

    if not is_valid_latitude(row.get("latitude")):
        errors.append("invalid_latitude")

    if not is_valid_longitude(row.get("longitude")):
        errors.append("invalid_longitude")

    if not is_valid_ipv4(row.get("ip_address")):
        errors.append("invalid_ipv4")

    if classify_device_id(row.get("device_id")) == "unknown":
        errors.append("invalid_device_id")

    return errors


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c
