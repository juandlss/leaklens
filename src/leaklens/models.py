from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class Severity(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"

    @property
    def rank(self) -> int:
        severity_ranking = {
            Severity.LOW: 1,
            Severity.MEDIUM: 2,
            Severity.HIGH: 3,
            Severity.CRITICAL: 4,
        }
        return severity_ranking[self]

    @property
    def is_blocking(self) -> bool:
        return self.rank >= Severity.HIGH.rank


@dataclass(frozen=True, slots=True)
class LineSelection:
    start_line: int
    end_line: int

    start_column_offset: int | None = None
    end_column_offset: int | None = None

    def __post_init__(self) -> None:
        if self.start_line < 1:
            raise ValueError("Start line is less than 1")
        elif self.end_line < self.start_line:
            raise ValueError("End line is less than start line")

        if self.start_column_offset is not None and self.start_column_offset < 0:
            raise ValueError("Start column offset is negative")
        if self.end_column_offset is not None and self.end_column_offset < 0:
            raise ValueError("End column offset is negative")

        if (
            self.start_column_offset is not None
            and self.end_column_offset is not None
            and self.start_line == self.end_line
            and self.end_column_offset < self.start_column_offset
        ):
            raise ValueError("End column is less than start column")

    def __str__(self) -> str:
        if self.start_line == self.end_line:
            return f"L{self.start_line}"
        return f"L{self.start_line}-L{self.end_line}"


@dataclass(frozen=True, slots=True)
class SourceUnit:
    path: str
    source: str

    cell_index: int | None = None
    cell_id: str | None = None

    def __post_init__(self) -> None:
        if not self.path.strip():
            raise ValueError("Empty path")
        if self.cell_index is not None and self.cell_index < 0:
            raise ValueError("Cell index is negative")

    @property
    def is_notebook(self) -> bool:
        return self.cell_index is not None


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    severity: Severity
    path: str
    selection: LineSelection
    message: str
    remediation: str

    cell_index: int | None = None
    snippet: str | None = None

    def __post_init__(self) -> None:
        if not self.rule_id.strip():
            raise ValueError("Rule is empty")
        if not self.path.strip():
            raise ValueError("Path is empty")
        if not self.message.strip():
            raise ValueError("Message is empty")
        if not self.remediation.strip():
            raise ValueError("Remediation is empty")
        if self.cell_index is not None and self.cell_index < 0:
            raise ValueError("Cell index is negative")

    @property
    def sort_key(self) -> tuple[int, str, int, int, str]:
        if self.cell_index is not None:
            return (
                -self.severity.rank,
                self.path,
                self.cell_index,
                self.selection.start_line,
                self.rule_id,
            )
        else:
            return (
                -self.severity.rank,
                self.path,
                -1,
                self.selection.start_line,
                self.rule_id,
            )


@dataclass(frozen=True, slots=True)
class ScanError:
    path: str
    error_type: str
    message: str

    line: int | None = None
    cell_index: int | None = None

    def __post_init__(self) -> None:
        if not self.path.strip():
            raise ValueError("Path is empty")
        if not self.error_type.strip():
            raise ValueError("Error type is empty")
        if not self.message.strip():
            raise ValueError("Message is empty")
        if self.line is not None and self.line < 1:
            raise ValueError("Not a valid line")
        if self.cell_index is not None and self.cell_index < 0:
            raise ValueError("Cell index is negative")


@dataclass(slots=True)
class ScanReport:
    findings: list[Finding] = field(default_factory=list)
    errors: list[ScanError] = field(default_factory=list)
    files_scanned: int = 0

    def __post_init__(self) -> None:
        if self.files_scanned < 0:
            raise ValueError("Files can't be negative")

    @property
    def has_blocking_findings(self) -> bool:
        return any(f.severity.is_blocking for f in self.findings)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    @property
    def sorted_findings(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: f.sort_key)

    @property
    def counts_by_severity(self) -> dict[Severity, int]:
        counts = {sev: 0 for sev in Severity}
        for finding in self.findings:
            counts[finding.severity] += 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "findings": [asdict(f) for f in self.sorted_findings],
            "errors": [asdict(e) for e in self.errors],
            "files_scanned": self.files_scanned,
            "has_blocking_findings": self.has_blocking_findings,
            "counts_by_severity": {
                sev.value: count for sev, count in self.counts_by_severity.items()
            },
        }

    def to_json(self, indent: int | None = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)
