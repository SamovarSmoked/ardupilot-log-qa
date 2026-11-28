"""Terminal, JSON, and self-contained HTML report generators."""

from __future__ import annotations

import html
import json
from pathlib import Path

from .models import CheckStatus, LogData, QAReport

STATUS_BADGE_COLORS = {
    CheckStatus.PASS: ("#10b981", "#064e3b"),
    CheckStatus.WARN: ("#f59e0b", "#78350f"),
    CheckStatus.FAIL: ("#ef4444", "#7f1d1d"),
    CheckStatus.SKIP: ("#94a3b8", "#334155"),
}


def format_terminal_report(report: QAReport) -> str:
    """Format a readable plain-text QA summary for terminal output."""
    lines = [
        "=" * 72,
        f"ArduPilot Log QA Report | Overall: [{report.overall_status.value}]",
        f"Source  : {report.source_path}",
        f"Duration: {report.duration_sec:.1f}s | Records: {report.total_records} | Params: {report.params_count}",
        "-" * 72,
    ]
    for chk in report.checks:
        lines.append(f"[{chk.status.value:4}] {chk.name:<28} | {chk.summary}")
    lines.append("=" * 72)
    return "\n".join(lines)


def write_json_report(report: QAReport, output_path: str | Path) -> Path:
    """Write QA report as formatted JSON."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    return out


def _svg_line_chart(
    title: str,
    series_list: list[tuple[str, str, list[tuple[float, float]]]],
    y_label: str,
) -> str:
    """Render a lightweight, dependency-free inline SVG time-series chart."""
    width, height = 640, 210
    pad_l, pad_r, pad_t, pad_b = 52, 20, 30, 32
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    all_pts = [pt for _, _, pts in series_list for pt in pts]
    if len(all_pts) < 2:
        return (
            f'<div class="card"><h3>{html.escape(title)}</h3>'
            '<p class="muted">Insufficient telemetry samples to plot.</p></div>'
        )

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    if max_x == min_x:
        max_x += 1.0
    if max_y == min_y:
        min_y -= 0.5
        max_y += 0.5
    y_pad = (max_y - min_y) * 0.1
    min_y -= y_pad
    max_y += y_pad

    def map_x(x: float) -> float:
        return pad_l + ((x - min_x) / (max_x - min_x)) * plot_w

    def map_y(y: float) -> float:
        return pad_t + plot_h - ((y - min_y) / (max_y - min_y)) * plot_h

    polylines: list[str] = []
    legend_items: list[str] = []
    for label, color, pts in series_list:
        if not pts:
            continue
        # Downsample very large logs to keep SVG crisp and fast
        step = max(1, len(pts) // 250)
        sampled = pts[::step]
        coords = " ".join(f"{map_x(x):.1f},{map_y(y):.1f}" for x, y in sampled)
        polylines.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{coords}" />'
        )
        legend_items.append(
            f'<span class="legend-item"><i style="background:{color}"></i>{html.escape(label)}</span>'
        )

    mid_y = (min_y + max_y) / 2
    grid_lines = "\n".join(
        f'<line x1="{pad_l}" y1="{map_y(yv):.1f}" x2="{width - pad_r}" y2="{map_y(yv):.1f}" '
        f'stroke="#1e293b" stroke-dasharray="4 4" />'
        f'<text x="{pad_l - 8}" y="{map_y(yv) + 4:.1f}" text-anchor="end" fill="#94a3b8" font-size="11">{yv:.1f}</text>'
        for yv in (min_y, mid_y, max_y)
    )

    return f"""
    <div class="card">
      <div class="chart-header">
        <h3>{html.escape(title)} <span class="unit">({html.escape(y_label)})</span></h3>
        <div class="legend">{''.join(legend_items)}</div>
      </div>
      <svg viewBox="0 0 {width} {height}" class="chart-svg">
        {grid_lines}
        <line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{height - pad_b}" stroke="#475569" />
        <line x1="{pad_l}" y1="{height - pad_b}" x2="{width - pad_r}" y2="{height - pad_b}" stroke="#475569" />
        {''.join(polylines)}
        <text x="{pad_l}" y="{height - 8}" fill="#94a3b8" font-size="11">{min_x:.1f}s</text>
        <text x="{width - pad_r}" y="{height - 8}" text-anchor="end" fill="#94a3b8" font-size="11">{max_x:.1f}s</text>
      </svg>
    </div>
    """


def write_html_report(report: QAReport, log: LogData, output_path: str | Path) -> Path:
    """Generate a self-contained HTML QA report with inline SVG telemetry charts."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fg, bg = STATUS_BADGE_COLORS[report.overall_status]

    check_rows = []
    for chk in report.checks:
        c_fg, c_bg = STATUS_BADGE_COLORS[chk.status]
        check_rows.append(
            f"""
            <tr>
              <td><span class="badge" style="color:{c_fg};background:{c_bg};border:1px solid {c_fg}44">{chk.status.value}</span></td>
              <td><strong>{html.escape(chk.name)}</strong><div class="muted">{html.escape(chk.category)}</div></td>
              <td>{html.escape(chk.summary)}</td>
            </tr>
            """
        )

    bat_pts = [(r.get("t_sec", float(i)), r["volt"]) for i, r in enumerate(log.battery)]
    vx_pts = [(r.get("t_sec", float(i)), r["vibe_x"]) for i, r in enumerate(log.vibe)]
    vy_pts = [(r.get("t_sec", float(i)), r["vibe_y"]) for i, r in enumerate(log.vibe)]
    vz_pts = [(r.get("t_sec", float(i)), r["vibe_z"]) for i, r in enumerate(log.vibe)]
    ekf_sv = [(r.get("t_sec", float(i)), r["sv"]) for i, r in enumerate(log.ekf)]
    ekf_sp = [(r.get("t_sec", float(i)), r["sp"]) for i, r in enumerate(log.ekf)]

    charts_html = "".join(
        [
            _svg_line_chart("Battery Voltage", [("Volt", "#38bdf8", bat_pts)], "V"),
            _svg_line_chart(
                "IMU Vibration",
                [("VibeX", "#f472b6", vx_pts), ("VibeY", "#a78bfa", vy_pts), ("VibeZ", "#34d399", vz_pts)],
                "m/s^2",
            ),
            _svg_line_chart(
                "EKF Innovation Variance",
                [("SV (Vel)", "#fbbf24", ekf_sv), ("SP (Pos)", "#f87171", ekf_sp)],
                "norm",
            ),
        ]
    )

    events_list = []
    for err in log.errors:
        events_list.append(
            f"<li><code>[ERR t={err.get('t_sec', 0):.1f}s]</code> Subsys={err['subsys']} ECode={err['ecode']}</li>"
        )
    for msg in log.messages[:25]:
        events_list.append(
            f"<li><code>[MSG t={msg.get('t_sec', 0) or 0:.1f}s]</code> {html.escape(msg['message'])}</li>"
        )
    events_html = (
        f"<ul class='event-list'>{''.join(events_list)}</ul>"
        if events_list
        else "<p class='muted'>No ERR or MSG entries recorded.</p>"
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>ArduPilot Log QA Report</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 28px; }}
  .container {{ max-width: 1120px; margin: 0 auto; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 24px; flex-wrap: wrap; }}
  h1 {{ margin: 0; font-size: 24px; }}
  .muted {{ color: #94a3b8; font-size: 13px; }}
  .badge {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 13px; letter-spacing: 0.4px; }}
  .overall {{ font-size: 16px; padding: 8px 18px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 24px; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 16px 18px; margin-bottom: 18px; }}
  .kpi-val {{ font-size: 24px; font-weight: 700; margin-top: 4px; color: #f8fafc; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ text-align: left; padding: 12px 10px; border-bottom: 1px solid #334155; vertical-align: top; }}
  th {{ color: #94a3b8; font-size: 12px; text-transform: uppercase; letter-spacing: 0.6px; }}
  .charts-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; }}
  .chart-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; flex-wrap: wrap; gap: 8px; }}
  .chart-header h3 {{ margin: 0; font-size: 16px; }}
  .unit {{ color: #94a3b8; font-weight: 400; font-size: 13px; }}
  .legend {{ display: flex; gap: 12px; font-size: 12px; color: #cbd5e1; }}
  .legend-item i {{ display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; }}
  .chart-svg {{ width: 100%; height: auto; display: block; }}
  .event-list {{ margin: 0; padding-left: 18px; line-height: 1.7; font-size: 13px; }}
  code {{ background: #0f172a; padding: 2px 6px; border-radius: 4px; color: #38bdf8; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div>
      <h1>ArduPilot Log QA Report</h1>
      <div class="muted">{html.escape(report.source_path)}</div>
    </div>
    <span class="badge overall" style="color:{fg};background:{bg};border:1px solid {fg}66">OVERALL: {report.overall_status.value}</span>
  </div>

  <div class="kpi-grid">
    <div class="card"><div class="muted">Duration</div><div class="kpi-val">{report.duration_sec:.1f} s</div></div>
    <div class="card"><div class="muted">Telemetry Records</div><div class="kpi-val">{report.total_records}</div></div>
    <div class="card"><div class="muted">Parameters</div><div class="kpi-val">{report.params_count}</div></div>
    <div class="card"><div class="muted">ERR Records</div><div class="kpi-val">{report.errors_count}</div></div>
  </div>

  <div class="card">
    <h2 style="margin-top:0;font-size:18px;">QA Checklist</h2>
    <table>
      <thead><tr><th style="width:90px;">Status</th><th style="width:240px;">Check</th><th>Result Summary</th></tr></thead>
      <tbody>{''.join(check_rows)}</tbody>
    </table>
  </div>

  <div class="charts-grid">{charts_html}</div>

  <div class="card">
    <h2 style="margin-top:0;font-size:18px;">System Errors &amp; Messages</h2>
    {events_html}
  </div>
</div>
</body>
</html>
"""
    out.write_text(page, encoding="utf-8")
    return out
