# GeoTech Account Takeover — DA Intern Case Study

Analysis, detection code, SQL queries, unit tests, and AI investigation agent design for the GeoTech Account Takeover case study.

## Repository Structure

```text
├── data/
│   ├── customers.csv          # Baseline customer metadata (Thao, Minh, Lan)
│   └── transactions.csv       # 21 September 2020 transactions (GMT+7)
├── sql/
│   └── shared_devices.sql     # SQLite query for devices shared by >1 customer
├── src/
│   ├── data_quality.py        # Coordinate, IPv4, Device ID, and Haversine helpers
│   ├── part1_analysis.py      # Part 1 runner: DQ flags, geo-velocity, and SQLite query
│   └── part2_signal.py        # Part 2 runner: causal cross-account shared-device signal
├── tests/
│   ├── test_data_quality.py   # Unit tests for DQ validation, geo-velocity, and SQL
│   └── test_part2_signal.py   # Unit tests for causal shared-device signal
└── report.md                  # Full write-up (Parts 1–3, diagram, prompt, Appendix A)
```

## Requirements

- Python 3.12+ (uses built-in `sqlite3`, `csv`, `ipaddress`, `math`, `datetime`)
- `pytest` (for running the unit tests)

No API keys, secrets, or external network calls are used.

## How to Run

### 1. Part 1 Analysis (Data Quality, Geo-Velocity & SQLite Shared Devices)
```bash
python -m src.part1_analysis
```

### 2. Part 2 Detection Signal (Causal Cross-Account Shared Device)
```bash
python -m src.part2_signal
```
Optional flags: `--window-days 30` and `--transactions path/to/transactions.csv`.

### 3. Unit Tests
```bash
python -m pytest -v
```

### 4. Adding a New Transaction During Live Review
Append a row to `data/transactions.csv` (matching the existing `tx_id,customer,time_gmt7,amount_vnd,vendor,latitude,longitude,ip_address,device_id` schema) or pass a separate file via `--transactions`, then re-run:
```bash
python -m src.part1_analysis --transactions data/transactions.csv
python -m src.part2_signal --transactions data/transactions.csv
```
