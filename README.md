# ArduPilot Log QA Analyzer

Automated pre-release **QA checklist analyzer** and **HTML report generator** for ArduPilot DataFlash logs (`.bin` binary and `.log` ASCII), built with zero external dependencies in pure Python.

Designed for **Hardware / Embedded QA Engineers** validating UAV and UGV (ground robotics) platforms running ArduPilot.

---

## Key Features

- **Native DataFlash `.bin` & `.log` Parser:** Parses `0xA3 0x95` binary frames and dynamic `FMT` schema definitions (`PARM`, `BAT`/`CURR`, `VIBE`, `RCIN`, `EKF4`/`XKF4`, `GPS`, `ERR`, `MSG`).
- **Automated Hardware & Telemetry QA Checklist:**
  - **Battery & Power:** Minimum voltage (respects `BATT_LOW_VOLT` / `BATT_CRT_VOLT` from `PARM`), voltage sag, peak current.
  - **IMU Vibration & Clipping:** Peak `VibeX` / `VibeY` / `VibeZ` against ArduPilot thresholds (`30` / `60 m/s^2`) and accelerometer clipping counters (`Clip0..2`).
  - **RC Link Stability:** Detects low-PWM failsafe frames (`< 900`) and telemetry dropouts/gaps.
  - **EKF / State Estimator:** Monitors innovation variances (`SV`, `SP`, `SH`, `SM`) for spikes.
  - **GPS Fix & Accuracy:** Checks 3D fix continuity, minimum satellite count, and `HDop`.
  - **System Errors & Alerts:** Flags `ERR` subsystem codes and critical `MSG` entries (`Failsafe`, `PreArm`, `Crash`, `EKF`).
- **Self-Contained HTML & JSON Reports:** Generates dark-themed HTML reports with inline SVG time-series charts (no internet or external JS libraries required).
- **CI/CD Friendly Exit Codes:** Returns `0` on `PASS`/`WARN` (or `1` on `WARN` with `--strict`) and `1` on `FAIL`.

---

## Quick Start

```bash
# 1. Clone and install (editable mode)
git clone https://github.com/SamovarSmoked/ardupilot-log-qa.git
cd ardupilot-log-qa
pip install -e .

# 2. Generate sample healthy & faulty DataFlash .bin logs
ardupilot-qa generate-samples --out-dir samples

# 3. Run QA analysis and generate HTML + JSON reports
ardupilot-qa analyze samples/healthy_ugv_run.bin --html reports/healthy.html --json reports/healthy.json
ardupilot-qa analyze samples/faulty_uav_run.bin --html reports/faulty.html --json reports/faulty.json
```

*(You can also run directly without installing via `PYTHONPATH=src python -m ardupilot_log_qa.cli ...`.)*

---

## Example Terminal Output

```text
========================================================================
ArduPilot Log QA Report | Overall: [FAIL]
Source  : samples/faulty_uav_run.bin
Duration: 29.5s | Records: 305 | Params: 2
------------------------------------------------------------------------
[FAIL] Battery & Power              | Critical voltage drop: 9.75V (threshold 10.50V), sag 2.65V.
[FAIL] IMU Vibration & Clipping     | Excessive vibration (68.5 m/s^2) or IMU clipping (+30 clips).
[FAIL] RC Link Stability            | RC link anomaly: 2 low-PWM frames (<900), max gap 0.50s.
[FAIL] EKF / State Estimator        | EKF innovation spike: peak variance 1.25 (>= 1.00).
[FAIL] GPS Fix & Accuracy           | GPS degradation: 1 frames without 3D fix, min sats 4.
[FAIL] System Errors & Alerts       | Detected 1 ERR records and 1 critical MSG entries.
========================================================================
```

---

## Custom Thresholds (`--config`)

Pass a JSON file to override default thresholds:

```json
{
  "min_battery_volt": 21.0,
  "warn_battery_volt": 22.2,
  "fail_vibe_ms2": 45.0,
  "min_gps_sats": 8
}
```

```bash
ardupilot-qa analyze flight.bin --config custom_6s_uav.json --strict
```

---

## Running Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```
