from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from leaklens.notebook import (
    check_json,
    discover_source_files,
    indicates_python,
    load_notebook,
    load_python_file,
    load_source,
    strip_magics,
)


def write_notebook(tmp_path: Path, payload: object, name: str = "sample.ipynb") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_check_json() -> None:
    assert check_json("x = 1") == "x = 1"
    assert check_json(["x = 1\n", "y = 2"]) == "x = 1\ny = 2"
    assert check_json(None) == ""

    with pytest.raises(ValueError):
        check_json(123)
    with pytest.raises(ValueError):
        check_json(["ok", 42])


def test_indicates_python() -> None:
    assert indicates_python(None)
    assert indicates_python({})
    assert indicates_python("bad")
    assert indicates_python({"kernelspec": {"language": "python"}})
    assert not indicates_python({"kernelspec": {"language": "R"}})
    assert indicates_python({"kernelspec": None})


def test_strip_magics() -> None:
    assert strip_magics("%matplotlib inline") == ""
    assert strip_magics("!pip install scikit-learn") == ""
    assert strip_magics("?df.head") == ""

    timed = strip_magics("%%time -n 1\nx = 1\ny = 2")
    assert timed is not None
    assert timed == "\nx = 1\ny = 2"
    ast.parse(timed)

    assert strip_magics("%%bash\necho hi") is None

    case_insensitive = strip_magics("%%Time\nx = 1")
    assert case_insensitive is not None
    assert case_insensitive == "\nx = 1"
    ast.parse(case_insensitive)

    modulo = strip_magics("x = 10 % 3")
    assert modulo is not None
    assert modulo == "x = 10 % 3"
    ast.parse(modulo)

    indented = strip_magics("if True:\n    %time run()")
    assert indented is not None
    assert indented == "if True:\n    pass"
    ast.parse(indented)

    help_single = strip_magics("df.head?")
    assert help_single is not None
    assert help_single == ""
    ast.parse(help_single)

    help_double = strip_magics("pd.read_csv??")
    assert help_double is not None
    assert help_double == ""
    ast.parse(help_double)

    indented_help = strip_magics("if True:\n    df.head?")
    assert indented_help is not None
    assert indented_help == "if True:\n    pass"
    ast.parse(indented_help)

    shell_assign = strip_magics("files = !ls")
    assert shell_assign is not None
    assert shell_assign == "files = None"
    ast.parse(shell_assign)

    indented_shell_assign = strip_magics("if True:\n    files = !ls")
    assert indented_shell_assign is not None
    assert indented_shell_assign == "if True:\n    files = None"
    ast.parse(indented_shell_assign)

    magic_assign = strip_magics("res = %timeit -o run()")
    assert magic_assign is not None
    assert magic_assign == "res = None"
    ast.parse(magic_assign)


def test_load_notebook(tmp_path: Path) -> None:
    mixed = {
        "metadata": {"kernelspec": {"language": "python"}},
        "cells": [
            {"cell_type": "markdown", "source": ["# Header\n"]},
            {
                "cell_type": "code",
                "id": "c1",
                "source": ["%matplotlib inline\n", "x = 1\n"],
            },
            {"cell_type": "code", "source": ["%matplotlib inline\n"]},
            {"cell_type": "code", "source": ["%%bash\n", "echo hi\n"]},
            {"cell_type": "code", "id": "   ", "source": "y = 2\n"},
        ],
    }
    units, errors = load_notebook(write_notebook(tmp_path, mixed))
    assert errors == []
    assert [u.cell_index for u in units] == [1, 4]
    assert [u.cell_id for u in units] == ["c1", None]
    assert units[0].source == "\nx = 1"
    assert units[1].source == "y = 2"

    tree = ast.parse(units[0].source)
    assert isinstance(tree.body[0], ast.Assign)
    assert tree.body[0].lineno == 2

    r_notebook = {
        "metadata": {"kernelspec": {"language": "r"}},
        "cells": [{"cell_type": "code", "source": "x <- 1"}],
    }
    units, errors = load_notebook(write_notebook(tmp_path, r_notebook))
    assert units == []
    assert errors == []

    bad_cell_notebook = {
        "cells": [
            "not-a-dict",
            {"cell_type": "code", "source": "x = 1"},
        ],
    }
    units, errors = load_notebook(write_notebook(tmp_path, bad_cell_notebook))
    assert len(errors) == 1
    assert errors[0].cell_index == 0
    assert errors[0].error_type == "Cell Error"
    assert [u.cell_index for u in units] == [1]

    bad_source_notebook = {
        "cells": [{"cell_type": "code", "source": 123}],
    }
    units, errors = load_notebook(write_notebook(tmp_path, bad_source_notebook))
    assert units == []
    assert len(errors) == 1
    assert errors[0].cell_index == 0
    assert errors[0].error_type == "Value Error"

    units, errors = load_notebook(tmp_path / "missing.ipynb")
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "OS Error"

    broken_path = tmp_path / "broken.ipynb"
    broken_path.write_text("{not json", encoding="utf-8")
    units, errors = load_notebook(broken_path)
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "JSON Decode Error"

    invalid_utf8_path = tmp_path / "bad_utf8.ipynb"
    invalid_utf8_path.write_bytes(b"\xff\xfe")
    units, errors = load_notebook(invalid_utf8_path)
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "Unicode Decode Error"

    units, errors = load_notebook(write_notebook(tmp_path, []))
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "Invalid Notebook"

    units, errors = load_notebook(write_notebook(tmp_path, {"cells": "bad"}))
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "Invalid Notebook"


def test_load_python_file(tmp_path: Path) -> None:
    py_file = tmp_path / "train.py"
    py_file.write_text("x = 1\n", encoding="utf-8")
    units, errors = load_python_file(py_file)
    assert errors == []
    assert len(units) == 1
    assert units[0].cell_index is None
    assert units[0].source == "x = 1\n"

    units, errors = load_python_file(tmp_path / "missing.py")
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "OS Error"

    bad_utf8 = tmp_path / "bad.py"
    bad_utf8.write_bytes(b"\xff\xfe")
    units, errors = load_python_file(bad_utf8)
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "Unicode Decode Error"


def test_load_source(tmp_path: Path) -> None:
    py_file = tmp_path / "train.py"
    py_file.write_text("x = 1\n", encoding="utf-8")
    nb_file = write_notebook(tmp_path, {"cells": [{"cell_type": "code", "source": "y = 2"}]})
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("ignore", encoding="utf-8")

    units, errors = load_source(py_file)
    assert errors == []
    assert len(units) == 1
    assert units[0].cell_index is None

    units, errors = load_source(nb_file)
    assert errors == []
    assert len(units) == 1
    assert units[0].cell_index == 0

    units, errors = load_source(txt_file)
    assert units == []
    assert len(errors) == 1
    assert errors[0].error_type == "Unsupported File"


def test_discover_source_files(tmp_path: Path) -> None:
    nested = tmp_path / "pkg"
    nested.mkdir()
    py_file = nested / "train.py"
    py_file.write_text("x = 1\n", encoding="utf-8")
    nb_file = write_notebook(nested, {"cells": []}, name="exp.ipynb")
    (tmp_path / "notes.txt").write_text("ignore", encoding="utf-8")

    for ignored_name in (".venv", ".git", "__pycache__", ".ipynb_checkpoints"):
        ignored_dir = tmp_path / ignored_name
        ignored_dir.mkdir()
        (ignored_dir / "skip.py").write_text("z = 3\n", encoding="utf-8")

    found = discover_source_files([tmp_path, py_file, nb_file])
    assert found == [nb_file.resolve(), py_file.resolve()]

    with pytest.raises(FileNotFoundError):
        discover_source_files([tmp_path / "missing.py"])
