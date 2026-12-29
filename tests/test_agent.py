"""KinPilot tests. Author: Aryanmouli Cherupalli."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
from agent import blank_state, handle  # noqa: E402

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def run(state, command, now=NOW):
    return handle(state, command, now=now)


def with_family():
    state = blank_state()
    run(state, "add member Maya sister birthday 1998-03-14")
    run(state, "add member Dad birthday January 5, 1965")
    run(state, "add member Mom birthday January 20")
    return state


def test_add_member_iso_birthday_turning_age():
    state = blank_state()
    result = run(state, "add member Maya sister birthday 1998-03-14")
    assert "Added Maya (sister)" in result["reply"]
    assert "March 14" in result["reply"]
    assert "turning 29" in result["reply"]


def test_add_member_named_birthday_no_year():
    state = blank_state()
    result = run(state, "add member Mom birthday January 20")
    assert "January 20" in result["reply"]
    assert "turning" not in result["reply"]


def test_duplicate_member_refused():
    state = with_family()
    result = run(state, "add member Maya cousin")
    assert "already in your family list" in result["reply"]
    assert len(state["members"]) == 3


def test_bad_birthday_refused_nothing_saved():
    state = blank_state()
    result = run(state, "add member Zoe birthday 2026-02-30")
    assert "could not read that birthday" in result["reply"]
    assert state["members"] == []


def test_birthdays_soonest_first():
    state = with_family()
    reply = run(state, "birthdays")["reply"]
    assert reply.index("Dad") < reply.index("Mom") < reply.index("Maya")
    assert "in 7 days" in reply


def test_when_is_birthday():
    state = with_family()
    reply = run(state, "when is Maya birthday")["reply"]
    assert "2027-03-14" in reply


def test_members_and_detail():
    state = with_family()
    assert "Family members (3)" in run(state, "members")["reply"]
    run(state, "note for Maya likes jasmine tea")
    detail = run(state, "member Maya")["reply"]
    assert "jasmine tea" in detail
    assert "Last contact: none logged yet" in detail


def test_remove_member():
    state = with_family()
    assert "Removed Mom" in run(state, "remove member Mom")["reply"]
    assert len(state["members"]) == 2
    assert "Nothing removed" in run(state, "remove member Zoe")["reply"]


def test_events_add_list_duplicate():
    state = blank_state()
    result = run(state, "add event family dinner on 2027-01-05")
    assert "in 7 days" in result["reply"]
    dup = run(state, "add event family dinner on 2027-01-05")
    assert "already saved" in dup["reply"]
    assert "Upcoming events" in run(state, "events")["reply"]


def test_event_bad_date_refused():
    state = blank_state()
    result = run(state, "add event party on 2027-13-01")
    assert "does not exist" in result["reply"]
    assert state["events"] == []


def test_gift_idea_budget_and_bought():
    state = with_family()
    result = run(state, "gift idea for Maya sketchbook budget 40")
    assert "Nothing was bought" in result["reply"]
    run(state, "gift idea for Dad chess set budget 60")
    listing = run(state, "gifts")["reply"]
    assert "Open gift budget total: 100" in listing
    run(state, "bought gift 1")
    assert "already marked bought" in run(state, "bought gift 1")["reply"]
    assert "Open gift budget total: 60" in run(state, "gifts")["reply"]


def test_gift_for_unknown_member_refused():
    state = with_family()
    result = run(state, "gift idea for Zoe scarf")
    assert "No member named Zoe" in result["reply"]
    assert state["gifts"] == []


def test_gift_budget_against_remembered():
    state = with_family()
    run(state, "remember gift budget is 50")
    run(state, "gift idea for Maya sketchbook budget 40")
    reply = run(state, "gift budget")["reply"]
    assert "10 left" in reply


def test_assign_and_done_task():
    state = with_family()
    result = run(state, "assign task buy flowers to Maya")
    assert "No message was sent" in result["reply"]
    assert "buy flowers (Maya)" in run(state, "tasks")["reply"]
    assert "Done: task #1" in run(state, "done task 1")["reply"]
    assert "All clear" in run(state, "tasks")["reply"]


def test_call_cadence():
    state = with_family()
    reply = run(state, "who should I call")["reply"]
    assert "no contact logged yet" in reply
    run(state, "called Maya")
    run(state, "messaged Dad")
    run(state, "visited Mom")
    assert "Nobody is overdue" in run(state, "who should I call")["reply"]
    later = NOW + timedelta(days=15)
    reply = run(state, "who should I call", now=later)["reply"]
    assert "15 days ago" in reply


def test_cadence_preference():
    state = with_family()
    run(state, "remember call cadence is 7 days")
    run(state, "called Maya")
    run(state, "called Dad")
    run(state, "called Mom")
    later = NOW + timedelta(days=8)
    assert "cadence 7 days" in run(state, "who should I call",
                                   now=later)["reply"]


def test_notes():
    state = with_family()
    run(state, "note for Dad prefers morning calls")
    assert "morning calls" in run(state, "notes for Dad")["reply"]
    assert "No notes saved for Mom" in run(state, "notes for Mom")["reply"]


def test_important_dates_years():
    state = blank_state()
    run(state, "important date parents anniversary 2015-06-20")
    reply = run(state, "important dates")["reply"]
    assert "2027-06-20" in reply
    assert "12 years since 2015-06-20" in reply


def test_memory_view_and_clear_gated():
    state = blank_state()
    run(state, "remember gift budget is 200")
    assert "gift budget is 200" in run(state, "what do you remember")["reply"]
    result = run(state, "forget everything")
    assert "Approval #1 needed" in result["reply"]
    assert state["preferences"] != {}
    run(state, "reject 1")
    assert state["preferences"] != {}
    run(state, "forget everything")
    run(state, "approve 2")
    assert state["preferences"] == {}


def test_delete_all_members_approval_flow():
    state = with_family()
    run(state, "delete all members")
    assert len(state["members"]) == 3
    assert "Waiting for your yes" in run(state, "approvals")["reply"]
    run(state, "snooze approval 1")
    run(state, "edit approval 1 checked twice")
    result = run(state, "approve 1")
    assert "Deleted all 3 family members" in result["reply"]
    assert state["members"] == []


def test_approval_expiry():
    state = with_family()
    run(state, "delete all events")
    later = NOW + timedelta(hours=49)
    result = run(state, "approve 1", now=later)
    assert "already expired" in result["reply"]


def test_reminders_and_follow_ups():
    state = blank_state()
    run(state, "remind me tomorrow to call Dad")
    assert "2026-12-30" in run(state, "reminders")["reply"]
    run(state, "done reminder 1")
    assert "No open reminders" in run(state, "reminders")["reply"]
    run(state, "follow up on school forms")
    assert "school forms" in run(state, "follow ups")["reply"]
    run(state, "resolve follow up 1")
    assert "No open follow ups" in run(state, "follow ups")["reply"]


def test_briefing_contents():
    state = with_family()
    run(state, "add event family dinner on 2027-01-05")
    run(state, "assign task buy flowers to Maya")
    reply = run(state, "briefing")["reply"]
    assert "Members saved: 3" in reply
    assert "Birthdays in the next 30 days" in reply
    assert "family dinner" in reply
    assert "Open shared tasks: 1" in reply
    assert "Worth a call" in reply


def test_offline_demo_labelled(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    state = blank_state()
    result = run(state, "what is the capital of France")
    assert "Offline demo mode" in result["reply"]


def test_fake_key_falls_back(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    state = blank_state()
    result = run(state, "tell me a story")
    assert "Offline demo mode" in result["reply"]


def test_help_and_voice():
    state = blank_state()
    assert "KinPilot commands" in run(state, "help")["reply"]
    assert "typed input always works" in run(state, "voice")["reply"]
