from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from jot_to_notion.config import load_routes


@pytest.fixture
def routes():
    return load_routes()  # the repo's routes.json, so the shipped config is tested too


@pytest.fixture
def routes_by_name(routes):
    return {r["name"]: r for r in routes}


@pytest.fixture
def note():
    return {"id": "page-1", "text": "spent 450 on swiggy via upi",
            "captured": datetime(2026, 11, 24, 18, 0, tzinfo=ZoneInfo("Asia/Kolkata"))}
