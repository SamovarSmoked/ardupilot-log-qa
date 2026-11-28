"""Data models for ArduPilot log parsing and QA reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CheckStatus(str, Enum):
    """Outcome status for an individual QA check."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIP = "SKIP"


@dataclass(frozen=True)
class QAConfig:
    """Configurable thresholds for hardware & flight/drive QA checks."""

    min_battery_volt: float = 10.5
    warn_battery_volt: float = 11.1
    max_voltage_sag: float = 2.5
    warn_vibe_ms2: float = 30.0
    fail_vibe_ms2: float = 60.0
    max_imu_clip_delta: int = 0
    rc_min_pwm: int = 900
    rc_max_gap_sec: float = 1.5
    warn_ekf_variance: float = 0.5
    fail_ekf_variance: float = 1.0
    min_gps_sats: int = 6
    max_gps_hdop: float = 2.5


@dataclass
class LogData:
    """Normalized telemetry and event records extracted from a DataFlash log."""

    source_path: str
    fmt_definitions: dict[int, dict[str, Any]] = field(default_factory=dict)
    params: dict[str, float] = field(default_factory=dict)
    battery: list[dict[str, float]] = field(default_factory=list)
    vibe: list[dict[str, float]] = field(default_factory=list)
    rcin: list[dict[str, float]] = field(default_factory=list)
    ekf: list[dict[str, float]] = field(default_factory=list)
    gps: list[dict[str, float]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    modes: list[dict[str, Any]] = field(default_factory=list)
    total_records: int = 0

    @property
    def duration_sec(self) -> float:
        """Approximate log duration in seconds based on TimeUS timestamps."""
        timestamps: list[float] = []
        for series in (self.battery, self.vibe, self.rcin, self.ekf, self.gps):
            for row in series:
                t = row.get("t_sec")
                if t is not None:
                    timestamps.append(t)
        if len(timestamps) < 2:
            return 0.0
        return max(0.0, max(timestamps) - min(timestamps))


@dataclass(frozen=True)
class CheckResult:
    """Result of a single QA check."""

    name: str
    category: str
    status: CheckStatus
    summary: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class QAReport:
    """Aggregated QA report for a single log file."""

    source_path: str
    duration_sec: float
    total_records: int
    overall_status: CheckStatus
    checks: list[CheckResult]
    params_count: int
    errors_count: int
    messages_count: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize report to a JSON-friendly dictionary."""
        return {
            "source_path": self.source_path,
            "duration_sec": round(self.duration_sec, 2),
            "total_records": self.total_records,
            "overall_status": self.overall_status.value,
            "params_count": self.params_count,
            "errors_count": self.errors_count,
            "messages_count": self.messages_count,
            "checks": [
                {
                    "name": c.name,
                    "category": c.category,
                    "status": c.status.value,
                    "summary": c.summary,
                    "details": c.details,
                }
                for c in self.checks
            ],
        }
