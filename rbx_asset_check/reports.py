"""Deterministic text, JSON and self-contained HTML reports."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
from html import escape
import json
import re

from . import __version__
from .core import ScanResult


def build_report(results: list[ScanResult], errors: list[dict[str, str]] | None = None) -> dict:
    files = [asdict(result) for result in results]
    severities = Counter(finding.severity for result in results for finding in result.findings)
    asset_uses: dict[str, list[dict[str, str]]] = defaultdict(list)
    for result in results:
        for reference in result.references:
            if reference.asset_id is not None:
                asset_uses[reference.asset_id].append({
                    "file": reference.file,
                    "instance_path": reference.instance_path,
                    "class_name": reference.class_name,
                    "property_name": reference.property_name,
                })
    return {
        "schema_version": 1,
        "tool": {"name": "RbxAssetCheck", "version": __version__},
        "summary": {
            "files": len(results),
            "instances": sum(result.instance_count for result in results),
            "references": sum(len(result.references) for result in results),
            "unique_asset_ids": len(asset_uses),
            "errors": severities["error"],
            "warnings": severities["warning"],
            "info": severities["info"],
        },
        "files": files,
        "errors": list(errors or []),
        "assets": [{"asset_id": asset_id, "uses": asset_uses[asset_id]} for asset_id in sorted(asset_uses, key=lambda value: (len(value), value))],
    }


def render_json(report: dict) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def _terminal(value: object) -> str:
    """Keep file-controlled newlines and terminal escape sequences inert."""
    text = str(value)
    return "".join(character if character.isprintable() else repr(character)[1:-1] for character in text)


def render_text(report: dict) -> str:
    summary = report["summary"]
    lines = [
        f"RbxAssetCheck {report['tool']['version']}",
        f"Scanned {summary['files']} file(s), {summary['instances']} instances, {summary['references']} references.",
        f"Unique asset IDs: {summary['unique_asset_ids']} | Errors: {summary['errors']} | Warnings: {summary['warnings']} | Info: {summary['info']}",
        "",
    ]
    for issue in report["errors"]:
        lines.append(f"[INPUT ERROR] {_terminal(issue['path'])}: {_terminal(issue['message'])}")
    for result in report["files"]:
        lines.append(_terminal(result["path"]))
        if not result["findings"]:
            lines.append("  No findings in stored asset references.")
        for finding in result["findings"]:
            lines.append(f"  [{finding['severity'].upper()}] {finding['code']}: {_terminal(finding['instance_path'])}.{_terminal(finding['property_name'])}")
            lines.append(f"    {_terminal(finding['message'])} Value: {_terminal(repr(finding['value']))}")
        lines.append("")
    if report["assets"]:
        lines.append("Asset inventory (reuse is normal):")
        for asset in report["assets"]:
            lines.append(f"  {asset['asset_id']}: {len(asset['uses'])} reference(s)")
        lines.append("")
    lines.append("Offline inspection only. Availability, moderation, ownership and permissions are not verified.")
    return "\n".join(lines) + "\n"


def _html(value: object) -> str:
    return escape(str(value), quote=True)


def _search_attribute(*values: object) -> str:
    return _html(" ".join(str(value) for value in values).lower())


def render_html(report: dict) -> str:
    summary = report["summary"]
    findings = [finding for result in report["files"] for finding in result["findings"]]
    references = [reference for result in report["files"] for reference in result["references"]]
    severity_rank = {"error": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda finding: severity_rank.get(finding["severity"], 3))
    finding_rows = []
    for finding in findings:
        severity = finding["severity"]
        search = _search_attribute(finding["file"], finding["instance_path"], finding["property_name"], finding["value"], finding["code"])
        finding_rows.append(
            f'<tr data-search="{search}" data-severity="{_html(severity)}">'
            f'<td><span class="pill {_html(severity)}">{_html(severity)}</span></td>'
            f'<td><strong>{_html(finding["code"].replace("_", " "))}</strong><p>{_html(finding["message"])}</p></td>'
            f'<td><span class="path">{_html(finding["instance_path"])}</span><small>{_html(finding["class_name"])} · {_html(finding["property_name"])}</small><small>{_html(finding["file"])}</small></td>'
            f'<td><code>{_html(finding["value"]) or "(empty)"}</code></td></tr>'
        )
    reference_rows = []
    for reference in references:
        search = _search_attribute(reference["file"], reference["instance_path"], reference["property_name"], reference["raw_value"], reference["asset_id"] or "", reference["kind"])
        reference_rows.append(
            f'<tr data-search="{search}"><td><span class="pill neutral">{_html(reference["kind"].replace("_", " "))}</span></td>'
            f'<td><code>{_html(reference["asset_id"] or "—")}</code></td>'
            f'<td><span class="path">{_html(reference["instance_path"])}</span><small>{_html(reference["class_name"])} · {_html(reference["property_name"])}</small><small>{_html(reference["file"])}</small></td>'
            f'<td><code>{_html(reference["raw_value"]) or "(empty)"}</code></td></tr>'
        )
    input_errors = ""
    if report["errors"]:
        entries = "".join(f'<li><strong>{_html(item["path"])}</strong>: {_html(item["message"])}</li>' for item in report["errors"])
        input_errors = f'<aside class="input-errors"><h2>Files that could not be scanned</h2><ul>{entries}</ul><p>This report covers only the successfully scanned files.</p></aside>'
    file_list = "".join(f'<li><code>{_html(item["path"])}</code><span>{item["instance_count"]:,} instances</span></li>' for item in report["files"])
    cards = "".join(f'<article class="metric"><span>{label}</span><strong>{value:,}</strong></article>' for label, value in [
        ("Files scanned", summary["files"]), ("Stored references", summary["references"]),
        ("Unique asset IDs", summary["unique_asset_ids"]), ("Findings to review", len(findings)),
    ])
    finding_body = "".join(finding_rows) or '<tr><td colspan="4" class="empty">No findings in the stored asset references.</td></tr>'
    reference_body = "".join(reference_rows) or '<tr><td colspan="4" class="empty">No asset references were found in supported properties.</td></tr>'
    template = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RbxAssetCheck · Asset report</title>
<style>
:root{color-scheme:dark;--bg:#0b1120;--panel:#131d30;--edge:#28364c;--text:#eaf1fa;--muted:#a9bad0;--cyan:#71e4d7;--red:#ffb5b5;--amber:#ffd28a;--blue:#b2d8ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:1280px;margin:auto;padding:42px 32px 32px}header{margin-bottom:28px}.eyebrow{display:flex;justify-content:space-between;align-items:center;color:var(--cyan);font-size:12px;letter-spacing:1.5px;text-transform:uppercase}.version{color:var(--muted);letter-spacing:0;border:1px solid var(--edge);padding:3px 10px;border-radius:20px}h1{font-size:clamp(30px,5vw,48px);letter-spacing:-1.6px;line-height:1.2;margin:20px 0 12px}header p{max-width:790px;color:var(--muted);margin:0}h2{font-size:20px;letter-spacing:-.4px;margin:0}h3{font-size:15px;margin:0 0 10px}p{margin:0}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}.metric{border:1px solid var(--edge);background:var(--panel);border-radius:14px;padding:20px}.metric span{display:block;color:var(--muted);font-size:13px}.metric strong{display:block;font-size:34px;line-height:1.4;margin-top:8px;font-variant-numeric:tabular-nums}.metric:nth-child(3) strong{color:var(--cyan)}.notice{margin:18px 0 28px;padding:14px 18px;border-left:3px solid var(--cyan);background:#10232d;border-radius:0 8px 8px 0;color:#c5dbe5;font-size:13px}.toolbar{display:flex;align-items:end;gap:14px;margin:26px 0 18px}.field{flex:1}.field.small{flex:0 0 230px}label{display:block;color:var(--muted);font-size:12px;margin-bottom:6px}input,select{width:100%;font:inherit;background:var(--panel);color:var(--text);border:1px solid var(--edge);border-radius:8px;padding:10px 12px}input:focus,select:focus{outline:2px solid var(--cyan);outline-offset:2px}section{margin:28px 0}.section-title{display:flex;align-items:center;justify-content:space-between;gap:14px;margin-bottom:14px}.counts{display:flex;gap:8px;flex-wrap:wrap}.pill{display:inline-block;font-size:11px;line-height:1.4;font-weight:650;text-transform:uppercase;letter-spacing:.4px;padding:5px 8px;border-radius:5px;white-space:nowrap}.pill.error{background:#40252f;color:var(--red)}.pill.warning{background:#3d3221;color:var(--amber)}.pill.info{background:#20364c;color:var(--blue)}.pill.neutral{background:#223247;color:#cbd9eb}.table-wrap{overflow-x:auto;border:1px solid var(--edge);border-radius:12px;background:var(--panel)}table{width:100%;border-collapse:collapse;min-width:740px;font-size:13px;text-align:left}th{color:var(--muted);font-size:11px;font-weight:600;letter-spacing:.7px;text-transform:uppercase;padding:13px 15px;border-bottom:1px solid var(--edge);background:#18243a}td{padding:16px 15px;border-bottom:1px solid #243148;vertical-align:top;max-width:390px;overflow-wrap:anywhere}tbody tr:last-child td{border-bottom:0}td p{color:var(--muted);font-size:12px;margin-top:5px}small{display:block;font-size:11px;color:var(--muted);margin-top:4px}code{font:12px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace;overflow-wrap:anywhere;white-space:pre-wrap}.path{font-weight:550}.empty{text-align:center;color:var(--muted);padding:28px}.file-list{list-style:none;padding:0;margin:12px 0 0}.file-list li{display:flex;justify-content:space-between;gap:20px;padding:8px 0;border-bottom:1px solid var(--edge)}.file-list span{white-space:nowrap;color:var(--muted);font-size:12px}.input-errors{background:#2c1c29;border:1px solid #5b3542;border-radius:12px;padding:20px;margin-top:20px}.input-errors h2{color:var(--red);font-size:17px}.input-errors p,.input-errors li{font-size:13px}footer{margin-top:36px;padding-top:20px;border-top:1px solid var(--edge);font-size:12px;color:var(--muted)}[hidden]{display:none!important}.filter-note{font-size:12px;color:var(--muted);min-height:20px}.sub{color:var(--muted);font-size:13px;margin:0 0 14px}
@media(max-width:720px){main{padding:24px 16px}.metrics{grid-template-columns:repeat(2,1fr)}.metric{padding:16px}.toolbar{align-items:stretch;flex-direction:column}.field.small{flex:1}.section-title{align-items:start;flex-direction:column}.file-list li{flex-direction:column;gap:3px}}
@media print{:root{color-scheme:light;--bg:#fff;--panel:#fff;--edge:#ccc;--text:#111;--muted:#444}main{padding:0;max-width:none}.toolbar,.filter-note{display:none}.table-wrap{overflow:visible}table{min-width:0}th{background:#eee}.notice{background:#eef7f7;color:#233}.metric{break-inside:avoid}td{max-width:none}.pill{color:#111!important;background:#eee!important}}
</style></head>
<body><main>
<header><div class="eyebrow"><span>Offline Roblox asset inspection</span><span class="version">vVERSION</span></div>
<h1>Know what your game references.</h1><p>Review stored asset IDs, temporary references and empty properties before you investigate missing animations, audio or textures in Studio.</p></header>
<div class="metrics">CARDS</div>
<aside class="notice"><strong>Scope:</strong> this report checks saved XML properties. It does not confirm asset availability, moderation, permissions or ownership. Reusing an asset ID is normal; empty properties can be intentional or filled at runtime.</aside>
INPUT_ERRORS
<div class="toolbar"><div class="field"><label for="search">Search both tables by ID, object, property or file</label><input id="search" type="search" placeholder="Try an asset ID or object name" autocomplete="off"></div><div class="field small"><label for="severity">Filter findings by severity</label><select id="severity"><option value="all">All severities</option><option value="error">Errors</option><option value="warning">Warnings</option><option value="info">Information</option></select></div></div>
<p id="filter-note" class="filter-note" role="status" aria-live="polite"></p>
<section><div class="section-title"><h2>Findings to review</h2><div class="counts"><span class="pill error">ERRORS errors</span><span class="pill warning">WARNINGS warnings</span><span class="pill info">INFOS info</span></div></div>
<div class="table-wrap"><table id="findings"><thead><tr><th scope="col">Severity</th><th scope="col">Check</th><th scope="col">Location</th><th scope="col">Stored value</th></tr></thead><tbody>FINDING_ROWS</tbody></table></div></section>
<section><div class="section-title"><h2>Reference inventory</h2></div><p class="sub">All supported stored references, including built-in content and intentional empty values.</p><div class="table-wrap"><table id="references"><thead><tr><th scope="col">Kind</th><th scope="col">Asset ID</th><th scope="col">Location</th><th scope="col">Stored value</th></tr></thead><tbody>REFERENCE_ROWS</tbody></table></div></section>
<section><h2>Scanned files</h2><ul class="file-list">FILE_LIST</ul></section>
<footer>RbxAssetCheck vVERSION · Report schema 1 · Local processing, no network requests.<br>No scripts or assets from the inspected files were executed or downloaded.</footer>
</main>
<script>
(()=>{const search=document.getElementById('search'),severity=document.getElementById('severity'),note=document.getElementById('filter-note');function filter(){const query=search.value.toLowerCase(),level=severity.value;let found=0,refs=0;document.querySelectorAll('#findings tbody tr[data-search]').forEach(row=>{row.hidden=!(row.dataset.search.includes(query)&&(level==='all'||row.dataset.severity===level));if(!row.hidden)found++;});document.querySelectorAll('#references tbody tr[data-search]').forEach(row=>{row.hidden=!row.dataset.search.includes(query);if(!row.hidden)refs++;});note.textContent=found+' findings and '+refs+' references shown.';}search.addEventListener('input',filter);severity.addEventListener('change',filter);filter();})();
</script></body></html>
"""
    replacements = {
        "VERSION": _html(report["tool"]["version"]), "CARDS": cards,
        "INPUT_ERRORS": input_errors, "ERRORS": str(summary["errors"]),
        "WARNINGS": str(summary["warnings"]), "INFOS": str(summary["info"]),
        "FINDING_ROWS": finding_body, "REFERENCE_ROWS": reference_body, "FILE_LIST": file_list,
    }
    # A single substitution pass never interprets text inserted from a file as a template.
    return re.sub(r"\b(?:VERSION|CARDS|INPUT_ERRORS|ERRORS|WARNINGS|INFOS|FINDING_ROWS|REFERENCE_ROWS|FILE_LIST)\b", lambda match: replacements[match.group()], template)
