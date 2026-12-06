"""Command-line interface. Inputs are read only; reports are separate files."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import tempfile

from . import __version__
from .core import ScanError, scan_file
from .reports import build_report, render_html, render_json, render_text

XML_EXTENSIONS = {".rbxlx", ".rbxmx"}


def _collect_inputs(arguments: list[str]) -> tuple[list[Path], list[dict[str, str]]]:
    paths: list[Path] = []
    errors: list[dict[str, str]] = []
    seen: set[Path] = set()
    for argument in arguments:
        candidate = Path(argument)
        try:
            if candidate.is_dir():
                found = sorted(
                    (p for p in candidate.rglob("*") if p.is_file() and p.suffix.lower() in XML_EXTENSIONS),
                    key=lambda p: p.as_posix(),
                )
                if not found:
                    errors.append({"path": str(candidate), "message": "No .rbxlx or .rbxmx files found in this directory."})
            else:
                found = [candidate]
            for path in found:
                resolved = path.resolve()
                if resolved not in seen:
                    paths.append(path)
                    seen.add(resolved)
        except (OSError, RuntimeError) as exc:
            errors.append({"path": str(candidate), "message": str(exc)})
    return paths, errors


def _protect_input_files(output: Path, inputs: list[Path]) -> None:
    target = output.resolve()
    for source in inputs:
        if target == source.resolve():
            raise ValueError("The report output must not overwrite an input file. Choose a separate report path.")
        if output.exists() and source.exists() and os.path.samefile(output, source):
            raise ValueError("The report output points to an input file. Choose a separate report path.")


def _write_report(path: Path, content: str) -> None:
    """Replace a report atomically, retaining no half-written output on failure."""
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, prefix=".rbx-report-", delete=False
        ) as handle:
            temporary = handle.name
            handle.write(content)
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def _write_stdout_report(content: str) -> None:
    """Use UTF-8 for report bytes, independent of the terminal's text encoding."""
    output = sys.stdout
    binary_output = getattr(output, "buffer", None)
    if binary_output is None:
        # Embedded callers may redirect stdout to StringIO or another text stream.
        output.write(content)
        output.flush()
        return
    # Flush any existing text before bypassing its locale-dependent encoder.
    # Do not reconfigure a global stream owned by an embedding application.
    output.flush()
    binary_output.write(content.encode("utf-8"))
    binary_output.flush()


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rbx-asset-check",
        description="Inspect stored asset references in Roblox XML exports, entirely offline.",
        epilog="Exit codes: 0 = completed, 1 = selected finding threshold reached, 2 = input/output error.",
    )
    parser.add_argument("inputs", nargs="+", metavar="INPUT", help=".rbxlx/.rbxmx file or directory (searched recursively)")
    parser.add_argument("--format", choices=("text", "json", "html"), default="text", help="report format (default: text)")
    parser.add_argument("--output", "-o", type=Path, metavar="FILE", help="write a UTF-8 report instead of printing it")
    parser.add_argument(
        "--fail-on", choices=("never", "warning", "error"), default="never",
        help="return exit code 1 for warnings/errors or errors only (default: never)",
    )
    parser.add_argument("--version", action="version", version=f"RbxAssetCheck {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    inputs, errors = _collect_inputs(args.inputs)
    if args.output is not None:
        try:
            _protect_input_files(args.output, inputs)
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"RbxAssetCheck: {exc}", file=sys.stderr)
            return 2

    results = []
    for path in inputs:
        try:
            results.append(scan_file(path))
        except (ScanError, OSError) as exc:
            errors.append({"path": str(path), "message": str(exc)})

    report = build_report(results, errors)
    formatter = {"text": render_text, "json": render_json, "html": render_html}[args.format]
    content = formatter(report)
    try:
        if args.output is not None:
            _write_report(args.output, content)
            print(f"Report saved to {args.output}", file=sys.stderr)
        else:
            _write_stdout_report(content)
    except (OSError, UnicodeError) as exc:
        print(f"RbxAssetCheck: Could not write report: {exc}", file=sys.stderr)
        return 2

    if errors:
        return 2
    summary = report["summary"]
    if args.fail_on == "error" and summary["errors"]:
        return 1
    if args.fail_on == "warning" and (summary["errors"] or summary["warnings"]):
        return 1
    return 0
