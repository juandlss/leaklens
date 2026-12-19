from __future__ import annotations

import json

from leaklens import Finding, LineSelection, ScanError, ScanReport, Severity, SourceUnit


def test_SeverityOrder() -> None:
    rank = [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
    ordered = sorted(rank, key=lambda s: s.rank)
    assert rank == ordered

    assert Severity.LOW.rank < Severity.MEDIUM.rank < Severity.HIGH.rank < Severity.CRITICAL.rank

    assert not Severity.LOW.isBlocking
    assert not Severity.MEDIUM.isBlocking
    assert Severity.HIGH.isBlocking
    assert Severity.CRITICAL.isBlocking

    assert Severity.LOW == "LOW"
    assert Severity.MEDIUM == "MEDIUM"
    assert Severity.HIGH == "HIGH"
    assert Severity.CRITICAL == "CRITICAL"

    assert Severity("LOW") is Severity.LOW
    assert Severity("MEDIUM") is Severity.MEDIUM
    assert Severity("HIGH") is Severity.HIGH
    assert Severity("CRITICAL") is Severity.CRITICAL


def test_LineSelection() -> None:
    single = LineSelection(10, 10)
    assert str(single) == "L10"

    multi = LineSelection(10, 14)
    assert str(multi) == "L10-L14"

    colZero = LineSelection(10, 10, startColumnOffset=0)
    assert colZero.startColumnOffset == 0

    multiSpan = LineSelection(10, 12, startColumnOffset=5, endColumnOffset=2)
    assert multiSpan


def test_SourceUnit() -> None:
    python = SourceUnit(path="test.py", source="")
    assert not python.isNotebook
    assert python.source == ""

    jupyter = SourceUnit(
        path="test.ipynb",
        source="x = 1",
        cellIndex=0,
        cellId="cell-1",
    )
    assert jupyter.isNotebook
    assert jupyter.cellIndex == 0
    assert jupyter.cellId == "cell-1"


def test_Finding() -> None:
    sev = Severity.LOW
    sel = LineSelection(10, 12, 5, 2)
    creation = Finding(
        ruleId="LL001",
        severity=sev,
        path="test.py",
        selection=sel,
        message="Scaler fit",
        remediation="Use pipeline",
        cellIndex=1,
        snippet="Something",
    )
    assert creation


def test_ScanError() -> None:
    creation = ScanError(
        path="test.py",
        errorType="OS",
        message="Error with OS",
        line=None,
        cellIndex=None,
    )
    assert creation


def test_ScanReport() -> None:
    creation = ScanReport(findings=[], errors=[], filesScanned=0)
    assert not creation.hasBlockingFindings
    assert not creation.hasErrors
    assert creation.countsBySeverity == {sev: 0 for sev in Severity}

    secondCreation = ScanReport()
    findCreation = Finding(
        ruleId="LL001",
        severity=Severity.LOW,
        path="test.py",
        selection=LineSelection(10, 12, 5, 2),
        message="Scaler fit",
        remediation="Use pipeline",
        cellIndex=1,
        snippet="Something",
    )
    creation.findings.append(findCreation)
    assert secondCreation.findings == []

    findCreation2 = Finding(
        ruleId="LL001",
        severity=Severity.HIGH,
        path="test.py",
        selection=LineSelection(10, 12, 5, 2),
        message="Scaler fit",
        remediation="Use pipeline",
        cellIndex=1,
        snippet="Something",
    )
    report = ScanReport(findings=[findCreation, findCreation2], errors=[], filesScanned=0)
    assert report.hasBlockingFindings
    assert report.countsBySeverity
    assert report.sortedFindings

    data = report.toDict()
    assert "findings" in data and "errors" in data and "filesScanned" in data

    pretty = report.toJson(indent=2)
    compact = report.toJson(indent=None)

    assert "\n" in pretty
    assert "\n" not in compact

    parsed = json.loads(pretty)
    assert parsed["filesScanned"] == report.filesScanned

    assert isinstance(parsed["findings"][0]["severity"], str)
