"""Pure-Python parser for ArduPilot DataFlash (.bin and .log) files."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

from .models import LogData

BIN_HEADER = b"\xa3\x95"
FMT_MSG_TYPE = 128
FMT_PAYLOAD_LEN = 86  # Total FMT packet is 89 bytes (3-byte header + 86-byte payload)

# Maps ArduPilot DataFlash format characters to (struct_fmt, scale_factor, is_string).
DATAFLASH_TYPES: dict[str, tuple[str, float, bool]] = {
    "b": ("b", 1.0, False),
    "B": ("B", 1.0, False),
    "h": ("h", 1.0, False),
    "H": ("H", 1.0, False),
    "i": ("i", 1.0, False),
    "I": ("I", 1.0, False),
    "f": ("f", 1.0, False),
    "d": ("d", 1.0, False),
    "n": ("4s", 1.0, True),
    "N": ("16s", 1.0, True),
    "Z": ("64s", 1.0, True),
    "c": ("h", 0.01, False),
    "C": ("H", 0.01, False),
    "e": ("i", 0.01, False),
    "E": ("I", 0.01, False),
    "L": ("i", 1e-7, False),
    "M": ("B", 1.0, False),
    "q": ("q", 1.0, False),
    "Q": ("Q", 1.0, False),
}


def _decode_cstr(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("ascii", errors="replace").strip()


def _build_struct(fmt_str: str) -> tuple[struct.Struct, list[tuple[float, bool]]]:
    parts: list[str] = ["<"]
    meta: list[tuple[float, bool]] = []
    for ch in fmt_str:
        if ch == "a":
            parts.append("32h")
            meta.append((1.0, False))
        elif ch in DATAFLASH_TYPES:
            s_fmt, scale, is_str = DATAFLASH_TYPES[ch]
            parts.append(s_fmt)
            meta.append((scale, is_str))
        else:
            raise ValueError(f"Unsupported DataFlash format char: {ch!r}")
    return struct.Struct("".join(parts)), meta


def _record_message(log: LogData, name: str, row: dict[str, Any]) -> None:
    """Route normalized DataFlash message into LogData collections."""
    log.total_records += 1

    time_us = row.get("TimeUS")
    t_sec = float(time_us) / 1_000_000.0 if isinstance(time_us, (int, float)) else None

    if name == "PARM":
        param_name = str(row.get("Name", "")).strip()
        val = row.get("Value")
        if param_name and isinstance(val, (int, float)):
            log.params[param_name] = float(val)
    elif name in ("BAT", "CURR"):
        volt = row.get("Volt")
        curr = row.get("Curr", 0.0)
        if volt is not None:
            entry: dict[str, float] = {"volt": float(volt), "curr": float(curr or 0.0)}
            if t_sec is not None:
                entry["t_sec"] = t_sec
            log.battery.append(entry)
    elif name == "VIBE":
        entry = {
            "vibe_x": float(row.get("VibeX", 0.0)),
            "vibe_y": float(row.get("VibeY", 0.0)),
            "vibe_z": float(row.get("VibeZ", 0.0)),
            "clip0": float(row.get("Clip0", 0)),
            "clip1": float(row.get("Clip1", 0)),
            "clip2": float(row.get("Clip2", 0)),
        }
        if t_sec is not None:
            entry["t_sec"] = t_sec
        log.vibe.append(entry)
    elif name == "RCIN":
        channels = [
            float(row.get("C1", 0)),
            float(row.get("C2", 0)),
            float(row.get("C3", 0)),
            float(row.get("C4", 0)),
        ]
        entry = {
            "c1": channels[0],
            "c2": channels[1],
            "c3": channels[2],
            "c4": channels[3],
        }
        if t_sec is not None:
            entry["t_sec"] = t_sec
        log.rcin.append(entry)
    elif name in ("EKF4", "XKF4"):
        entry = {
            "sv": float(row.get("SV", 0.0)),
            "sp": float(row.get("SP", 0.0)),
            "sh": float(row.get("SH", 0.0)),
            "sm": float(row.get("SM", 0.0)),
            "ss": float(row.get("SS", 0)),
        }
        if t_sec is not None:
            entry["t_sec"] = t_sec
        log.ekf.append(entry)
    elif name == "GPS":
        entry = {
            "status": float(row.get("Status", 0)),
            "nsats": float(row.get("NSats", 0)),
            "hdop": float(row.get("HDop", 99.9)),
        }
        if t_sec is not None:
            entry["t_sec"] = t_sec
        log.gps.append(entry)
    elif name == "ERR":
        log.errors.append(
            {
                "t_sec": t_sec,
                "subsys": int(row.get("Subsys", 0)),
                "ecode": int(row.get("ECode", 0)),
            }
        )
    elif name == "MSG":
        log.messages.append(
            {
                "t_sec": t_sec,
                "message": str(row.get("Message", "")).strip(),
            }
        )
    elif name == "MODE":
        log.modes.append(
            {
                "t_sec": t_sec,
                "mode": row.get("Mode"),
                "reason": row.get("Rsn"),
            }
        )


def _normalize_timestamps(log: LogData) -> None:
    """Shift t_sec values so the log starts at t = 0.0s."""
    t_values: list[float] = []
    for series in (log.battery, log.vibe, log.rcin, log.ekf, log.gps):
        for row in series:
            if "t_sec" in row:
                t_values.append(row["t_sec"])
    for coll in (log.errors, log.messages, log.modes):
        for row in coll:
            if row.get("t_sec") is not None:
                t_values.append(float(row["t_sec"]))

    if not t_values:
        return
    t0 = min(t_values)
    for series in (log.battery, log.vibe, log.rcin, log.ekf, log.gps):
        for row in series:
            if "t_sec" in row:
                row["t_sec"] = round(row["t_sec"] - t0, 4)
    for coll in (log.errors, log.messages, log.modes):
        for row in coll:
            if row.get("t_sec") is not None:
                row["t_sec"] = round(float(row["t_sec"]) - t0, 4)


def parse_bin_log(path: Path) -> LogData:
    """Parse an ArduPilot DataFlash binary (.bin) log file."""
    data = path.read_bytes()
    log = LogData(source_path=str(path))
    compiled: dict[int, tuple[str, int, list[str], struct.Struct, list[tuple[float, bool]]]] = {}

    pos = 0
    n = len(data)
    while pos + 3 <= n:
        if data[pos : pos + 2] != BIN_HEADER:
            next_idx = data.find(BIN_HEADER, pos + 1)
            if next_idx == -1:
                break
            pos = next_idx
            continue

        msg_type = data[pos + 2]
        if msg_type == FMT_MSG_TYPE:
            if pos + 3 + FMT_PAYLOAD_LEN > n:
                break
            payload = data[pos + 3 : pos + 3 + FMT_PAYLOAD_LEN]
            defined_type, msg_len, raw_name, raw_fmt, raw_cols = struct.unpack("<BB4s16s64s", payload)
            name = _decode_cstr(raw_name)
            fmt_str = _decode_cstr(raw_fmt)
            cols = [c.strip() for c in _decode_cstr(raw_cols).split(",") if c.strip()]
            log.fmt_definitions[defined_type] = {
                "name": name,
                "length": msg_len,
                "format": fmt_str,
                "columns": cols,
            }
            if defined_type != FMT_MSG_TYPE and fmt_str:
                try:
                    st, meta = _build_struct(fmt_str)
                    compiled[defined_type] = (name, msg_len, cols, st, meta)
                except ValueError:
                    pass
            pos += 3 + FMT_PAYLOAD_LEN
            continue

        defn = compiled.get(msg_type)
        if defn is None:
            pos += 1
            continue

        name, msg_len, cols, st, meta = defn
        if pos + msg_len > n:
            break
        payload = data[pos + 3 : pos + 3 + st.size]
        if len(payload) < st.size:
            break

        unpacked = st.unpack(payload)
        row: dict[str, Any] = {}
        idx = 0
        for col_idx, col_name in enumerate(cols):
            if col_idx >= len(meta):
                break
            scale, is_str = meta[col_idx]
            if idx >= len(unpacked):
                break
            raw_val = unpacked[idx]
            idx += 1
            if is_str and isinstance(raw_val, bytes):
                row[col_name] = _decode_cstr(raw_val)
            elif isinstance(raw_val, (int, float)):
                row[col_name] = raw_val * scale if scale != 1.0 else raw_val
            else:
                row[col_name] = raw_val

        _record_message(log, name, row)
        pos += msg_len

    _normalize_timestamps(log)
    return log


def parse_text_log(path: Path) -> LogData:
    """Parse an ArduPilot DataFlash ASCII (.log) file."""
    log = LogData(source_path=str(path))
    fmt_by_name: dict[str, list[str]] = {}

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split(",")]
            msg_name = parts[0]

            if msg_name == "FMT" and len(parts) >= 6:
                try:
                    msg_type = int(parts[1])
                    msg_len = int(parts[2])
                except ValueError:
                    continue
                name = parts[3]
                fmt_str = parts[4]
                cols = [c for c in parts[5:] if c]
                fmt_by_name[name] = cols
                log.fmt_definitions[msg_type] = {
                    "name": name,
                    "length": msg_len,
                    "format": fmt_str,
                    "columns": cols,
                }
                continue

            cols = fmt_by_name.get(msg_name)
            if not cols:
                continue

            values = parts[1:]
            row: dict[str, Any] = {}
            for col_name, raw_val in zip(cols, values):
                try:
                    if "." in raw_val or "e" in raw_val.lower():
                        row[col_name] = float(raw_val)
                    else:
                        row[col_name] = int(raw_val)
                except ValueError:
                    row[col_name] = raw_val

            _record_message(log, msg_name, row)

    _normalize_timestamps(log)
    return log


def parse_log(path: str | Path) -> LogData:
    """Auto-detect and parse an ArduPilot .bin or .log file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Log file not found: {p}")

    with p.open("rb") as fh:
        head = fh.read(2)

    if head == BIN_HEADER or p.suffix.lower() == ".bin":
        return parse_bin_log(p)
    return parse_text_log(p)
