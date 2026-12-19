# Step 1: Imports (stdlib only — zero runtime dependencies in v1.0)
#         - `from __future__ import annotations`
#         - `json` and `Path` from `pathlib`
#         - `ScanError` and `SourceUnit` from `leaklens.models`
#         - (Optional) `Any` from `typing` if needed for parsed JSON helpers
from __future__ import annotations

import json
from pathlib import Path

from leaklens.models import ScanError, SourceUnit

# Step 2: (Optional) Define a set/frozenset of Python-body `%%` cell magics
#         (e.g., {"%%time", "%%timeit", "%%capture", "%%prun"}) so you can distinguish
#         cells whose body is still Python from non-Python cells like `%%bash` or `%%sql`.

pythonCellMagics: frozenset[str] = frozenset(
    {
        "%%time",
        "%%timeit",
        "%%capture",
        "%%prun",
        "%%debug",
    }
)

# Step 3: Helper function — normalize `cell["source"]` to a `str`
#         - In `.ipynb` JSON, `cell.get("source")` can be a `str`, a `list[str]`, or missing.
#         - If it's a `str`, return it directly.
#         - If it's a `list` where every item is a `str`, join them with `""`
#           (nbformat lines already include `\n`).
#         - If missing (`None`), return `""`.
#         - Otherwise raise `ValueError` (or `TypeError`) so the caller can record a `ScanError`.


def checkJson(rawSource: object) -> str:
    if isinstance(rawSource, str):
        return rawSource
    if isinstance(rawSource, list) and all(isinstance(x, str) for x in rawSource):
        return "".join(rawSource)
    if rawSource is None:
        return ""
    raise ValueError("Scan Error")


# Step 4: Helper function — check whether notebook metadata indicates Python
#         - Look up `metadata.get("kernelspec", {}).get("language")` and/or
#           `metadata.get("language_info", {}).get("name")` (guarding against non-dict values).
#         - If no language is specified, default to `True` (assume Python).
#         - Otherwise check `language.strip().lower() == "python"`.


def indicatesPython(metadata: object) -> bool:
    if not isinstance(metadata, dict):
        return True
    kernelspec = metadata.get("kernelspec")
    if isinstance(kernelspec, dict):
        language = kernelspec.get("language")
        if isinstance(language, str):
            return language.strip().lower() == "python"
    return True


# Step 5: Helper function — strip IPython magics/shell escapes while preserving line numbers
#         - Check the first non-empty line: if it starts with `%%`:
#             - If it's NOT a Python-body cell magic (from Step 2), return `None` to skip the cell.
#         - Iterate line by line (keeping the line count identical!):
#             - If a line's `lstrip()` starts with `%` (includes `%%`), `!`, or `?`:
#               replace the line with `""` (empty line) instead of deleting it so
#               AST line numbers stay 1:1 with the original cell.
#             - Otherwise keep the original line unchanged.
#         - Rejoin lines with `"\n"` and return the cleaned source (or `None` if skipped).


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


# Step 6: Public loader function — e.g. `loadNotebook(path: str | Path) -> tuple[list[SourceUnit], list[ScanError]]`
#         - Convert `path` with `Path(path)` and keep `pathStr = str(path)` for models.
#         - Read UTF-8 text and parse with `json.loads(...)`.
#           Catch `OSError`, `UnicodeDecodeError`, and `json.JSONDecodeError` ->
#           return `([], [ScanError(...)])`.
#         - Validate top-level JSON is a `dict` and `"cells"` is a `list` ->
#           if not, return `([], [ScanError(...)])`.
#         - Check Step 4 (`isPythonNotebook`): if `False`, return `([], [])`.
#         - Loop `for index, cell in enumerate(cells):` (preserving real 0-based cell index):
#             - Skip or record `ScanError` if `cell` is not a `dict`.
#             - Skip if `cell.get("cell_type") != "code"`.
#             - Normalize `cell.get("source")` (Step 3) and strip magics (Step 5).
#               If Step 5 returns `None` or the cleaned code is blank, skip this cell.
#             - Extract optional `cellId = cell.get("id")` (only if it's a non-empty `str`, else `None`).
#             - Append `SourceUnit(path=pathStr, source=cleaned, cellIndex=index, cellId=cellId)`.
#         - Return `(units, errors)`.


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
