"""Synthetic ArduPilot DataFlash (.bin) sample generator for demos and tests."""

from __future__ import annotations

import math
import struct
from pathlib import Path

from .parser import BIN_HEADER, FMT_MSG_TYPE


def _pack_fmt(msg_type: int, msg_len: int, name: str, fmt: str, cols: str) -> bytes:
    payload = struct.pack(
        "<BB4s16s64s",
        msg_type,
        msg_len,
        name.encode("ascii")[:4].ljust(4, b"\x00"),
        fmt.encode("ascii")[:16].ljust(16, b"\x00"),
        cols.encode("ascii")[:64].ljust(64, b"\x00"),
    )
    return BIN_HEADER + bytes([FMT_MSG_TYPE]) + payload


def _pack_msg(msg_type: int, fmt_struct: str, *values: object) -> bytes:
    encoded: list[object] = []
    for v in values:
        if isinstance(v, str):
            encoded.append(v.encode("ascii"))
        else:
            encoded.append(v)
    return BIN_HEADER + bytes([msg_type]) + struct.pack("<" + fmt_struct, *encoded)


def generate_sample_bin(output_path: str | Path, faulty: bool = False) -> Path:
    """Write a valid ArduPilot DataFlash .bin file (healthy or faulty scenario)."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    chunks: list[bytes] = [
        _pack_fmt(128, 89, "FMT", "BBnNZ", "Type,Length,Name,Format,Columns"),
        _pack_fmt(129, 31, "PARM", "QNf", "TimeUS,Name,Value"),
        _pack_fmt(130, 19, "BAT", "Qff", "TimeUS,Volt,Curr"),
        _pack_fmt(131, 29, "VIBE", "QfffHHH", "TimeUS,VibeX,VibeY,VibeZ,Clip0,Clip1,Clip2"),
        _pack_fmt(132, 19, "RCIN", "QHHHH", "TimeUS,C1,C2,C3,C4"),
        _pack_fmt(133, 29, "EKF4", "QffffH", "TimeUS,SV,SP,SH,SM,SS"),
        _pack_fmt(134, 17, "GPS", "QBBf", "TimeUS,Status,NSats,HDop"),
        _pack_fmt(135, 13, "ERR", "QBB", "TimeUS,Subsys,ECode"),
        _pack_fmt(136, 75, "MSG", "QZ", "TimeUS,Message"),
    ]

    # Parameters
    chunks.append(_pack_msg(129, "Q16sf", 100_000, "BATT_LOW_VOLT".ljust(16, "\x00"), 11.1))
    chunks.append(_pack_msg(129, "Q16sf", 100_100, "BATT_CRT_VOLT".ljust(16, "\x00"), 10.5))

    chunks.append(
        _pack_msg(136, "Q64s", 200_000, "ArduRover V4.5.1 (UGV QA Test)".ljust(64, "\x00"))
    )

    steps = 60
    for i in range(steps):
        t_us = (i + 1) * 500_000  # 0.5s steps -> 30s run
        # Battery
        if faulty and 35 <= i <= 42:
            volt = 10.1 - 0.05 * (i - 35)
            curr = 42.0
        else:
            volt = 12.4 - 0.015 * i + 0.05 * math.sin(i * 0.3)
            curr = 12.0 + 3.0 * math.sin(i * 0.2)
        chunks.append(_pack_msg(130, "Qff", t_us, volt, curr))

        # Vibration
        if faulty and 20 <= i <= 30:
            vx, vy, vz = 52.0, 68.5, 41.0
            clip0 = (i - 19) * 3
        else:
            vx = 8.0 + 2.0 * math.sin(i * 0.4)
            vy = 9.5 + 1.5 * math.cos(i * 0.3)
            vz = 11.0 + 2.0 * math.sin(i * 0.5)
            clip0 = 0
        chunks.append(_pack_msg(131, "QfffHHH", t_us, vx, vy, vz, clip0, 0, 0))

        # RCIN
        if faulty and i in (25, 26):
            c1, c2, c3, c4 = 0, 0, 0, 0
        else:
            c1, c2, c3, c4 = 1500, 1500, 1100 + i * 5, 1500
        chunks.append(_pack_msg(132, "QHHHH", t_us, c1, c2, c3, c4))

        # EKF4
        if faulty and 22 <= i <= 28:
            sv, sp, sh, sm, ss = 1.25, 0.95, 0.4, 0.2, 1
        else:
            sv, sp, sh, sm, ss = 0.14, 0.11, 0.08, 0.05, 0
        chunks.append(_pack_msg(133, "QffffH", t_us, sv, sp, sh, sm, ss))

        # GPS
        if faulty and i == 40:
            chunks.append(_pack_msg(134, "QBBf", t_us, 1, 4, 3.8))
        else:
            chunks.append(_pack_msg(134, "QBBf", t_us, 3, 14, 0.9))

    if faulty:
        chunks.append(_pack_msg(135, "QBB", 13_000_000, 10, 2))  # RC Failsafe ERR
        chunks.append(
            _pack_msg(136, "Q64s", 13_100_000, "Failsafe: Radio link lost".ljust(64, "\x00"))
        )

    out.write_bytes(b"".join(chunks))
    return out
