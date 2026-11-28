"""QA checklist checks for ArduPilot DataFlash telemetry logs."""

from __future__ import annotations

from .models import CheckResult, CheckStatus, LogData, QAConfig, QAReport

CRITICAL_MSG_KEYWORDS = ("failsafe", "crash", "prearm", "error", "bad ", "ekf", "unhealthy")


def check_battery_voltage(log: LogData, cfg: QAConfig) -> CheckResult:
    """Verify minimum battery voltage and voltage sag across the run."""
    if not log.battery:
        return CheckResult(
            name="Battery & Power",
            category="Power",
            status=CheckStatus.SKIP,
            summary="No BAT/CURR telemetry records found.",
        )

    volts = [row["volt"] for row in log.battery]
    currs = [row["curr"] for row in log.battery]
    min_v = min(volts)
    max_v = max(volts)
    sag = max_v - min_v
    max_c = max(currs)

    fail_thresh = log.params.get("BATT_CRT_VOLT", cfg.min_battery_volt)
    warn_thresh = log.params.get("BATT_LOW_VOLT", cfg.warn_battery_volt)

    if min_v < fail_thresh:
        status = CheckStatus.FAIL
        summary = f"Critical voltage drop: {min_v:.2f}V (threshold {fail_thresh:.2f}V), sag {sag:.2f}V."
    elif min_v < warn_thresh or sag > cfg.max_voltage_sag:
        status = CheckStatus.WARN
        summary = f"Low voltage or high sag: min {min_v:.2f}V, sag {sag:.2f}V (peak {max_c:.1f}A)."
    else:
        status = CheckStatus.PASS
        summary = f"Stable power: min {min_v:.2f}V, max {max_v:.2f}V, sag {sag:.2f}V, peak {max_c:.1f}A."

    return CheckResult(
        name="Battery & Power",
        category="Power",
        status=status,
        summary=summary,
        details={
            "min_volt": round(min_v, 3),
            "max_volt": round(max_v, 3),
            "sag_volt": round(sag, 3),
            "peak_curr_a": round(max_c, 2),
            "fail_threshold_v": round(fail_thresh, 2),
        },
    )


def check_imu_vibration(log: LogData, cfg: QAConfig) -> CheckResult:
    """Verify IMU vibration levels and accelerometer clipping counters."""
    if not log.vibe:
        return CheckResult(
            name="IMU Vibration & Clipping",
            category="Sensors",
            status=CheckStatus.SKIP,
            summary="No VIBE telemetry records found.",
        )

    max_x = max(r["vibe_x"] for r in log.vibe)
    max_y = max(r["vibe_y"] for r in log.vibe)
    max_z = max(r["vibe_z"] for r in log.vibe)
    peak_vibe = max(max_x, max_y, max_z)

    clip_delta = max(
        int(log.vibe[-1]["clip0"] - log.vibe[0]["clip0"]),
        int(log.vibe[-1]["clip1"] - log.vibe[0]["clip1"]),
        int(log.vibe[-1]["clip2"] - log.vibe[0]["clip2"]),
    )

    if peak_vibe > cfg.fail_vibe_ms2 or clip_delta > cfg.max_imu_clip_delta:
        status = CheckStatus.FAIL
        summary = f"Excessive vibration ({peak_vibe:.1f} m/s^2) or IMU clipping (+{clip_delta} clips)."
    elif peak_vibe > cfg.warn_vibe_ms2:
        status = CheckStatus.WARN
        summary = f"Elevated vibration: peak {peak_vibe:.1f} m/s^2 (warn > {cfg.warn_vibe_ms2:.0f})."
    else:
        status = CheckStatus.PASS
        summary = f"Healthy IMU vibration: peak {peak_vibe:.1f} m/s^2, 0 new clips."

    return CheckResult(
        name="IMU Vibration & Clipping",
        category="Sensors",
        status=status,
        summary=summary,
        details={
            "max_vibe_x": round(max_x, 2),
            "max_vibe_y": round(max_y, 2),
            "max_vibe_z": round(max_z, 2),
            "clip_delta": clip_delta,
        },
    )


def check_rc_link(log: LogData, cfg: QAConfig) -> CheckResult:
    """Detect RC input dropouts, invalid PWM values, or telemetry gaps."""
    if not log.rcin:
        return CheckResult(
            name="RC Link Stability",
            category="Control",
            status=CheckStatus.SKIP,
            summary="No RCIN telemetry records found.",
        )

    low_frames = 0
    max_gap = 0.0
    prev_t: float | None = None

    for row in log.rcin:
        if min(row["c1"], row["c2"], row["c3"], row["c4"]) < cfg.rc_min_pwm:
            low_frames += 1
        t = row.get("t_sec")
        if t is not None and prev_t is not None:
            max_gap = max(max_gap, t - prev_t)
        if t is not None:
            prev_t = t

    if low_frames > 0 or max_gap > cfg.rc_max_gap_sec:
        status = CheckStatus.FAIL
        summary = f"RC link anomaly: {low_frames} low-PWM frames (<{cfg.rc_min_pwm}), max gap {max_gap:.2f}s."
    else:
        status = CheckStatus.PASS
        summary = f"RC link continuous across {len(log.rcin)} frames (max gap {max_gap:.2f}s)."

    return CheckResult(
        name="RC Link Stability",
        category="Control",
        status=status,
        summary=summary,
        details={
            "frames": len(log.rcin),
            "low_pwm_frames": low_frames,
            "max_gap_sec": round(max_gap, 3),
        },
    )


def check_ekf_health(log: LogData, cfg: QAConfig) -> CheckResult:
    """Verify EKF innovation variances (SV, SP, SH, SM) stay within safe bounds."""
    if not log.ekf:
        return CheckResult(
            name="EKF / State Estimator",
            category="Navigation",
            status=CheckStatus.SKIP,
            summary="No EKF4/XKF4 telemetry records found.",
        )

    peak_var = max(max(r["sv"], r["sp"], r["sh"], r["sm"]) for r in log.ekf)

    if peak_var >= cfg.fail_ekf_variance:
        status = CheckStatus.FAIL
        summary = f"EKF innovation spike: peak variance {peak_var:.2f} (>= {cfg.fail_ekf_variance:.2f})."
    elif peak_var >= cfg.warn_ekf_variance:
        status = CheckStatus.WARN
        summary = f"Moderate EKF variance: peak {peak_var:.2f} (>= {cfg.warn_ekf_variance:.2f})."
    else:
        status = CheckStatus.PASS
        summary = f"EKF nominal: peak innovation variance {peak_var:.2f}."

    return CheckResult(
        name="EKF / State Estimator",
        category="Navigation",
        status=status,
        summary=summary,
        details={"peak_variance": round(peak_var, 3), "samples": len(log.ekf)},
    )


def check_gps_quality(log: LogData, cfg: QAConfig) -> CheckResult:
    """Verify GPS 3D fix, satellite count, and HDOP."""
    if not log.gps:
        return CheckResult(
            name="GPS Fix & Accuracy",
            category="Navigation",
            status=CheckStatus.SKIP,
            summary="No GPS telemetry records found.",
        )

    min_sats = int(min(r["nsats"] for r in log.gps))
    max_hdop = max(r["hdop"] for r in log.gps)
    no_fix = sum(1 for r in log.gps if r["status"] < 3)

    if no_fix > 0 or min_sats < cfg.min_gps_sats:
        status = CheckStatus.FAIL
        summary = f"GPS degradation: {no_fix} frames without 3D fix, min sats {min_sats}."
    elif max_hdop > cfg.max_gps_hdop:
        status = CheckStatus.WARN
        summary = f"High GPS HDOP: max {max_hdop:.2f} (min sats {min_sats})."
    else:
        status = CheckStatus.PASS
        summary = f"Solid 3D GPS fix: min {min_sats} sats, max HDOP {max_hdop:.2f}."

    return CheckResult(
        name="GPS Fix & Accuracy",
        category="Navigation",
        status=status,
        summary=summary,
        details={
            "min_sats": min_sats,
            "max_hdop": round(max_hdop, 2),
            "no_fix_frames": no_fix,
        },
    )


def check_system_errors(log: LogData, cfg: QAConfig) -> CheckResult:  # noqa: ARG001
    """Inspect ERR records and critical MSG log entries."""
    critical_msgs = [
        m["message"]
        for m in log.messages
        if any(kw in m["message"].lower() for kw in CRITICAL_MSG_KEYWORDS)
    ]

    if log.errors or critical_msgs:
        status = CheckStatus.FAIL
        summary = f"Detected {len(log.errors)} ERR records and {len(critical_msgs)} critical MSG entries."
    else:
        status = CheckStatus.PASS
        summary = f"No ERR records or critical MSG alerts ({len(log.messages)} info messages)."

    return CheckResult(
        name="System Errors & Alerts",
        category="System",
        status=status,
        summary=summary,
        details={
            "err_count": len(log.errors),
            "critical_messages": critical_msgs[:10],
        },
    )


def run_qa_checks(log: LogData, cfg: QAConfig | None = None) -> QAReport:
    """Execute the full QA checklist against parsed LogData."""
    config = cfg or QAConfig()
    checks = [
        check_battery_voltage(log, config),
        check_imu_vibration(log, config),
        check_rc_link(log, config),
        check_ekf_health(log, config),
        check_gps_quality(log, config),
        check_system_errors(log, config),
    ]

    statuses = {c.status for c in checks}
    if CheckStatus.FAIL in statuses:
        overall = CheckStatus.FAIL
    elif CheckStatus.WARN in statuses:
        overall = CheckStatus.WARN
    else:
        overall = CheckStatus.PASS

    return QAReport(
        source_path=log.source_path,
        duration_sec=log.duration_sec,
        total_records=log.total_records,
        overall_status=overall,
        checks=checks,
        params_count=len(log.params),
        errors_count=len(log.errors),
        messages_count=len(log.messages),
    )
