from fake_desk import FakeDesk
from test_week import SHAPES, Script, limit

from desk.actor import Actor
from desk.export import export
from desk.memory import Memory
from desk.reader import Reader
from desk.week import run_week


def test_an_export_holds_decisions_with_evidence_and_none_of_the_books(tmp_path):
    desk, memory = FakeDesk(), Memory(tmp_path / "run.sqlite")
    model = Script({"limits": [limit("B01", 1_050), limit("B02", 9_000)]})
    run_week(1, Reader(desk, memory), Actor(desk, memory, lambda: False, desk.limits.get), memory, model, SHAPES)
    export(memory, tmp_path / "out", "abc123", score="50")
    text = (tmp_path / "out" / "summary.md").read_text()
    assert "B01 to 1050: **done**. steady sales Evidence: statement week 1" in text
    assert "increase_too_large" in text and "Version: abc123" in text
    written = "".join(p.read_text() for p in (tmp_path / "out").iterdir())
    assert "credit_read_statement" not in written and "said" not in written
