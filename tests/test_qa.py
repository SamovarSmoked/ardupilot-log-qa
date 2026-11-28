"""Unit and integration tests for ardupilot_log_qa."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ardupilot_log_qa.checks import run_qa_checks
from ardupilot_log_qa.cli import main as cli_main
from ardupilot_log_qa.models import CheckStatus
from ardupilot_log_qa.parser import parse_log
from ardupilot_log_qa.sample_gen import generate_sample_bin


class TestArduPilotLogQA(unittest.TestCase):
    def test_healthy_bin_passes_all_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bin_path = Path(tmp) / "healthy.bin"
            generate_sample_bin(bin_path, faulty=False)

            log = parse_log(bin_path)
            self.assertGreater(log.total_records, 250)
            self.assertIn("BATT_LOW_VOLT", log.params)

            report = run_qa_checks(log)
            self.assertEqual(report.overall_status, CheckStatus.PASS)
            self.assertTrue(all(c.status == CheckStatus.PASS for c in report.checks))

    def test_faulty_bin_detects_all_anomalies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bin_path = Path(tmp) / "faulty.bin"
            generate_sample_bin(bin_path, faulty=True)

            log = parse_log(bin_path)
            report = run_qa_checks(log)

            self.assertEqual(report.overall_status, CheckStatus.FAIL)
            failed_names = {c.name for c in report.checks if c.status == CheckStatus.FAIL}
            self.assertEqual(
                failed_names,
                {
                    "Battery & Power",
                    "IMU Vibration & Clipping",
                    "RC Link Stability",
                    "EKF / State Estimator",
                    "GPS Fix & Accuracy",
                    "System Errors & Alerts",
                },
            )

    def test_text_log_parsing(self) -> None:
        ascii_log = "\n".join(
            [
                "FMT, 128, 89, FMT, BBnNZ, Type,Length,Name,Format,Columns",
                "FMT, 130, 19, BAT, Qff, TimeUS,Volt,Curr",
                "FMT, 131, 29, VIBE, QfffHHH, TimeUS,VibeX,VibeY,VibeZ,Clip0,Clip1,Clip2",
                "BAT, 1000000, 12.2, 10.5",
                "BAT, 2000000, 12.0, 11.2",
                "VIBE, 1000000, 10.0, 12.0, 14.0, 0, 0, 0",
                "VIBE, 2000000, 11.0, 13.0, 15.0, 0, 0, 0",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "sample.log"
            log_path.write_text(ascii_log, encoding="utf-8")

            log = parse_log(log_path)
            report = run_qa_checks(log)
            self.assertEqual(report.overall_status, CheckStatus.PASS)
            statuses = {c.name: c.status for c in report.checks}
            self.assertEqual(statuses["Battery & Power"], CheckStatus.PASS)
            self.assertEqual(statuses["IMU Vibration & Clipping"], CheckStatus.PASS)
            self.assertEqual(statuses["RC Link Stability"], CheckStatus.SKIP)

    def test_cli_generates_html_and_json_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            samples_dir = tmp_dir / "samples"
            rc_gen = cli_main(["generate-samples", "--out-dir", str(samples_dir)])
            self.assertEqual(rc_gen, 0)

            html_ok = tmp_dir / "ok.html"
            json_ok = tmp_dir / "ok.json"
            rc_ok = cli_main(
                [
                    "analyze",
                    str(samples_dir / "healthy_ugv_run.bin"),
                    "--html",
                    str(html_ok),
                    "--json",
                    str(json_ok),
                ]
            )
            self.assertEqual(rc_ok, 0)
            self.assertTrue(html_ok.exists())
            self.assertIn("<svg", html_ok.read_text(encoding="utf-8"))
            parsed_json = json.loads(json_ok.read_text(encoding="utf-8"))
            self.assertEqual(parsed_json["overall_status"], "PASS")

            rc_fail = cli_main(["analyze", str(samples_dir / "faulty_uav_run.bin")])
            self.assertEqual(rc_fail, 1)


if __name__ == "__main__":
    unittest.main()
