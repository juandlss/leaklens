from __future__ import annotations

import json
from pathlib import Path

from leaklens.notebook import checkJson, indicatesPython, loadNotebook, stripMagics


def writeNotebook(tmpath: Path, payload: object) -> Path:
    path = tmpath / "sample.ipynb"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_CheckJson() -> None:
    assert checkJson("x = 1") == "x = 1"

    assert checkJson(["x = 1\n", "y = 2"]) == "x = 1\ny = 2"

    assert checkJson(None) == ""


def test_IndicatesPython() -> None:
    assert indicatesPython(None)

    assert indicatesPython({})

    assert indicatesPython("bad")

    assert indicatesPython({"kernelspec": {"language": "python"}})

    assert not indicatesPython({"kernelspec": {"language": "R"}})

    assert indicatesPython({"kernelspec": None})


def test_StripMagics() -> None:
    assert stripMagics("%matplotlib inline") == ""

    assert stripMagics("!pip install scikit-learn") == ""

    assert stripMagics("?df.head") == ""

    assert stripMagics("%%time -n 1\nx = 1\ny = 2") is not None

    assert stripMagics("%%bash\necho hi") is None


def test_LoadNotebook(tmp_path: Path) -> None:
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
            {"cell_type": "code", "source": "y = 2\n"},
        ],
    }
    units, errors = loadNotebook(writeNotebook(tmp_path, mixed))
    assert errors == []
    assert [u.cellIndex for u in units] == [1, 4]
    assert [u.cellId for u in units] == ["c1", None]
    assert units[0].source == "\nx = 1"
    assert units[1].source == "y = 2"

    rNotebook = {
        "metadata": {"kernelspec": {"language": "r"}},
        "cells": [{"cell_type": "code", "source": "x <- 1"}],
    }
    units, errors = loadNotebook(writeNotebook(tmp_path, rNotebook))
    assert units == []
    assert errors == []

    badCellNotebook = {
        "cells": [
            "not-a-dict",
            {"cell_type": "code", "source": "x = 1"},
        ],
    }
    units, errors = loadNotebook(writeNotebook(tmp_path, badCellNotebook))
    assert len(errors) == 1
    assert errors[0].cellIndex == 0
    assert [u.cellIndex for u in units] == [1]

    badSourceNotebook = {
        "cells": [{"cell_type": "code", "source": 123}],
    }
    units, errors = loadNotebook(writeNotebook(tmp_path, badSourceNotebook))
    assert units == []
    assert len(errors) == 1
    assert errors[0].cellIndex == 0

    units, errors = loadNotebook(tmp_path / "missing.ipynb")
    assert units == []
    assert len(errors) == 1

    brokenPath = tmp_path / "broken.ipynb"
    brokenPath.write_text("{not json", encoding="utf-8")
    units, errors = loadNotebook(brokenPath)
    assert units == []
    assert len(errors) == 1

    units, errors = loadNotebook(writeNotebook(tmp_path, []))
    assert units == []
    assert len(errors) == 1

    units, errors = loadNotebook(writeNotebook(tmp_path, {"cells": "bad"}))
    assert units == []
    assert len(errors) == 1
