import copy

import pytest

from jot_to_notion.config import ConfigError, expand, field_key, validate_routes


def test_shipped_routes_are_valid(routes):
    assert {r["name"] for r in routes} == {"expense", "movie", "todo"}


def test_field_key(routes_by_name):
    assert field_key(routes_by_name["expense"], "Payment Method") == "expense__payment_method"


@pytest.mark.parametrize("change, message", [
    (lambda r: r.update(name="Bad Name"), "lowercase"),
    (lambda r: r.update(name="unknown"), "reserved"),
    (lambda r: r.pop("database"), "needs 'database'"),
    (lambda r: r["fields"]["Expense"].update(type="text"), "type must be"),
    (lambda r: r["fields"]["Category"].pop("options"), "needs 'options'"),
    (lambda r: r["fields"]["Amount"].update(type="title"), "exactly one field of type 'title'"),
    (lambda r: r.setdefault("fixed", {}).update(Status={"type": "select"}), "fixed property"),
])
def test_invalid_routes(routes_by_name, change, message):
    route = copy.deepcopy(routes_by_name["expense"])
    change(route)
    with pytest.raises(ConfigError, match=message):
        validate_routes([route])


def test_duplicate_route_names(routes_by_name):
    with pytest.raises(ConfigError, match="used twice"):
        validate_routes([routes_by_name["todo"], routes_by_name["todo"]])


def test_expand(note, monkeypatch):
    monkeypatch.setenv("USER_ID", "u-42")
    assert expand("{captured}", note) == "2026-11-24"
    assert expand("from {note}", note) == "from spent 450 on swiggy via upi"
    assert expand("${USER_ID}", note) == "u-42"
    assert expand(5, note) == 5
