import re
from pathlib import Path

UI = (Path(__file__).parent.parent / "sensei" / "ui.html").read_text()


def test_change_row_markup_is_balanced():
    """An extra </div> in a change row closes the chat bubble early and scatters the briefing into columns."""
    start = UI.index("function changeRow")
    row = UI[start:UI.index("\n}\n", start)]
    assert len(re.findall(r"<div\b", row)) == row.count("</div>")
