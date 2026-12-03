import pytest

from jot_to_notion import router
from jot_to_notion.router import build_page, clean, review_reason


def test_build_expense(routes_by_name, note):
    action = {"kind": "expense", "expense__expense": "swiggy", "expense__amount": 450,
              "expense__payment_method": "upi", "expense__category": "Food & Dining"}
    props, label = build_page(routes_by_name["expense"], action, note)
    assert props["Expense"] == {"title": [{"text": {"content": "Swiggy"}}]}
    assert props["Amount"] == {"number": 450.0}
    assert props["Payment Method"] == {"select": {"name": "UPI"}}  # matched case-insensitively
    assert props["Type"] == {"select": {"name": "Expense"}}  # default
    assert props["Date"] == {"date": {"start": "2026-11-24"}}  # {captured} default
    assert label == "Expense: Swiggy 450"


def test_missing_required_field_raises(routes_by_name, note):
    with pytest.raises(ValueError, match="without Amount"):
        build_page(routes_by_name["expense"], {"kind": "expense", "expense__expense": "Lunch"}, note)


def test_title_falls_back_to_note_text(routes_by_name, note):
    props, _ = build_page(routes_by_name["todo"], {"kind": "todo"}, note)
    assert props["Task"]["title"][0]["text"]["content"] == "Spent 450 on swiggy via upi"
    assert props["Status"] == {"select": {"name": "To do"}}  # fixed value


def test_bad_values_are_dropped(routes_by_name, note):
    action = {"kind": "todo", "todo__task": "Call dentist", "todo__due": "friday", "todo__priority": "urgent"}
    props, _ = build_page(routes_by_name["todo"], action, note)
    assert "Due" not in props  # not a date
    assert props["Priority"] == {"select": {"name": "Medium"}}  # unknown option -> default


@pytest.mark.parametrize("spec, value, expected", [
    ({"type": "number"}, "12.5", 12.5),
    ({"type": "number"}, "abc", None),
    ({"type": "date"}, "2026-01-31", "2026-01-31"),
    ({"type": "multi_select", "options": ["A", "B"]}, ["a", "c"], ["A"]),
    ({"type": "rich_text"}, "", None),
])
def test_clean(spec, value, expected):
    assert clean(spec, value) == expected


@pytest.mark.parametrize("actions, expected", [
    ([], "The model returned nothing for this note"),
    ([{"kind": "unknown", "confidence": 1}], "Couldn't tell what this is"),
    ([{"kind": "expense", "confidence": 1, "review_reason": "Amount in USD"}], "Amount in USD"),
    ([{"kind": "todo", "confidence": 0.3}], "Unsure (todo, confidence 0.30)"),
    ([{"kind": "todo", "confidence": 0.9}], None),
])
def test_review_reason(routes_by_name, actions, expected):
    assert review_reason(actions, routes_by_name) == expected


def test_process_is_all_or_nothing(routes, note, monkeypatch):
    created, marked = [], []
    monkeypatch.setattr(router.notion, "create_page", lambda db, props: created.append(props) or {"url": "u"})
    monkeypatch.setattr(router.notion, "mark", lambda *args: marked.append(args))
    monkeypatch.setenv("TODOS_DB_ID", "todos")
    monkeypatch.setenv("WATCHLIST_DB_ID", "watch")
    notes = [note, {**note, "id": "page-2", "text": "call mom, watch dune"}]
    actions = [
        {"note": 0, "kind": "expense", "confidence": 0.9, "expense__amount": 20, "review_reason": "Amount in USD"},
        {"note": 1, "kind": "todo", "confidence": 0.9, "todo__task": "Call mom"},
        {"note": 1, "kind": "movie", "confidence": 0.9, "movie__title": "Dune"},
    ]
    counts, lines = router.process(notes, actions, routes, dry_run=False)
    assert counts == {"Done": 1, "Needs review": 1, "Error": 0}
    assert len(created) == 2
    assert [m[1] for m in marked] == ["Needs review", "Done"]
    assert lines == ["Needs review: spent 450 on swiggy via upi (Amount in USD)", "Todo: Call mom", "Watchlist: Dune"]


def test_dry_run_writes_nothing(routes, note, monkeypatch):
    monkeypatch.setattr(router.notion, "create_page", lambda *a: pytest.fail("wrote to Notion"))
    monkeypatch.setattr(router.notion, "mark", lambda *a: pytest.fail("wrote to Notion"))
    action = {"note": 0, "kind": "todo", "confidence": 0.9, "todo__task": "Call mom"}
    counts, _ = router.process([note], [action], routes, dry_run=True)
    assert counts["Done"] == 1
