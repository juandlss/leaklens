from __future__ import annotations

import json
from dataclasses import FrozenInstanceError

import pytest

from leaklens import Finding, LineSelection, ScanError, ScanReport, Severity, SourceUnit


def test_severity_order() -> None:
    rank = [Severity.HIGH, Severity.LOW, Severity.CRITICAL, Severity.MEDIUM]
    ordered = sorted(rank, key=lambda s: s.rank)
    assert ordered == [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]

    assert Severity.LOW.rank < Severity.MEDIUM.rank < Severity.HIGH.rank < Severity.CRITICAL.rank

    assert not Severity.LOW.is_blocking
    assert not Severity.MEDIUM.is_blocking
    assert Severity.HIGH.is_blocking
    assert Severity.CRITICAL.is_blocking

    assert Severity.LOW == "LOW"
    assert Severity.MEDIUM == "MEDIUM"
    assert Severity.HIGH == "HIGH"
    assert Severity.CRITICAL == "CRITICAL"

    assert Severity("LOW") is Severity.LOW
    assert Severity("MEDIUM") is Severity.MEDIUM
    assert Severity("HIGH") is Severity.HIGH
    assert Severity("CRITICAL") is Severity.CRITICAL


def test_line_selection() -> None:
    single = LineSelection(10, 10)
    assert str(single) == "L10"

    multi = LineSelection(10, 14)
    assert str(multi) == "L10-L14"

    col_zero = LineSelection(10, 10, start_column_offset=0)
    assert col_zero.start_column_offset == 0

    multi_span = LineSelection(10, 12, start_column_offset=5, end_column_offset=2)
    assert multi_span

    with pytest.raises(ValueError):
        LineSelection(0, 10)
    with pytest.raises(ValueError):
        LineSelection(10, 9)
    with pytest.raises(ValueError):
        LineSelection(10, 10, start_column_offset=-1)
    with pytest.raises(ValueError):
        LineSelection(10, 10, end_column_offset=-1)
    with pytest.raises(ValueError):
        LineSelection(10, 10, start_column_offset=5, end_column_offset=2)
    with pytest.raises(FrozenInstanceError):
        single.start_line = 2  # type: ignore[misc]


def test_source_unit() -> None:
    python = SourceUnit(path="test.py", source="")
    assert not python.is_notebook
    assert python.source == ""

    jupyter = SourceUnit(
        path="test.ipynb",
        source="x = 1",
        cell_index=0,
        cell_id="cell-1",
    )
    assert jupyter.is_notebook
    assert jupyter.cell_index == 0
    assert jupyter.cell_id == "cell-1"

    with pytest.raises(ValueError):
        SourceUnit(path="   ", source="x = 1")
    with pytest.raises(ValueError):
        SourceUnit(path="test.py", source="x = 1", cell_index=-1)


def test_finding() -> None:
    sev = Severity.LOW
    sel = LineSelection(10, 12, 5, 2)
    creation = Finding(
        rule_id="LL001",
        severity=sev,
        path="test.py",
        selection=sel,
        message="Scaler fit",
        remediation="Use pipeline",
        cell_index=1,
        snippet="Something",
    )
    assert creation

    with pytest.raises(ValueError):
        Finding("   ", sev, "test.py", sel, "msg", "fix")
    with pytest.raises(ValueError):
        Finding("LL001", sev, "   ", sel, "msg", "fix")
    with pytest.raises(ValueError):
        Finding("LL001", sev, "test.py", sel, "   ", "fix")
    with pytest.raises(ValueError):
        Finding("LL001", sev, "test.py", sel, "msg", "   ")
    with pytest.raises(ValueError):
        Finding("LL001", sev, "test.py", sel, "msg", "fix", cell_index=-1)
    with pytest.raises(FrozenInstanceError):
        creation.rule_id = "LL002"  # type: ignore[misc]


def test_scan_error() -> None:
    creation = ScanError(
        path="test.py",
        error_type="OS",
        message="Error with OS",
        line=None,
        cell_index=None,
    )
    assert creation

    with pytest.raises(ValueError):
        ScanError("   ", "OS", "Error with OS")
    with pytest.raises(ValueError):
        ScanError("test.py", "   ", "Error with OS")
    with pytest.raises(ValueError):
        ScanError("test.py", "OS", "   ")
    with pytest.raises(ValueError):
        ScanError("test.py", "OS", "Error with OS", line=0)
    with pytest.raises(ValueError):
        ScanError("test.py", "OS", "Error with OS", cell_index=-1)


def test_scan_report() -> None:
    creation = ScanReport(findings=[], errors=[], files_scanned=0)
    assert not creation.has_blocking_findings
    assert not creation.has_errors
    assert creation.counts_by_severity == {sev: 0 for sev in Severity}

    with pytest.raises(ValueError):
        ScanReport(files_scanned=-1)

    scan_error = ScanError(path="broken.py", error_type="SyntaxError", message="bad syntax", line=3)
    error_report = ScanReport(errors=[scan_error], files_scanned=1)
    assert error_report.has_errors is True

    second_creation = ScanReport()
    find_creation = Finding(
        rule_id="LL001",
        severity=Severity.LOW,
        path="test.py",
        selection=LineSelection(10, 12, 5, 2),
        message="Scaler fit",
        remediation="Use pipeline",
        cell_index=1,
        snippet="Something",
    )
    creation.findings.append(find_creation)
    assert second_creation.findings == []

    find_creation_2 = Finding(
        rule_id="LL002",
        severity=Severity.HIGH,
        path="test.py",
        selection=LineSelection(50, 50),
        message="Target leakage",
        remediation="Remove target column",
        cell_index=2,
        snippet="X = df",
    )
    find_creation_3 = Finding(
        rule_id="LL003",
        severity=Severity.HIGH,
        path="test.py",
        selection=LineSelection(12, 12),
        message="Train/test overlap",
        remediation="Split before deduplicating",
        cell_index=None,
        snippet="df = df.drop_duplicates()",
    )
    report = ScanReport(
        findings=[find_creation, find_creation_2, find_creation_3],
        errors=[scan_error],
        files_scanned=2,
    )
    assert report.has_blocking_findings
    assert report.has_errors

    assert report.counts_by_severity == {
        Severity.CRITICAL: 0,
        Severity.HIGH: 2,
        Severity.MEDIUM: 0,
        Severity.LOW: 1,
    }
    assert report.sorted_findings == [find_creation_3, find_creation_2, find_creation]

    data = report.to_dict()
    assert set(data.keys()) == {
        "findings",
        "errors",
        "files_scanned",
        "has_blocking_findings",
        "counts_by_severity",
    }
    assert data["files_scanned"] == 2
    assert data["has_blocking_findings"] is True
    assert data["counts_by_severity"] == {
        "CRITICAL": 0,
        "HIGH": 2,
        "MEDIUM": 0,
        "LOW": 1,
    }
    assert [f["rule_id"] for f in data["findings"]] == ["LL003", "LL002", "LL001"]
    assert len(data["errors"]) == 1
    assert data["errors"][0]["error_type"] == "SyntaxError"

    pretty = report.to_json(indent=2)
    compact = report.to_json(indent=None)

    assert "\n" in pretty
    assert "\n" not in compact

    parsed = json.loads(pretty)
    assert parsed["files_scanned"] == 2
    assert parsed["has_blocking_findings"] is True
    assert parsed["counts_by_severity"] == {
        "CRITICAL": 0,
        "HIGH": 2,
        "MEDIUM": 0,
        "LOW": 1,
    }
    assert [f["rule_id"] for f in parsed["findings"]] == ["LL003", "LL002", "LL001"]
    assert parsed["findings"][0]["severity"] == "HIGH"
    assert isinstance(parsed["findings"][0]["severity"], str)
