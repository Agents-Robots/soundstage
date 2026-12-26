"""Lines for people: tables, counts, ranges and the progress line."""

import io

from soundstage import console


def test_table_aligns_and_ranges_read_well():
    lines = console.table([["a", 1.5], ["long name", None]], ["source", "dB"]).splitlines()
    assert lines[0].index("dB") == lines[2].index("1.5") == lines[3].index("None") == len("long name") + 2
    assert console.count(1, "source") == "1 source" and console.count(2, "source") == "2 sources"
    assert console.span([1.0, 2.5]) == "1-2.5" and console.span(None) == "-"
    assert console.frame_list([3.0]) == "3" and console.frame_list([3.0, 9.0]) == "3..9 (2x)"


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
