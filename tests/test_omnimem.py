from datetime import UTC, datetime

import pytest

from memtech.dmm.omnimem import FlatMemory


def _iso(raw: str, fmt: str) -> str:
    return datetime.strptime(raw, fmt).replace(tzinfo=UTC).isoformat()


@pytest.mark.parametrize(
    ("bench", "raw", "parse", "expected"),
    [
        ("lme", "2023/05/20 (Sat) 02:21", "%Y/%m/%d (%a) %H:%M", "2023/05/20 (Sat) 02:21"),
        ("beam", "March-05-2024", "%B-%d-%Y", "March 05 2024"),
        ("locomo", "1:56 pm on 8 May, 2023", "%I:%M %p on %d %B, %Y", "1:56 pm on 8 May, 2023"),
        (
            "locomo",
            "10:04 am on 19 December, 2023",
            "%I:%M %p on %d %B, %Y",
            "10:04 am on 19 December, 2023",
        ),
    ],
)
def test_dates_come_back_in_the_benchmark_format(tmp_path, bench, raw, parse, expected):
    mem = FlatMemory(tmp_path, bench)
    mem.add([{"role": "user", "content": "x", "chat_time": _iso(raw, parse)}], "u", "session_1")
    assert mem.items(mem._sessions("u"))[0].date == expected


def test_locomo_sessions_follow_their_number(tmp_path):
    mem = FlatMemory(tmp_path, "locomo")
    for key in ("session_10", "session_2"):
        mem.add([{"role": "user", "content": key, "chat_time": None}], "u", key)
    assert [it.text for it in mem.items(mem._sessions("u"))] == ["session_2", "session_10"]


def test_user_turns_carry_their_reply_and_lose_beam_markers(tmp_path):
    mem = FlatMemory(tmp_path, "beam")
    msgs = [
        {"role": "user", "content": "plan the trip ->-> 1,2"},
        {"role": "assistant", "content": "here is a plan"},
        {"role": "user", "content": "thanks"},
    ]
    mem.add(msgs, "u")
    items = mem.items(mem._sessions("u"))
    assert [(it.text, it.reply) for it in items] == [
        ("plan the trip", "here is a plan"),
        ("thanks", ""),
    ]
