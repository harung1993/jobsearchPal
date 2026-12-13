"""Interview practice (2026-12-13): a sourced question bank, questions from the roles applied to, a ten-minute session,
stories kept, minutes on the plan. No AI unless the person turned chat on (feedback, a separate step)."""
import re
from datetime import date, timedelta

import pytest

from autoapply import practice
from autoapply.config import Settings
from autoapply.db import DB

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
WED = date(2026, 12, 16)


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def s(tmp_path):
    return Settings(root=tmp_path, profile={"first_name": "Alex"}, raw={"data_dir": str(tmp_path / "data")})


def test_bank_is_sourced_and_unique():
    qs = practice.bank()
    assert len(qs) >= 10 and len({q["id"] for q in qs}) == len(qs)
    for q in qs:
        assert q["kind"] in ("traditional", "behavioral", "situational"), q["id"]
        assert q["text"].endswith(("?", ".")) and len(q["tip"]) < 160, q["id"]
        assert str(q["source"]["url"]).startswith("https://") and q["source"]["checked"], q["id"]
        assert not EMOJI.search(q["text"] + q["tip"]), q["id"]
