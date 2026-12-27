"""The hash-linked log catches tampering and says where."""

import pytest

from vouch.core.activity_log import append_entry, verify_log


@pytest.fixture
def log():
    entries = []
    for number in range(4):
        append_entry(entries, "hub", "offer", "top ranked", {"score": 57.1, "n": number}, number)
    return entries


def test_untouched_log_passes(log):
    assert verify_log(log).ok
    assert verify_log([]).ok


@pytest.mark.parametrize("field, value", [("reason", "changed"), ("actor", "x"),
                                          ("details", {}), ("time_ms", 99)])
def test_edited_entry_is_named(log, field, value):
    log[2][field] = value
    check = verify_log(log)
    assert not check.ok and check.broken_index == 2


def test_removed_entry_is_named(log):
    del log[1]
    assert verify_log(log).broken_index == 1


def test_reordered_entries_are_named(log):
    log[1], log[2] = log[2], log[1]
    assert verify_log(log).broken_index == 1


def test_deleted_ending_needs_the_saved_hash(log):
    saved = log[-1]["hash"]
    del log[-1]
    assert verify_log(log).ok  # the known gap
    assert not verify_log(log, saved).ok


def test_saved_hash_still_passes_after_more_entries(log):
    saved = log[-1]["hash"]
    append_entry(log, "hub", "done", "finished", {}, 5)
    assert verify_log(log, saved).ok


def test_changing_the_callers_data_later_does_not_break_the_log():
    entries, details = [], {"score": 1}
    append_entry(entries, "hub", "offer", "why", details, 0)
    details["score"] = 2
    assert verify_log(entries).ok
