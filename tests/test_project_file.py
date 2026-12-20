"""Project files (no Qt): format and validation."""

import json

import pytest

from ohmplan.io.project_file import (
    ProjectError,
    parse_project,
    project_data,
    read_project,
    write_project,
)

LINE = {"type": "line", "p1": [0, 0], "p2": [40, 0]}
SYMBOL = {"type": "symbol", "name": "R", "library": "Basic", "x": 10, "y": 20, "items": [LINE]}


def project(*pages):
    return {"format": "ohmplan-project", "version": 1, "pages": list(pages)}


def test_roundtrip_and_defaults(tmp_path):
    path = tmp_path / "p.cep"
    write_project(path, [("Main", [LINE, SYMBOL]), ("Empty", [])])
    pages = read_project(path)
    assert [name for name, _ in pages] == ["Main", "Empty"]
    line, sym = pages[0][1]
    assert line["width"] == 2.0 and line["dash"] == "solid"
    assert (sym["angle"], sym["scale"], sym["items"][0]["color"]) == (0.0, 1.0, "#1a1a1a")
    assert not list(tmp_path.glob(".*.tmp"))  # no temporary file is left behind


def test_project_data_matches_parse():
    data = project_data([("A", [LINE])])
    assert parse_project(json.loads(json.dumps(data)))[0][0] == "A"


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {"format": "ohmplan-symbol", "version": 1, "pages": [{"name": "A"}]},
        {**project({"name": "A"}), "version": 99},
        project(),
        project({"name": ""}),
        project({"name": "A", "items": "no"}),
        project({"name": "A", "items": [{"type": "line"}]}),
        project({"name": "A", "items": [{**SYMBOL, "items": []}]}),
        project({"name": "A", "items": [{**SYMBOL, "scale": 0}]}),
        project({"name": "A", "items": [{**SYMBOL, "name": ""}]}),
        project("not a page"),
    ],
)
def test_bad_projects_are_rejected(bad):
    with pytest.raises(ProjectError):
        parse_project(bad)


def test_unreadable_file(tmp_path):
    (tmp_path / "x.cep").write_text("{ broken", encoding="utf-8")
    with pytest.raises(ProjectError):
        read_project(tmp_path / "x.cep")
    with pytest.raises(ProjectError):
        read_project(tmp_path / "missing.cep")


def test_files_from_before_the_rename_still_open(tmp_path):
    from ohmplan.io.project_file import read_project
    from ohmplan.io.symbol_library import SymbolLibrary

    old = tmp_path / "old.cep"
    old.write_text('{"format": "circuit-editor-project", "version": 1, "pages": [{"name": "A"}]}')
    assert [name for name, _ in read_project(old)] == ["A"]
    folder = tmp_path / "lib" / "Old"
    folder.mkdir(parents=True)
    (folder / "r.json").write_text(
        '{"format": "circuit-editor-symbol", "version": 1, "name": "R",'
        ' "items": [{"type": "line", "p1": [0, 0], "p2": [20, 0]}]}'
    )
    assert [s.name for s in SymbolLibrary(tmp_path / "lib").load("Old")] == ["R"]
