from __future__ import annotations

import json
from pathlib import Path

from leaklens.models import ScanError, SourceUnit

pythonCellMagics: frozenset[str] = frozenset(
    {
        "%%time",
        "%%timeit",
        "%%capture",
        "%%prun",
        "%%debug",
    }
)


def checkJson(rawSource: object) -> str:
    if isinstance(rawSource, str):
        return rawSource
    if isinstance(rawSource, list) and all(isinstance(x, str) for x in rawSource):
        return "".join(rawSource)
    if rawSource is None:
        return ""
    raise ValueError("Scan Error")


def indicatesPython(metadata: object) -> bool:
    if not isinstance(metadata, dict):
        return True
    kernelspec = metadata.get("kernelspec")
    if isinstance(kernelspec, dict):
        language = kernelspec.get("language")
        if isinstance(language, str):
            return language.strip().lower() == "python"
    return True


def stripMagics(source: str) -> str | None:
    cleanedLines: list[str] = []
    lines = source.splitlines()

    firstLine = next((line for line in lines if line.strip()), "")
    if firstLine.lstrip().startswith("%%"):
        magic = firstLine.lstrip().split()[0]
        if magic not in pythonCellMagics:
            return None

    for current in lines:
        if current.lstrip().startswith(("%", "!", "?")):
            cleanedLines.append("")
        else:
            cleanedLines.append(current)

    return "\n".join(cleanedLines)


def loadNotebook(path: str | Path) -> tuple[list[SourceUnit], list[ScanError]]:
    units: list[SourceUnit] = []
    errors: list[ScanError] = []

    filePath: Path = Path(path)
    pathStr: str = str(path)

    try:
        data = json.loads(filePath.read_text(encoding="utf-8"))

        if not isinstance(data, dict):
            return [], [ScanError(pathStr, "No dict", "Check Lines")]

        cells = data.get("cells")

        if not isinstance(cells, list):
            return [], [ScanError(pathStr, "No cells", "Check Lines")]

        if not indicatesPython(data.get("metadata")):
            return [], []

        for index, cell in enumerate(cells):
            if not isinstance(cell, dict):
                errors.append(
                    ScanError(
                        path=pathStr,
                        errorType="Cell Error",
                        message="Cell was not a dict",
                        cellIndex=index,
                    )
                )
                continue
            if cell.get("cell_type") != "code":
                continue

            try:
                rawSource = checkJson(cell.get("source"))
                cleaned = stripMagics(rawSource)
                if cleaned is None or not cleaned.strip():
                    continue

            except ValueError as exc:
                errors.append(
                    ScanError(
                        path=pathStr,
                        errorType="Value Error",
                        message=str(exc),
                        cellIndex=index,
                    )
                )
                continue

            rawId = cell.get("id")
            cellId = rawId if isinstance(rawId, str) and rawId.strip() else None

            units.append(SourceUnit(pathStr, cleaned, index, cellId))

    except OSError as exc:
        return [], [ScanError(pathStr, "OS Error", str(exc))]
    except UnicodeDecodeError as exc:
        return [], [ScanError(pathStr, "UnicodeDecodeError", str(exc))]
    except json.JSONDecodeError as exc:
        return [], [ScanError(pathStr, "JSONDecodeError", str(exc))]

    return units, errors
