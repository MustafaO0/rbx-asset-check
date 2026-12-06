"""End-to-end tests exercise report integrity and safe failure behavior."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from xml.sax.saxutils import escape


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEMO = PROJECT_ROOT / "examples" / "demo.rbxlx"
CLEAN = PROJECT_ROOT / "examples" / "clean.rbxmx"


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def run_cli(self, *args: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "rbx_asset_check", *(str(arg) for arg in args)],
            cwd=PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", timeout=20,
        )

    def test_demo_json_is_parseable_with_precise_inventory(self) -> None:
        completed = self.run_cli(DEMO, "--format", "json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["summary"]["files"], 1)
        self.assertEqual(report["summary"]["instances"], 10)
        self.assertEqual(report["summary"]["references"], 8)
        self.assertEqual(report["summary"]["unique_asset_ids"], 2)
        self.assertEqual(report["summary"]["errors"], 1)
        self.assertEqual(report["errors"], [])
        shared = next(asset for asset in report["assets"] if asset["asset_id"] == "987654321")
        self.assertEqual(len(shared["uses"]), 2)

    def test_failure_thresholds_change_exit_code_without_losing_report(self) -> None:
        cases = ((DEMO, "never", 0), (DEMO, "error", 1),
                 (CLEAN, "warning", 0))
        for path, threshold, expected in cases:
            with self.subTest(threshold=threshold, path=path.name):
                completed = self.run_cli(path, "--format", "json", "--fail-on", threshold)
                self.assertEqual(completed.returncode, expected, completed.stderr)
                self.assertEqual(json.loads(completed.stdout)["schema_version"], 1)

    def test_warning_only_scan_is_distinct_from_error_threshold(self) -> None:
        path = self.root / "warning.rbxmx"
        path.write_text(
            '<roblox version="4"><Item class="Sound"><Properties>'
            '<ContentId name="SoundId"><url>rbxtemp://preview.wav</url></ContentId>'
            '</Properties></Item></roblox>', encoding="utf-8",
        )
        self.assertEqual(self.run_cli(path, "--fail-on", "warning").returncode, 1)
        self.assertEqual(self.run_cli(path, "--fail-on", "error").returncode, 0)

    def test_mixed_input_failure_keeps_successful_scan_in_json(self) -> None:
        broken = self.root / "broken.rbxlx"
        broken.write_text("<roblox><Item>", encoding="utf-8")
        completed = self.run_cli(CLEAN, broken, "--format", "json")
        self.assertEqual(completed.returncode, 2)
        report = json.loads(completed.stdout)
        self.assertEqual(report["summary"]["files"], 1)
        self.assertEqual(len(report["files"]), 1)
        self.assertEqual(len(report["errors"]), 1)
        self.assertIn("broken.rbxlx", report["errors"][0]["path"])

    def test_directory_scan_recurses_and_skips_unrelated_files(self) -> None:
        nested = self.root / "nested"
        nested.mkdir()
        shutil.copyfile(CLEAN, nested / "example.rbxmx")
        (self.root / "notes.txt").write_text("not Roblox XML", encoding="utf-8")
        completed = self.run_cli(self.root, "--format", "json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["summary"]["files"], 1)

    def test_reports_are_deterministic(self) -> None:
        first = self.run_cli(DEMO, "--format", "json")
        second = self.run_cli(DEMO, "--format", "json")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)

    def test_report_stdout_is_utf8_under_legacy_windows_encoding(self) -> None:
        name = "爆発 · Größe"
        source = self.root / "unicode.rbxmx"
        source.write_text(
            '<roblox version="4"><Item class="Sound"><Properties>'
            f'<string name="Name">{escape(name)}</string>'
            '<ContentId name="SoundId"><url>rbxassetid://invalid</url></ContentId>'
            '</Properties></Item></roblox>', encoding="utf-8",
        )
        environment = os.environ.copy()
        environment["PYTHONIOENCODING"] = "cp1252"
        for report_format in ("json", "html", "text"):
            with self.subTest(format=report_format):
                completed = subprocess.run(
                    [sys.executable, "-m", "rbx_asset_check", str(source),
                     "--format", report_format],
                    cwd=PROJECT_ROOT, env=environment, capture_output=True, timeout=20,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIn(name.encode("utf-8"), completed.stdout)
                decoded = completed.stdout.decode("utf-8")
                if report_format == "json":
                    reference = json.loads(decoded)["files"][0]["references"][0]
                    self.assertEqual(reference["instance_path"], name)
                elif report_format == "html":
                    self.assertIn('<meta charset="utf-8">', decoded)
                    self.assertIn(name, decoded)

    def test_main_supports_embedded_stringio_stdout(self) -> None:
        from rbx_asset_check.cli import main

        captured = StringIO()
        with redirect_stdout(captured):
            result = main([str(DEMO), "--format", "json"])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(captured.getvalue())["summary"]["references"], 8)

    def test_html_report_escapes_names_and_asset_values(self) -> None:
        hostile_name = '<script>alert("asset-name")</script>'
        hostile_value = 'https://example.test/<img src=x onerror=alert(1)>'
        source = self.root / "hostile.rbxmx"
        source.write_text(
            '<roblox version="4"><Item class="Decal"><Properties>'
            f'<string name="Name">{escape(hostile_name)}</string>'
            f'<ContentId name="Texture"><url>{escape(hostile_value)}</url></ContentId>'
            '</Properties></Item></roblox>', encoding="utf-8",
        )
        completed = self.run_cli(source, "--format", "html")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertNotIn(hostile_name, completed.stdout)
        self.assertNotIn("<img src=x onerror=", completed.stdout)
        self.assertIn("&lt;script&gt;", completed.stdout)
        self.assertIn("&lt;img", completed.stdout)

    def test_html_keeps_template_words_in_source_data_as_literal_text(self) -> None:
        source = self.root / "template-words.rbxmx"
        source.write_text(
            '<roblox version="4"><Item class="Sound"><Properties>'
            '<string name="Name">FILE_LIST</string>'
            '<ContentId name="SoundId"><url>REFERENCE_ROWS</url></ContentId>'
            '</Properties></Item></roblox>', encoding="utf-8",
        )
        completed = self.run_cli(source, "--format", "html")
        self.assertEqual(completed.returncode, 0, completed.stderr)

        class TextCollector(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.text: list[str] = []

            def handle_data(self, data: str) -> None:
                self.text.append(data)

        parsed = TextCollector()
        parsed.feed(completed.stdout)
        self.assertIn("FILE_LIST", parsed.text)
        self.assertIn("REFERENCE_ROWS", parsed.text)

    def test_explicit_output_creates_valid_report(self) -> None:
        output = self.root / "report.json"
        completed = self.run_cli(CLEAN, "--format", "json", "--output", output)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["files"], 1)

    def test_output_must_not_overwrite_scanned_source(self) -> None:
        source = self.root / "source.rbxmx"
        shutil.copyfile(CLEAN, source)
        before = source.read_bytes()
        completed = self.run_cli(source, "--format", "json", "--output", source)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(source.read_bytes(), before)

    def test_output_must_not_overwrite_source_through_hardlink(self) -> None:
        source = self.root / "source.rbxmx"
        target = self.root / "report.json"
        shutil.copyfile(CLEAN, source)
        try:
            os.link(source, target)
        except (OSError, NotImplementedError):
            self.skipTest("This filesystem does not support hardlinks")
        before = source.read_bytes()
        completed = self.run_cli(source, "--format", "json", "--output", target)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(source.read_bytes(), before)

    def test_output_must_not_overwrite_source_through_symlink(self) -> None:
        source = self.root / "source.rbxmx"
        target = self.root / "report.json"
        shutil.copyfile(CLEAN, source)
        try:
            target.symlink_to(source)
        except (OSError, NotImplementedError):
            self.skipTest("This filesystem does not support symlinks")
        before = source.read_bytes()
        completed = self.run_cli(source, "--format", "json", "--output", target)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
