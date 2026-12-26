"""Lines for people: tables, counts, ranges and the progress line."""

import io

from soundstage import console


def test_table_aligns_and_ranges_read_well():
    lines = console.table([["a", 1.5], ["long name", None]], ["source", "dB"]).splitlines()
    assert lines[0].index("dB") == lines[2].index("1.5") == lines[3].index("None") == len("long name") + 2
    assert console.count(1, "source") == "1 source" and console.count(2, "source") == "2 sources"
    assert console.span([1.0, 2.5]) == "1-2.5" and console.span(None) == "-"
    assert console.frame_list([3.0]) == "3" and console.frame_list([3.0, 9.0]) == "3..9 (2x)"


def test_table_counts_the_columns_of_a_terminal():
    assert console.width("Mo\u0308we→猫") == console.width("Möwe→猫") == 7
    head, _, *rows = console.table([["Mo\u0308we→猫", 1.5], ["Tür", 1.5]], ["source", "dB"]).splitlines()
    assert head.index("dB") == 9
    assert [console.width(row.partition("1.5")[0]) for row in rows] == [9, 9]


def test_table_counts_what_the_output_cannot_show(monkeypatch):
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    head, _, *rows = console.table([["Möwe→", 1.5], ["Tür", 1.5]], ["source", "dB"]).splitlines()
    assert rows[0].startswith("Möwe\\u2192  ")
    assert head.index("dB") == rows[0].index("1.5") == rows[1].index("1.5")


def test_progress_only_on_a_terminal(monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    for stream, shown in ((io.StringIO(), False), (Terminal(), True)):
        monkeypatch.setattr("sys.stdout", stream)
        line = console.Progress()
        line.update("rendering 50 %")
        line.clear()
        assert ("rendering 50 %" in stream.getvalue()) == shown
        assert not shown or stream.getvalue().endswith(" \r")  # blank, and back at its start


def test_progress_as_lines_for_another_program(monkeypatch, capsys):
    monkeypatch.setenv(console.PROGRESS_VARIABLE, "1")
    line = console.Progress()
    line.update("  50 %, about 3 s to go")
    line.clear()
    assert capsys.readouterr().out == "progress: 50 %, about 3 s to go\n"
