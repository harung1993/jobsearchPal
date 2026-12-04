"""Weekly facts check, part 4b: what Harun's reaction means, and when it is safe to ship (2026-12-04)."""
from datetime import datetime, timedelta

from tools.facts_weekly.decide import decide

NOW = datetime(2026, 12, 10, 12, 0)
PENDING = {"pr": 120, "head": "abc1234", "msg": "m1", "asked": (NOW - timedelta(hours=5)).isoformat(),
           "reminded": False, "waiting_for": "batch", "last_run": (NOW - timedelta(days=3)).isoformat()}
PR = {"head": "abc1234", "state": "open", "merged": False}
LIVE = {"jsp_main": "m0", "jsp_demo": "m0", "site_main": "s0", "site_prod": "s0", "batch_base": "m0"}
OK, NO = {"✅": 1}, {"❌": 1}


def test_wait_then_remind_once():
    assert decide(PENDING, {}, PR, LIVE, NOW) == "wait"
    old = PENDING | {"asked": (NOW - timedelta(days=3, minutes=1)).isoformat()}
    assert decide(old, {}, PR, LIVE, NOW) == "remind"
    assert decide(old | {"reminded": True}, {}, PR, LIVE, NOW) == "wait"


def test_no_wins():
    assert decide(PENDING, NO, PR, LIVE, NOW) == "close"
    assert decide(PENDING, OK | NO, PR, LIVE, NOW) == "close"


def test_yes_ships_only_what_harun_saw():
    assert decide(PENDING, OK, PR, LIVE, NOW) == "ship"
    assert decide(PENDING, OK, PR | {"head": "def5678"}, LIVE, NOW) == "void"
    assert decide(PENDING, OK, PR | {"state": "closed"}, LIVE, NOW) == "void"


def test_other_work_waiting_asks_first():
    for k, v in (("jsp_main", "m1"), ("jsp_demo", "old"), ("site_prod", "s-old")):
        assert decide(PENDING, OK, PR, LIVE | {k: v}, NOW) == "ask_other_work"
    other = PENDING | {"waiting_for": "other_work"}
    assert decide(other, OK, PR, LIVE | {"site_prod": "s-old"}, NOW) == "ship"


def test_nothing_pending_waits():
    assert decide({"last_run": PENDING["last_run"]}, {}, None, LIVE, NOW) == "wait"


def test_missed_monday_alerts_once():
    stale = {"last_run": (NOW - timedelta(days=8, hours=1)).isoformat()}
    assert decide(stale, {}, None, LIVE, NOW) == "missed_run"
    assert decide(stale | {"missed_alerted": stale["last_run"]}, {}, None, LIVE, NOW) == "wait"


def test_a_ship_in_progress_is_left_alone():
    assert decide(PENDING | {"shipping": True}, OK, PR | {"head": "moved"}, LIVE, NOW) == "wait"


def test_a_failed_ship_waits_for_a_person_unless_closed():
    failed = PENDING | {"failed": True}
    assert decide(failed, OK, PR, LIVE, NOW) == "wait"
    assert decide(failed, {}, PR, LIVE, NOW + timedelta(days=5)) == "wait"
    assert decide(failed, NO, PR, LIVE, NOW) == "close"
