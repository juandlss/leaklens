from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from pathlib import Path

from leaklens.models import ScanError, SourceUnit

_MAGIC_ASSIGNMENT_RE = re.compile(r"^([A-Za-z_]\w*)\s*=\s*(?:!|%)")
_TRAILING_HELP_RE = re.compile(r"^[A-Za-z_][\w.]*\?{1,2}$")

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".ipynb_checkpoints",
        ".pytest_cache",
        ".ruff_cache",
        "node_modules",
        "build",
        "dist",
    }
)
SUPPORTED_SUFFIXES: frozenset[str] = frozenset({".py", ".ipynb"})

PYTHON_CELL_MAGICS: frozenset[str] = frozenset(
    {
        "%%time",
        "%%timeit",
        "%%capture",
        "%%prun",
        "%%debug",
    }
)


def check_json(raw_source: object) -> str:
    if isinstance(raw_source, str):
        return raw_source
    if isinstance(raw_source, list) and all(isinstance(x, str) for x in raw_source):
        return "".join(raw_source)
    if raw_source is None:
        return ""
    raise ValueError("Only types string, list of strings, or None are valid.")


def indicates_python(metadata: object) -> bool:
    if not isinstance(metadata, dict):
        return True
    kernelspec = metadata.get("kernelspec")
    if isinstance(kernelspec, dict):
        language = kernelspec.get("language")
        if isinstance(language, str):
            return language.strip().lower() == "python"
    return True


def strip_magics(source: str) -> str | None:
    cleaned_lines: list[str] = []
    lines = source.splitlines()

    first_line = next((line for line in lines if line.strip()), "")
    if first_line.lstrip().startswith("%%"):
        magic = first_line.lstrip().lower().split()[0]
        if magic not in PYTHON_CELL_MAGICS:
            return None

    for current in lines:
        stripped = current.lstrip()
        indent = current[: len(current) - len(stripped)]
        assignment = _MAGIC_ASSIGNMENT_RE.match(stripped)
        if assignment:
            cleaned_lines.append(f"{indent}{assignment.group(1)} = None")
        elif stripped.startswith(("%", "!", "?")):
            cleaned_lines.append(f"{indent}pass" if indent else "")
        elif _TRAILING_HELP_RE.match(stripped.rstrip()):
            cleaned_lines.append(f"{indent}pass" if indent else "")
        else:
            cleaned_lines.append(current)

    return "\n".join(cleaned_lines)


def load_notebook(path: str | Path) -> tuple[list[SourceUnit], list[ScanError]]:
    units: list[SourceUnit] = []
    errors: list[ScanError] = []

    file_path: Path = Path(path)
    path_str: str = str(path)

    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))

        if not isinstance(data, dict):
            return [], [
                ScanError(path_str, "Invalid Notebook", "Notebook root must be a JSON object")
            ]

        cells = data.get("cells")

        if not isinstance(cells, list):
            return [], [
                ScanError(path_str, "Invalid Notebook", "Notebook JSON must contain a 'cells' list")
            ]

        if not indicates_python(data.get("metadata")):
            return [], []

        for index, cell in enumerate(cells):
            if not isinstance(cell, dict):
                errors.append(
                    ScanError(
                        path=path_str,
                        error_type="Cell Error",
                        message="Cell was not a dict",
                        cell_index=index,
                    )
                )
                continue
            if cell.get("cell_type") != "code":
                continue

            try:
                raw_source = check_json(cell.get("source"))
                cleaned = strip_magics(raw_source)
                if cleaned is None or not cleaned.strip():
                    continue

            except ValueError as exc:
                errors.append(
                    ScanError(
                        path=path_str,
                        error_type="Value Error",
                        message=str(exc),
                        cell_index=index,
                    )
                )
                continue

            raw_id = cell.get("id")
            cell_id = raw_id if isinstance(raw_id, str) and raw_id.strip() else None

            units.append(SourceUnit(path_str, cleaned, index, cell_id))

    except OSError as exc:
        return [], [ScanError(path_str, "OS Error", str(exc))]
    except UnicodeDecodeError as exc:
        return [], [ScanError(path_str, "Unicode Decode Error", str(exc))]
    except json.JSONDecodeError as exc:
        return [], [ScanError(path_str, "JSON Decode Error", str(exc))]

    return units, errors


def load_python_file(path: str | Path) -> tuple[list[SourceUnit], list[ScanError]]:
    file_path = Path(path)
    path_str = str(path)

    try:
        source = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        return [], [ScanError(path=path_str, error_type="OS Error", message=str(exc))]
    except UnicodeDecodeError as exc:
        return [], [ScanError(path=path_str, error_type="Unicode Decode Error", message=str(exc))]

    return [SourceUnit(path=path_str, source=source)], []


def load_source(path: str | Path) -> tuple[list[SourceUnit], list[ScanError]]:
    suffix = Path(path).suffix.lower()
    if suffix == ".ipynb":
        return load_notebook(path)
    if suffix == ".py":
        return load_python_file(path)
    return [], [
        ScanError(
            path=str(path),
            error_type="Unsupported File",
            message=f"Unsupported file extension: {suffix or '<none>'}",
        )
    ]


def discover_source_files(targets: Iterable[str | Path]) -> list[Path]:
    seen: set[Path] = set()
    results: list[Path] = []

    for target in targets:
        target_path = Path(target)
        if target_path.is_file():
            if target_path.suffix.lower() in SUPPORTED_SUFFIXES:
                resolved = target_path.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    results.append(resolved)
        elif target_path.is_dir():
            for dirpath, dirnames, filenames in os.walk(target_path):
                dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
                for filename in sorted(filenames):
                    candidate = Path(dirpath) / filename
                    if candidate.suffix.lower() in SUPPORTED_SUFFIXES:
                        resolved = candidate.resolve()
                        if resolved not in seen:
                            seen.add(resolved)
                            results.append(resolved)
        elif not target_path.exists():
            raise FileNotFoundError(f"Path not found: {target}")

    return results
