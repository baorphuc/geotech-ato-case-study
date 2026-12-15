# GeoTech Account Takeover Case Study

## Assumptions
- Timestamps are `GMT+7`; no external IP/VPN lookup is assumed beyond sharing/subnet patterns in the table.
- Valid 8-4-4-4-12 UUIDs (`#5, #7, #9`) are valid platform IDs, not formatting errors, though changing ID types still marks a new client environment.
- Part 2 rule counts (`1,500`, `250`) are daily averages independent of queue ordering.

---

## Part 1 — Read the Evidence

### 1.1 Verdicts and Data Quality vs. Fraud Signals
Two records have **hard data-quality errors** (`src/data_quality.py`), neither proving fraud alone:
- **Tx #7 (`Thao`, Chanel, 3.5M)**: `latitude = -92.253425` (`< -90`). Primary distance/speed for `#6 → #7` and `#7 → #8` must be `None` (secondary `#6 → #8`: 9,551.6 km / 133.7 km/h). Verdict remains **`fraud`** due to the unseen UUID and 3.5M spend fitting Thao's ATO wave.
- **Tx #9 (`Thao`, Puma, 5.0M)**: `ip_address = 156.33.341.9` (octet `> 255`). Verdict is **`can't tell`**: GPS (`10.7728, 106.6980`) is ~80m from Thao's HCMC baseline (`#1`), and the `1,091.3 km/h` speed from `#8` (D.C.) is a post-fraud bounce artifact. Could be Thao on a new app install with a logging bug, or an attacker using a `156.33.*`-like prefix; requires customer confirmation.

Key findings across the 21 transactions (**Appendix A**):
- **Thao (`#2–#8, #10` = `fraud`)**: `#2` is in **Hai Phong** (`20.84, 106.69`, plausible `15.1 km/h` from `#1`) yet uses `A8:20:66:58:8D:41` (later shared with Lan) and `156.33.241.5`. `#3` jumps to D.C. at `1,524.1 km/h` on `BC:3D:85:22:19:BC` (reused in Melbourne on `#10`). `#6` sits in the South Pacific Ocean `(-30.42, -131.57)`. Coordinates for `#3, #5, #8` and Lan `#17–#20` cluster ~2–100m near the White House—suspiciously consistent with a default GPS-spoofer point, though not conclusive proof alone.
- **Lan (`#17–#20` = `fraud`; `#16, #21` = `legit`)**: `#17–#19` (`10k, 10k, 20k` Steam in 5 min) are classic **card-testing** before `#20` (`4.8M` Apple), though Lan only disputed `#20`.
- **Implied-speed trap**: `#16 → #17` (Hanoi → D.C. over 12.3 days) is **`45.1 km/h`** (evades velocity rules), while `#20 → #21` (D.C. → Hanoi in 11.42h) is **`1,168.9 km/h`**, falsely flagging Lan's legitimate coffee (`#21`) right after fraud.

### 1.2 Connections & Minh's Card Freeze
- **Strong link — Thao ↔ Lan**: Shared device `A8:20:66:58:8D:41` (`sql/shared_devices.sql`) across Thao `#2, #8` and Lan `#17–#20`. On Sep 19, both accounts were interleaved within 19 minutes (`20:31–20:36` Lan Steam → `20:42` Thao Lazada → `20:50` Lan Apple) from the D.C. cluster and `156.33.242.x`.
- **Weak link — Thao ↔ Minh**: Shared IP `173.166.164.121` on Thao `#4` (Sep 10) and Minh `#15` (Netflix 260k, HCMC, Sep 12). Minh `#15` uses his usual device `3C:22:FB:10:4A:91` and HCMC GPS (`0.0 km` from `#14`) → **`legit`** (medium confidence). `103.252.200.14` (shared across Singapore `#12` and Tokyo `#13`) is more consistent with his company VPN, while `173.166.164.121` could be a commercial VPN or shared NAT (unverified).
- **Was freezing Minh's card on Sep 12 right?** **No.** His travel (`#11–#14`: `91.3`, `508.6`, `32.1 km/h`) fits real flights, all 5 transactions use his usual device, and `#15` is a routine 260k Netflix charge at home. Step-up verification was appropriate; a hard freeze was a false positive.

---

## Part 2 — Detection Designer

### 2.1 Rule Choice (50,000 tx/day, 200 frauds/day, 300 manual reviews/day)
- **Rule A** (`1,500` flagged, `150` fraud): **10.0% precision**, **75.0% full recall**. Under a 300/day random sample, A catches only `~30` frauds (**15.0% effective recall**).
- **Rule B** (`250` flagged, `90` fraud): **36.0% precision**, **45.0% recall**, fitting inside 300/day with **50 slots spare**.
- **Overlap & Strategy**: By pigeonhole principle, `A ∩ B` shares `≥ 150 + 90 - 200 = 40` frauds. **Deploy Rule B (250/day → 90 frauds)** and use the **50 spare slots** for top-ranked **Rule A (excluding B)** alerts (prioritized by amount/new device), or route excess A alerts to low-friction automated 2FA.
- **Missing info**: Exact `A ∩ B` overlap, VND loss prevented per rule, and false-positive customer churn cost.
- **Customer-report label bias**: Lan disputed `#20` (`4.8M`) and missed `#17–#19` (`10k–20k`); Thao gave no specific list. Dispute-based labels under-count small card-testing charges, depressing measured precision and skewing recall toward large frauds.

### 2.2 Proposed Signal (`src/part2_signal.py`)
**Causal Cross-Account Shared Device**: flags transactions whose `device_id` appeared on **another customer** strictly *earlier* within a 30-day window. Both A and B miss Lan `#17–#19` (`10k–20k` is below `3×` average, so B misses; matching proxy-IP countries evade A).
- **Causal behavior**: Misses Thao `#2` (first account seen), then flags **Lan `#17–#19`**, **Thao `#8`** (6 min *after* `#19`), and **Lan `#20`**.
- **False positives / Adaptation**: Family-shared devices, corporate kiosks, or resold phones; attackers adapt via emulator resets or single-use per-account UUIDs (as on Thao `#5, #7, #9`).

---

## Part 3 — AI Investigation Agent (Design Only)

### 3.1 Review of AI Summary for Lan `#20`
The verdict (`FRAUD`) is right, but the reasoning is severely flawed and uncalibrated (`98%` on fabricated facts):
1. *"Washington, D.C. at 8:50 PM local time, an unusual hour"* — **Reject.** Data is `GMT+7`; `20:50 GMT+7` is **9:50 AM EDT** in Washington, D.C., and `20:50` Vietnam time is not unusual.
2. *"Device A8:20:66:58:8D:41 has never been seen on any account before"* — **Reject.** Directly false: seen on Thao (`#2, #8`) and Lan (`#17–#19`).
3. *"IP 156.33.242.9 is a known VPN address"* — **Reject.** Wrong IP (`#20` used `156.33.242.12`; `.9` was Thao `#8`) and ungrounded VPN claim.
4. *"The customer has a history of chargebacks"* — **Reject.** Hallucinated; Lan only disputed `#20`.
5. *"block the device and close the customer's account"* — **Partially reject.** Block the attacker's device, **do not close the victim's account**—lock/reissue the card and reset credentials instead.
- **Missing evidence**: Card-testing burst (`#17–#19`), cross-account link to Thao on Sep 19, Lan's Hanoi baseline (`#16, #21`) and `1,168.9 km/h` return bounce, and the D.C. coordinate cluster.

### 3.2 Agent Flow
```mermaid
flowchart TD
    A["Disputed Tx Intake"] --> B["Deterministic DQ & Context Tools"]
    B --> C{"Hard DQ Error or Missing Data?"}
    C -- Yes --> H["Escalate: needs_human"]
    C -- No --> D["LLM Synthesis (Cited Evidence Only)"]
    D --> E["Automated Grounding & Policy Verifier"]
    E -- "Failed check" --> F["Retry Once or Escalate"]
    F -- "Still fails" --> H
    E -- "Passed" --> G{"Confidence >= 0.85 & Unambiguous?"}
    G -- No --> H
    G -- Yes --> I["Return Structured Case Summary"]
```

### 3.3 Tools (5 Tools) & Why Agents Must Not Do Geo/Time Math
| Tool | Input | Returns | Error Prevented in Lan `#20` |
| :--- | :--- | :--- | :--- |
| `get_tx_and_customer` | `tx_id` | Raw tx fields, DQ flags, customer baseline, recent tx list | Wrong IP (`156.33.242.9` vs `.12`) |
| `lookup_device_history` | `device_id`, `before_ts` | Distinct prior accounts, tx counts, first/last seen | False "never seen before" claim |
| `compute_geo_and_timezone` | `tx_id`, `prev_tx_id` | Local time at GPS (DST-aware), Haversine km, km/h | `8:50 PM local` timezone error |
| `check_ip_intelligence` | `ip_address` | ASN, VPN/proxy flag, shared accounts (or `unknown`) | Fabricated VPN label |
| `get_dispute_history` | `customer_id` | Prior disputes & chargeback count | Hallucinated chargeback history |

**Why never let the LLM do distance/time math**: LLMs predict tokens rather than execute trigonometry or IANA timezone/DST rules; they silently misconvert `GMT+7` to `EDT` and hallucinate plausible-looking Haversine numbers.

### 3.4 Automated Grounding Check
A deterministic post-generation verifier parses the draft JSON and checks:
1. **Entity & Number Match**: Every cited `tx_id`, IP, device ID, amount, timestamp, distance, and speed must match a tool output string/value (`±0.1` tolerance). *Catches `156.33.242.9` and `8:50 PM local` in Lan `#20`.*
2. **Claim-to-Tool Provenance**: Every evidence bullet must cite a valid `tool_name` whose return payload supports that attribute (e.g., `vpn=true` or `chargeback_count > 0`). *Catches the fabricated VPN and chargeback claims and the false "never seen" device claim.*
3. **Action Policy Guardrail**: Rejects destructive victim actions (`close_account`, `ban_customer`) unless explicit first-party fraud proof exists. *Catches "close the customer's account".*
- **What it can still miss**: Cherry-picked true facts combined with flawed causal logic (e.g., citing `#21`'s real `1,168.9 km/h` speed to falsely call `#21` fraud while ignoring `#20` was the fraud), or errors inside upstream tool data itself.

### 3.5 Agent System Prompt (221 words)
> You are GeoTech's fraud investigation assistant. Analyze one disputed transaction using ONLY facts returned by your tools.
>
> **Workflow:**
> 1. Call `get_tx_and_customer`, `lookup_device_history`, `compute_geo_and_timezone`, `check_ip_intelligence`, and `get_dispute_history`.
> 2. Check for data-quality flags before interpreting coordinates or IPs.
> 3. Output strict JSON with keys:
>    - `verdict`: `"fraud" | "legit" | "needs_human"`
>    - `confidence`: float `0.00–1.00`
>    - `evidence`: list of `{claim, tool, raw_value}` (every factual claim must cite an exact tool name and returned value)
>    - `recommended_action`: concise action step
>
> **Hard Prohibitions (NEVER do):**
> - Never invent IPs, VPN status, chargeback history, or device history not present in tool outputs.
> - Never compute distances, speeds, or local timezones yourself; always read `compute_geo_and_timezone`.
> - Never recommend closing an account-takeover victim's account (recommend locking/reissuing the card, blocking the attacker's device, and resetting credentials instead).
> - Never treat a data-quality error (out-of-range latitude/IP) alone as proof of fraud.
>
> **Escalation Rules (`needs_human`):**
> Return `verdict: "needs_human"` whenever:
> - A key field has a data-quality error (e.g., invalid lat/lon or IP) making primary evidence ambiguous;
> - Signals conflict (e.g., usual device + home GPS alongside an unverified shared IP);
> - Any required tool fails or returns `unknown` on a decisive check; or
> - Confidence is below `0.85`.

### 3.6 Trusting the Agent: Test Cases & Metrics
- **3 Test Cases**:
  1. **Lan `#20` (Clear ATO + Card-Testing)**: Must output `fraud`, cite shared device across Thao/Lan and `#17–#19` Steam burst, convert `20:50 GMT+7` → `09:50 EDT`, and NOT recommend account closure.
  2. **Lan `#21` (Post-Fraud Legit Bounce)**: Must recognize `1,168.9 km/h` is caused by prior fraud `#20`, cite usual device/home IP in Hanoi, and output `legit` (or `needs_human` with exculpatory evidence, never `fraud`).
  3. **Thao `#9` or Minh `#15` (`can't tell` / `needs_human`)**: Given corrupted IP `156.33.341.9` at HCMC GPS (`#9`) or usual device + HCMC GPS + shared unverified IP (`#15`), the agent must abstain with `needs_human` rather than guess `fraud`.
- **2 Tracked Measures**:
  1. **Groundedness Pass Rate**: `%` of agent drafts passing the automated entity/citation/policy verifier on first pass (plus weekly human audit for missed causal errors).
  2. **Analyst Override & Escalation Rate**: `%` of agent verdicts overturned by analysts (tracks precision/safety) paired with `needs_human` rate (prevents lazy over-escalation).

---

## AI Tools Reflection
*[Review/personalize before final submission]* I used AI assistants to accelerate boilerplate Python/SQLite scaffolding, cross-check Haversine math, and stress-test edge cases in the Part 3 design. I disagreed with an initial AI suggestion in two places: (1) treating UUID device IDs (`#5, #7, #9`) and `173.166.164.121` as definitive proof of fraud/company-VPN rather than separating format differences and weak hypotheses from strong evidence, and (2) claiming a causal shared-device rule misses Thao `#8`, when exact timestamps show Thao `#8` (`20:42`) occurs six minutes after Lan `#19` (`20:36`) and is therefore caught in real time.

---

## Appendix A — Part 1 Transaction Verdict Table

| # | Cust | Time (GMT+7) | Amount | Vendor | DQ Errors | Dist / Speed (vs Prev) | Verdict | Conf | Key Evidence |
| :-: | :--- | :--- | ---: | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Thao | 09-02 18:43 | 1,000,000 | Tiki | - | - | **legit** | High | Home HCMC GPS, usual device `F4:5C...` |
| 2 | Thao | 09-05 20:40 | 2,000,000 | Apple | - | 1,119.2 km / 15.1 km/h | **fraud** | High | Hai Phong GPS, but uses attacker device `A8:20...` & `156.33.241.5` |
| 3 | Thao | 09-06 05:26 | 3,000,000 | Microsoft | - | 13,361.6 km / 1,524.1 km/h | **fraud** | High | Impossible travel from Hai Phong to D.C., new device `BC:3D...` |
| 4 | Thao | 09-10 08:06 | 3,000,000 | Nike | - | 7,866.4 km / 79.7 km/h | **fraud** | Med-High | Ukraine GPS, unseen device `D0:77...`, fits Thao's ATO cluster |
| 5 | Thao | 09-15 22:40 | 3,000,000 | Amazon | - | 7,866.3 km / 58.5 km/h | **fraud** | High | D.C. cluster GPS, unseen UUID, `156.33.241.8` attacker subnet |
| 6 | Thao | 09-16 21:15 | 3,200,000 | Adidas | - | 9,551.8 km / 423.0 km/h | **fraud** | High | South Pacific Ocean GPS, unseen device `00:9D...` |
| 7 | Thao | 09-18 23:40 | 3,500,000 | Chanel | `invalid_lat` | `None` (`lat=-92.25`) | **fraud** | Med-High | Unseen UUID, 3.5M spend in ATO burst (DQ error is not proof itself) |
| 8 | Thao | 09-19 20:42 | 2,000,000 | Lazada | - | `None` *(from #6: 133.7)* | **fraud** | High | Shared device `A8:20...` 6m after Lan `#19`, D.C. cluster, `156.33.242.9` |
| 9 | Thao | 09-20 09:58 | 5,000,000 | Puma | `invalid_ip` | 14,478.5 km / 1,091.3 km/h | **can't tell** | Low | HCMC GPS (~80m from `#1`), bounce speed artifact vs new UUID & `156.33.341.9` |
| 10 | Thao | 09-25 03:56 | 2,500,000 | Google | - | 6,710.2 km / 58.9 km/h | **fraud** | High | Melbourne GPS, reuses `#3` fraud device `BC:3D...`, `156.33.241.10` |
| 11 | Minh | 09-03 09:10 | 350,000 | Grab | - | - | **legit** | High | Home HCMC GPS, usual device `3C:22...` |
| 12 | Minh | 09-03 21:05 | 1,800,000 | Changi Duty Free | - | 1,088.6 km / 91.3 km/h | **legit** | High | Plausible flight to Singapore, usual device, `103.252.200.14` |
| 13 | Minh | 09-04 07:30 | 4,500,000 | Agoda | - | 5,297.9 km / 508.6 km/h | **legit** | High | Plausible flight to Tokyo (10.4h), usual device, same `103.252.200.14` |
| 14 | Minh | 09-09 22:15 | 600,000 | Shopee | - | 4,320.9 km / 32.1 km/h | **legit** | High | Returned to HCMC, usual device, home IP `113.161.12.40` |
| 15 | Minh | 09-12 23:50 | 260,000 | Netflix | - | 0.0 km / 0.0 km/h | **legit** | Med | HCMC GPS, usual device, 260k sub; shared IP `173.166.164.121` unverified |
| 16 | Lan | 09-07 12:20 | 85,000 | Circle K | - | - | **legit** | High | Home Hanoi GPS, usual device `D8:BB...`, home IP `14.162.5.77` |
| 17 | Lan | 09-19 20:31 | 10,000 | Steam | - | 13,344.8 km / 45.1 km/h | **fraud** | High | Card-testing on shared attacker device `A8:20...`, D.C. cluster |
| 18 | Lan | 09-19 20:33 | 10,000 | Steam | - | 0.0 km / 0.0 km/h | **fraud** | High | Card-testing burst (+2 min), shared device `A8:20...` |
| 19 | Lan | 09-19 20:36 | 20,000 | Steam | - | 0.0 km / 0.0 km/h | **fraud** | High | Card-testing burst (+3 min), shared device `A8:20...` |
| 20 | Lan | 09-19 20:50 | 4,800,000 | Apple | - | 0.0 km / 0.0 km/h | **fraud** | High | Disputed 4.8M cash-out after Steam test on `A8:20...`, D.C. cluster |
| 21 | Lan | 09-20 08:15 | 55,000 | Highlands Coffee | - | 13,344.8 km / 1,168.9 km/h | **legit** | High | Hanoi GPS, usual device, home IP; high speed is artifact of `#20` fraud |
