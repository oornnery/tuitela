"""Table from records and from CSV."""

import pytest

from tuitela import (
    Table,
    TableState,
    render_to_string,
)


def test_table_from_records_aligns_numbers_and_from_csv_reads_header(tmp_path):
    table = Table.from_records([{"name": "ana", "years": 31}, {"name": "beatriz", "years": 7}])
    assert table.align == ["left", "right"]
    lines = render_to_string(table, 20, 4).split("\n")
    assert lines[2].rstrip() == "ana         31" and lines[3].rstrip() == "beatriz      7"
    file = tmp_path / "data.csv"
    file.write_text("city;state\nRecife;PE\n\nNatal;RN\n", encoding="utf-8")
    from_file = Table.from_csv(file, delimiter=";", align=("center", "left"))
    assert list(from_file.columns) == ["city", "state"] and from_file.rows == (("Recife", "PE"), ("Natal", "RN"))
    assert Table.from_csv("a,b\n1,2").rows == (("1", "2"),)
    with pytest.raises(ValueError, match="empty"):
        Table.from_csv("")
    with pytest.raises(ValueError, match="align"):
        Table([], columns=["a", "b"], align=["middle", "left"])
    with pytest.raises(TypeError, match="dict"):
        Table.from_records([("a", 1)])


def test_a_sort_on_a_column_the_table_does_not_have_is_not_drawn():
    # the state of a wider table reaching this one (two tables without `key=` trading places) must not crash
    state = TableState(("name", "age"), (("ana", 30),), sort=(7, False))
    assert "▲" not in render_to_string(Table(state), 30, 4)
