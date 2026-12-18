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
        SeverityRanking = {
            Severity.LOW: 1,
            Severity.MEDIUM: 2,
            Severity.HIGH: 3,
            Severity.CRITICAL: 4,
        }
        return SeverityRanking[self]

    @property
    def isBlocking(self) -> bool:
        return self.rank >= Severity.HIGH.rank


@dataclass(frozen=True, slots=True)
class LineSelection:
    startLine: int
    endLine: int

    startColumnOffset: int | None = None
    endColumnOffset: int | None = None

    def __post_init__(self) -> None:
        if self.startLine < 1:
            raise ValueError("Start line is less than 1")
        elif self.endLine < self.startLine:
            raise ValueError("End line is less than start line")

        if self.startColumnOffset is not None and self.startColumnOffset < 0:
            raise ValueError("Start column offset is negative")
        if self.endColumnOffset is not None and self.endColumnOffset < 0:
            raise ValueError("End column offset is negative")

        if (
            self.startColumnOffset is not None
            and self.endColumnOffset is not None
            and self.startLine == self.endLine
            and self.endColumnOffset < self.startColumnOffset
        ):
            raise ValueError("End column is less than start column")

    def __str__(self) -> str:
        if self.startLine == self.endLine:
            return f"L{self.startLine}"
        return f"L{self.startLine}-L{self.endLine}"


@dataclass(frozen=True, slots=True)
class SourceUnit:
    path: str
    source: str

    cellIndex: int | None = None
    cellId: str | None = None

    def __post_init__(self) -> None:
        if not self.path.strip():
            raise ValueError("Empty path")
        if self.cellIndex is not None and self.cellIndex < 0:
            raise ValueError("Cell index is negative")

    @property
    def isNotebook(self) -> bool:
        return self.cellIndex is not None


@dataclass(frozen=True, slots=True)
class Finding:
    ruleId: str
    severity: Severity
    path: str
    selection: LineSelection
    message: str
    remediation: str

    cellIndex: int | None = None
    snippet: str | None = None

    def __post_init__(self) -> None:
        if not self.ruleId.strip():
            raise ValueError("Rule is empty")
        if not self.path.strip():
            raise ValueError("Path is empty")
        if not self.message.strip():
            raise ValueError("Message is empty")
        if not self.remediation.strip():
            raise ValueError("Remediation is empty")
        if self.cellIndex is not None and self.cellIndex < 0:
            raise ValueError("Cell index is negative")

    @property
    def sortKey(self) -> tuple[str, int, int, str]:
        if self.cellIndex is not None:
            return self.path, self.cellIndex, self.selection.startLine, self.ruleId
        else:
            return self.path, -1, self.selection.startLine, self.ruleId


@dataclass(frozen=True, slots=True)
class ScanError:
    path: str
    errorType: str
    message: str

    line: int | None = None
    cellIndex: int | None = None

    def __post_init__(self) -> None:
        if not self.path.strip():
            raise ValueError("Path is empty")
        if not self.errorType.strip():
            raise ValueError("Error type is empty")
        if not self.message.strip():
            raise ValueError("Message is empty")
        if self.line is not None and self.line < 1:
            raise ValueError("Not a valid line")
        if self.cellIndex is not None and self.cellIndex < 0:
            raise ValueError("Cell index is negative")


@dataclass(slots=True)
class ScanReport:
    findings: list[Finding] = field(default_factory=list)
    errors: list[ScanError] = field(default_factory=list)
    filesScanned: int = 0

    def __post_init__(self) -> None:
        if self.filesScanned < 0:
            raise ValueError("Files can't be negative")

    @property
    def hasBlockingFindings(self) -> bool:
        return any(f.severity.isBlocking for f in self.findings)

    @property
    def hasErrors(self) -> bool:
        return bool(self.errors)

    @property
    def sortedFindings(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: f.sortKey)

    @property
    def countsBySeverity(self) -> dict[Severity, int]:
        counts = {sev: 0 for sev in Severity}
        for finding in self.findings:
            counts[finding.severity] += 1
        return counts

    def toDict(self) -> dict[str, Any]:
        return asdict(self)

    def toJson(self, indent: int | None = 2) -> str:
        return json.dumps(self.toDict(), indent=indent)
