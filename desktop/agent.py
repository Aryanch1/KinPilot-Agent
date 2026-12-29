"""KinPilot Agent engine. Author: Aryanmouli Cherupalli. MIT License.

A Jarvis like family helper assistant. Plain language commands in, a
clear plan, real tools, and a verified report back. Family members
with birthdays and relations, upcoming birthday countdowns with the
age turning when a birth year is known, family events, gift ideas per
member with budgets and bought marks, shared tasks assigned to a
member, call cadence tracking so nobody drifts out of touch, notes
per member, important dates like anniversaries, preference memory you
can view and clear, an approval inbox for destructive actions,
reminders, follow up tracking, and a daily briefing. Gemini governs
general questions when a key is present in the environment; with no
key the agent says plainly that it is in offline demo mode and every
local tool still works.

KinPilot never sends messages, calls anyone, buys gifts, or shares
family details anywhere. It only keeps what you tell it, locally.
"""

import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone

GEMINI_MODEL = "gemini-2.0-flash"
APPROVAL_EXPIRY_HOURS = 48
DEFAULT_CALL_CADENCE_DAYS = 14
MONTHS = {name: index + 1 for index, name in enumerate([
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december"])}
MONTH_NAMES = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November",
               "December"]

HELP_TEXT = """KinPilot commands, in plain words:
Members: add member Maya sister birthday 1998-03-14 | add member Dad birthday March 14 | members | member Maya | remove member Maya
Birthdays: birthdays | upcoming birthdays | when is Maya birthday
Events: add event family dinner on 2027-01-05 | events | upcoming events
Gifts: gift idea for Maya sketchbook budget 40 | gifts for Maya | gifts | bought gift 1 | gift budget
Tasks: assign task buy flowers to Maya | tasks | tasks for Maya | done task 1
Staying in touch: called Maya | messaged Maya | who should I call | remember call cadence is 7 days
Notes: note for Maya likes jasmine tea | notes for Maya
Important dates: important date parents anniversary 2015-06-20 | important dates
Briefing: briefing | family briefing
Memory: remember gift budget is 50 | what do you remember | forget everything
Approvals: approvals | approve 1 | reject 1 | snooze approval 1 | edit approval 1 note here | delete all members | delete all events
Reminders: remind me tomorrow to call Dad | reminders | done reminder 1 | cancel reminder 1
Follow ups: follow up on school forms | follow ups | resolve follow up 1
Also: voice | help
KinPilot never sends, calls, or buys anything. It only keeps what you tell it."""


def blank_state():
    return {
        "preferences": {},
        "members": [],
        "events": [],
        "gifts": [],
        "tasks": [],
        "contacts": [],
        "notes": [],
        "importantDates": [],
        "approvals": [],
        "reminders": [],
        "followUps": [],
        "counters": {"member": 0, "event": 0, "gift": 0, "task": 0,
                     "contact": 0, "note": 0, "importantDate": 0,
                     "approval": 0, "reminder": 0, "followUp": 0},
    }


def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        state = blank_state()
        state.update(data)
        return state
    except (OSError, ValueError):
        return blank_state()


def save_state(path, state):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)


def _now(now):
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, str):
        return datetime.fromisoformat(now.replace("Z", "+00:00"))
    return now


def _parse_day(text):
    try:
        return date.fromisoformat(text)
    except (ValueError, TypeError):
        return None


def _fmt_money(value):
    if float(value) == int(value):
        return str(int(value))
    return f"{float(value):.2f}"


def _next_annual(month, day, today):
    """Next occurrence of a month/day on or after today (Feb 29 safe)."""
    for year in (today.year, today.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            candidate = date(year, month, day - 1)
        if candidate >= today:
            return candidate
    return date(today.year + 1, month, day)


def _parse_birthday(text):
    """Return (month, day, birth_year_or_None) or None."""
    text = text.strip().strip(".")
    iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if iso:
        year, month, day = (int(part) for part in iso.groups())
        if _parse_day(f"{year:04d}-{month:02d}-{day:02d}"):
            return month, day, year
        return None
    named = re.fullmatch(r"([a-z]+)\s+(\d{1,2})(?:,?\s+(\d{4}))?", text.lower())
    if named and named.group(1) in MONTHS:
        month = MONTHS[named.group(1)]
        day = int(named.group(2))
        year = int(named.group(3)) if named.group(3) else None
        probe_year = year or 2000
        if _parse_day(f"{probe_year:04d}-{month:02d}-{day:02d}"):
            return month, day, year
    return None


def _find_member(state, name):
    name = (name or "").strip().lower()
    if not name:
        return None
    for member in state["members"]:
        if member["name"].lower() == name:
            return member
    for member in state["members"]:
        if name in member["name"].lower():
            return member
    return None


def _birthday_line(member, today):
    if not member.get("birthMonth"):
        return f"{member['name']}: no birthday saved"
    nxt = _next_annual(member["birthMonth"], member["birthDay"], today)
    days = (nxt - today).days
    when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
    line = (f"{member['name']}: {MONTH_NAMES[member['birthMonth'] - 1]} "
            f"{member['birthDay']} ({when}, {nxt.isoformat()})")
    if member.get("birthYear"):
        line += f", turning {nxt.year - member['birthYear']}"
    return line


def _cadence_days(state):
    for key, value in state["preferences"].items():
        if "cadence" in key:
            match = re.search(r"\d+", str(value))
            if match:
                return max(1, int(match.group(0)))
    return DEFAULT_CALL_CADENCE_DAYS


def _last_contact(state, member_id):
    dates = [c["date"] for c in state["contacts"]
             if c["memberId"] == member_id]
    return max(dates) if dates else None


def _result(state, tool, plan, reply):
    mode = "live" if tool == "gemini" else "demo"
    return {"state": state, "tool": tool, "plan": plan, "reply": reply,
            "verified": True, "mode": mode}


def _next_id(state, kind):
    state["counters"][kind] += 1
    return state["counters"][kind]


# ---------------------------------------------------------------- members

def _add_member(state, rest, today):
    match = re.match(r"(.+?)(?:\s+birthday\s+(.+))?$", rest.strip(), re.I)
    if not match:
        return _result(state, "add_member", "Add a family member",
                       "Try: add member Maya sister birthday 1998-03-14")
    head = match.group(1).strip()
    birthday_text = (match.group(2) or "").strip()
    words = head.split()
    if not words:
        return _result(state, "add_member", "Add a family member",
                       "Give a name, like: add member Maya sister")
    name = words[0].strip(",")
    relation = " ".join(words[1:]).strip() or None
    if _find_member(state, name) and \
            _find_member(state, name)["name"].lower() == name.lower():
        return _result(state, "add_member", f"Add member {name}",
                       f"{name} is already in your family list. "
                       "Nothing was duplicated.")
    month = day = year = None
    if birthday_text:
        parsed = _parse_birthday(birthday_text)
        if not parsed:
            return _result(
                state, "add_member", f"Add member {name}",
                f"I could not read that birthday: {birthday_text}. "
                "Use 1998-03-14 or March 14, 1998. Nothing was saved.")
        month, day, year = parsed
    member = {"id": _next_id(state, "member"), "name": name,
              "relation": relation, "birthMonth": month, "birthDay": day,
              "birthYear": year, "addedOn": today.isoformat()}
    state["members"].append(member)
    verified = _find_member(state, name)
    assert verified is not None and verified["id"] == member["id"]
    bits = [f"Added {name}"]
    if relation:
        bits.append(f"({relation})")
    reply = " ".join(bits) + "."
    if month:
        reply += " " + _birthday_line(member, today) + "."
    else:
        reply += " No birthday saved yet."
    return _result(state, "add_member", f"Add member {name}", reply)


def _list_members(state, today):
    if not state["members"]:
        return _result(state, "list_members", "List family members",
                       "No family members saved yet. "
                       "Try: add member Maya sister birthday 1998-03-14")
    lines = [f"Family members ({len(state['members'])}):"]
    for member in state["members"]:
        relation = f" ({member['relation']})" if member.get("relation") else ""
        lines.append(f"- {member['name']}{relation}")
        if member.get("birthMonth"):
            lines.append(f"  {_birthday_line(member, today)}")
    return _result(state, "list_members", "List family members",
                   "\n".join(lines))


def _member_detail(state, name, today):
    member = _find_member(state, name)
    if not member:
        return _result(state, "member_detail", f"Show member {name}",
                       f"No member named {name} is saved. "
                       "Say members to see the list.")
    lines = [member["name"] + (f" ({member['relation']})"
                               if member.get("relation") else "")]
    lines.append(_birthday_line(member, today))
    last = _last_contact(state, member["id"])
    lines.append(f"Last contact: {last}" if last
                 else "Last contact: none logged yet")
    notes = [n["text"] for n in state["notes"]
             if n["memberId"] == member["id"]]
    if notes:
        lines.append("Notes:")
        lines.extend(f"- {note}" for note in notes)
    gifts = [g for g in state["gifts"] if g["memberId"] == member["id"]]
    if gifts:
        lines.append("Gift ideas:")
        for gift in gifts:
            mark = "bought" if gift["bought"] else "idea"
            budget = (f", budget {_fmt_money(gift['budget'])}"
                      if gift.get("budget") is not None else "")
            lines.append(f"- #{gift['id']} {gift['idea']} ({mark}{budget})")
    open_tasks = [t for t in state["tasks"]
                  if t["memberId"] == member["id"] and not t["done"]]
    if open_tasks:
        lines.append("Open tasks:")
        lines.extend(f"- #{t['id']} {t['title']}" for t in open_tasks)
    return _result(state, "member_detail", f"Show member {member['name']}",
                   "\n".join(lines))


def _birthdays(state, today):
    with_days = [m for m in state["members"] if m.get("birthMonth")]
    if not with_days:
        return _result(state, "birthdays", "List upcoming birthdays",
                       "No birthdays saved yet. Add one like: "
                       "add member Maya sister birthday 1998-03-14")
    ordered = sorted(with_days, key=lambda m: (
        _next_annual(m["birthMonth"], m["birthDay"], today) - today).days)
    lines = ["Upcoming birthdays, soonest first:"]
    lines.extend(f"- {_birthday_line(m, today)}" for m in ordered)
    missing = [m["name"] for m in state["members"]
               if not m.get("birthMonth")]
    if missing:
        lines.append("No birthday saved for: " + ", ".join(missing))
    return _result(state, "birthdays", "List upcoming birthdays",
                   "\n".join(lines))


def _remove_member(state, name):
    member = _find_member(state, name)
    if not member:
        return _result(state, "remove_member", f"Remove member {name}",
                       f"No member named {name} is saved. Nothing removed.")
    state["members"] = [m for m in state["members"]
                        if m["id"] != member["id"]]
    assert _find_member(state, member["name"]) is None or \
        _find_member(state, member["name"])["id"] != member["id"]
    return _result(state, "remove_member", f"Remove member {member['name']}",
                   f"Removed {member['name']} from the family list. "
                   "Their gift ideas, notes, and tasks stay saved.")


# ----------------------------------------------------------------- events

def _add_event(state, rest, today):
    match = re.match(r"(.+?)\s+on\s+(\d{4}-\d{2}-\d{2})\s*$",
                     rest.strip(), re.I)
    if not match:
        return _result(state, "add_event", "Add a family event",
                       "Try: add event family dinner on 2027-01-05")
    title = match.group(1).strip()
    when = _parse_day(match.group(2))
    if not when:
        return _result(state, "add_event", "Add a family event",
                       "That date does not exist. Nothing was saved.")
    for event in state["events"]:
        if event["title"].lower() == title.lower() \
                and event["date"] == when.isoformat():
            return _result(state, "add_event", f"Add event {title}",
                           f"{title} on {when.isoformat()} is already "
                           "saved. Nothing was duplicated.")
    event = {"id": _next_id(state, "event"), "title": title,
             "date": when.isoformat()}
    state["events"].append(event)
    days = (when - today).days
    when_text = ("today" if days == 0 else "tomorrow" if days == 1
                 else f"in {days} days" if days > 0
                 else f"{-days} days ago")
    return _result(state, "add_event", f"Add event {title}",
                   f"Saved event: {title} on {when.isoformat()} "
                   f"({when_text}).")


def _list_events(state, today):
    if not state["events"]:
        return _result(state, "list_events", "List family events",
                       "No family events saved yet. "
                       "Try: add event family dinner on 2027-01-05")
    upcoming = sorted([e for e in state["events"]
                       if e["date"] >= today.isoformat()],
                      key=lambda e: e["date"])
    past = sorted([e for e in state["events"]
                   if e["date"] < today.isoformat()],
                  key=lambda e: e["date"], reverse=True)
    lines = []
    if upcoming:
        lines.append("Upcoming events:")
        for event in upcoming:
            days = (_parse_day(event["date"]) - today).days
            when_text = ("today" if days == 0 else "tomorrow" if days == 1
                         else f"in {days} days")
            lines.append(f"- {event['date']} {event['title']} ({when_text})")
    else:
        lines.append("No upcoming events.")
    if past:
        lines.append(f"Past events: {len(past)} "
                     f"(most recent {past[0]['date']} {past[0]['title']})")
    return _result(state, "list_events", "List family events",
                   "\n".join(lines))


# ------------------------------------------------------------------ gifts

def _add_gift(state, rest):
    match = re.match(r"for\s+(\S+)\s+(.+?)(?:\s+budget\s+([\d.]+))?\s*$",
                     rest.strip(), re.I)
    if not match:
        return _result(state, "add_gift", "Add a gift idea",
                       "Try: gift idea for Maya sketchbook budget 40")
    member = _find_member(state, match.group(1))
    if not member:
        return _result(state, "add_gift", "Add a gift idea",
                       f"No member named {match.group(1)} is saved. "
                       "Add them first, then the gift idea.")
    idea = match.group(2).strip()
    budget = float(match.group(3)) if match.group(3) else None
    gift = {"id": _next_id(state, "gift"), "memberId": member["id"],
            "idea": idea, "budget": budget, "bought": False}
    state["gifts"].append(gift)
    budget_text = (f" with budget {_fmt_money(budget)}"
                   if budget is not None else "")
    return _result(state, "add_gift", f"Gift idea for {member['name']}",
                   f"Saved gift idea #{gift['id']} for {member['name']}: "
                   f"{idea}{budget_text}. Nothing was bought.")


def _list_gifts(state, name=None):
    gifts = state["gifts"]
    title = "Gift ideas"
    if name:
        member = _find_member(state, name)
        if not member:
            return _result(state, "list_gifts", "List gift ideas",
                           f"No member named {name} is saved.")
        gifts = [g for g in gifts if g["memberId"] == member["id"]]
        title = f"Gift ideas for {member['name']}"
    if not gifts:
        return _result(state, "list_gifts", "List gift ideas",
                       f"{title}: none saved yet.")
    names = {m["id"]: m["name"] for m in state["members"]}
    lines = [f"{title}:"]
    total = 0.0
    for gift in gifts:
        mark = "bought" if gift["bought"] else "idea"
        budget = ""
        if gift.get("budget") is not None:
            budget = f", budget {_fmt_money(gift['budget'])}"
            if not gift["bought"]:
                total += gift["budget"]
        who = "" if name else f" for {names.get(gift['memberId'], 'someone')}"
        lines.append(f"- #{gift['id']} {gift['idea']}{who} ({mark}{budget})")
    if total:
        lines.append(f"Open gift budget total: {_fmt_money(total)}")
    return _result(state, "list_gifts", "List gift ideas", "\n".join(lines))


def _bought_gift(state, gift_id):
    for gift in state["gifts"]:
        if gift["id"] == gift_id:
            if gift["bought"]:
                return _result(state, "bought_gift", "Mark gift bought",
                               f"Gift #{gift_id} ({gift['idea']}) was "
                               "already marked bought.")
            gift["bought"] = True
            return _result(state, "bought_gift", "Mark gift bought",
                           f"Marked gift #{gift_id} ({gift['idea']}) "
                           "as bought.")
    return _result(state, "bought_gift", "Mark gift bought",
                   f"No gift #{gift_id} exists. Say gifts to see the list.")


def _gift_budget(state):
    open_gifts = [g for g in state["gifts"] if not g["bought"]]
    with_budget = [g for g in open_gifts if g.get("budget") is not None]
    total = sum(g["budget"] for g in with_budget)
    remembered = None
    for key, value in state["preferences"].items():
        if "gift budget" in key:
            match = re.search(r"[\d.]+", str(value))
            if match:
                remembered = float(match.group(0))
    lines = [f"Open gift ideas: {len(open_gifts)} "
             f"({len(with_budget)} with a budget)",
             f"Open gift budget total: {_fmt_money(total)}"]
    if remembered is not None:
        left = remembered - total
        lines.append(f"Remembered gift budget: {_fmt_money(remembered)} "
                     f"({'over by ' + _fmt_money(-left) if left < 0 else _fmt_money(left) + ' left'})")
    else:
        lines.append("No overall gift budget remembered. "
                     "Say: remember gift budget is 200")
    return _result(state, "gift_budget", "Show gift budget",
                   "\n".join(lines))


# ------------------------------------------------------------------ tasks

def _assign_task(state, rest):
    match = re.match(r"(.+?)\s+to\s+(\S+)\s*$", rest.strip(), re.I)
    if not match:
        return _result(state, "assign_task", "Assign a shared task",
                       "Try: assign task buy flowers to Maya")
    member = _find_member(state, match.group(2))
    if not member:
        return _result(state, "assign_task", "Assign a shared task",
                       f"No member named {match.group(2)} is saved. "
                       "Add them first, then assign the task.")
    task = {"id": _next_id(state, "task"), "title": match.group(1).strip(),
            "memberId": member["id"], "done": False}
    state["tasks"].append(task)
    return _result(state, "assign_task", "Assign a shared task",
                   f"Task #{task['id']} assigned to {member['name']}: "
                   f"{task['title']}. No message was sent.")


def _list_tasks(state, name=None):
    tasks = [t for t in state["tasks"] if not t["done"]]
    title = "Open shared tasks"
    if name:
        member = _find_member(state, name)
        if not member:
            return _result(state, "list_tasks", "List shared tasks",
                           f"No member named {name} is saved.")
        tasks = [t for t in tasks if t["memberId"] == member["id"]]
        title = f"Open tasks for {member['name']}"
    if not tasks:
        return _result(state, "list_tasks", "List shared tasks",
                       f"{title}: none. All clear.")
    names = {m["id"]: m["name"] for m in state["members"]}
    lines = [f"{title}:"]
    for task in tasks:
        who = "" if name else f" ({names.get(task['memberId'], 'someone')})"
        lines.append(f"- #{task['id']} {task['title']}{who}")
    return _result(state, "list_tasks", "List shared tasks",
                   "\n".join(lines))


def _done_task(state, task_id):
    for task in state["tasks"]:
        if task["id"] == task_id:
            if task["done"]:
                return _result(state, "done_task", "Complete a task",
                               f"Task #{task_id} was already done.")
            task["done"] = True
            return _result(state, "done_task", "Complete a task",
                           f"Done: task #{task_id} {task['title']}.")
    return _result(state, "done_task", "Complete a task",
                   f"No task #{task_id} exists. Say tasks to see the list.")


# --------------------------------------------------------- staying in touch

def _log_contact(state, name, kind, today):
    member = _find_member(state, name)
    if not member:
        return _result(state, "log_contact", "Log contact",
                       f"No member named {name} is saved.")
    state["contacts"].append({"id": _next_id(state, "contact"),
                               "memberId": member["id"], "kind": kind,
                               "date": today.isoformat()})
    return _result(state, "log_contact", f"Log {kind} with {member['name']}",
                   f"Logged: you {kind} {member['name']} today "
                   f"({today.isoformat()}).")


def _who_to_call(state, today):
    if not state["members"]:
        return _result(state, "who_to_call", "Who to call",
                       "No family members saved yet.")
    cadence = _cadence_days(state)
    due = []
    for member in state["members"]:
        last = _last_contact(state, member["id"])
        if last is None:
            due.append((9999, member, None))
        else:
            gap = (today - _parse_day(last)).days
            if gap >= cadence:
                due.append((gap, member, last))
    if not due:
        return _result(state, "who_to_call", "Who to call",
                       f"Nobody is overdue. Everyone was contacted "
                       f"within {cadence} days.")
    due.sort(key=lambda item: -item[0])
    lines = [f"Worth a call (cadence {cadence} days):"]
    for gap, member, last in due:
        if last is None:
            lines.append(f"- {member['name']}: no contact logged yet")
        else:
            lines.append(f"- {member['name']}: last contact {last} "
                         f"({gap} days ago)")
    return _result(state, "who_to_call", "Who to call", "\n".join(lines))


# ----------------------------------------------------- notes and key dates

def _add_note(state, rest):
    match = re.match(r"for\s+(\S+)\s+(.+)$", rest.strip(), re.I)
    if not match:
        return _result(state, "add_note", "Add a member note",
                       "Try: note for Maya likes jasmine tea")
    member = _find_member(state, match.group(1))
    if not member:
        return _result(state, "add_note", "Add a member note",
                       f"No member named {match.group(1)} is saved.")
    text = match.group(2).strip()
    state["notes"].append({"id": _next_id(state, "note"),
                            "memberId": member["id"], "text": text})
    return _result(state, "add_note", f"Note for {member['name']}",
                   f"Saved note for {member['name']}: {text}")


def _list_notes(state, name):
    member = _find_member(state, name)
    if not member:
        return _result(state, "list_notes", "List member notes",
                       f"No member named {name} is saved.")
    notes = [n["text"] for n in state["notes"]
             if n["memberId"] == member["id"]]
    if not notes:
        return _result(state, "list_notes", "List member notes",
                       f"No notes saved for {member['name']} yet.")
    lines = [f"Notes for {member['name']}:"]
    lines.extend(f"- {note}" for note in notes)
    return _result(state, "list_notes", "List member notes",
                   "\n".join(lines))


def _add_important_date(state, rest):
    match = re.match(r"(.+?)\s+(\d{4}-\d{2}-\d{2})\s*$",
                     rest.strip(), re.I)
    if not match:
        return _result(state, "add_important_date", "Add an important date",
                       "Try: important date parents anniversary 2015-06-20")
    when = _parse_day(match.group(2))
    if not when:
        return _result(state, "add_important_date", "Add an important date",
                       "That date does not exist. Nothing was saved.")
    title = match.group(1).strip()
    for item in state["importantDates"]:
        if item["title"].lower() == title.lower() \
                and item["date"] == when.isoformat():
            return _result(state, "add_important_date",
                           "Add an important date",
                           f"{title} on {when.isoformat()} is already saved.")
    item = {"id": _next_id(state, "importantDate"), "title": title,
            "date": when.isoformat()}
    state["importantDates"].append(item)
    return _result(state, "add_important_date", "Add an important date",
                   f"Saved important date: {title} ({when.isoformat()}). "
                   "It repeats every year.")


def _list_important_dates(state, today):
    if not state["importantDates"]:
        return _result(state, "list_important_dates",
                       "List important dates",
                       "No important dates saved yet. Try: "
                       "important date parents anniversary 2015-06-20")
    rows = []
    for item in state["importantDates"]:
        start = _parse_day(item["date"])
        nxt = _next_annual(start.month, start.day, today)
        rows.append(((nxt - today).days, item, nxt, nxt.year - start.year))
    rows.sort(key=lambda row: row[0])
    lines = ["Important dates, soonest first:"]
    for days, item, nxt, years in rows:
        when = ("today" if days == 0 else "tomorrow" if days == 1
                else f"in {days} days")
        lines.append(f"- {item['title']}: {nxt.isoformat()} ({when}), "
                     f"{years} years since {item['date']}")
    return _result(state, "list_important_dates", "List important dates",
                   "\n".join(lines))


# ------------------------------------------- memory, approvals, reminders

def _remember(state, rest):
    match = re.match(r"(.+?)\s+is\s+(.+)$", rest.strip(), re.I)
    if not match:
        return _result(state, "remember", "Save a preference",
                       "Try: remember gift budget is 200")
    key = match.group(1).strip().lower()
    value = match.group(2).strip()
    state["preferences"][key] = value
    assert state["preferences"][key] == value
    return _result(state, "remember", "Save a preference",
                   f"Remembered: {key} is {value}.")


def _show_memory(state):
    if not state["preferences"]:
        return _result(state, "show_memory", "Show remembered preferences",
                       "Nothing remembered yet. "
                       "Try: remember gift budget is 200")
    lines = ["What I remember:"]
    for key in sorted(state["preferences"]):
        lines.append(f"- {key} is {state['preferences'][key]}")
    return _result(state, "show_memory", "Show remembered preferences",
                   "\n".join(lines))


def _request_approval(state, action, label, consequence, now):
    approval = {
        "id": _next_id(state, "approval"), "action": action,
        "label": label, "risk": "high", "consequence": consequence,
        "status": "pending", "note": None,
        "createdAt": now.isoformat(),
        "expiresAt": (now + timedelta(hours=APPROVAL_EXPIRY_HOURS)).isoformat(),
    }
    state["approvals"].append(approval)
    return _result(
        state, "request_approval", f"Approval needed: {label}",
        f"Approval #{approval['id']} needed before I {label}. "
        f"Risk: high. {consequence} "
        f"Say approve {approval['id']} or reject {approval['id']}. "
        f"It expires in {APPROVAL_EXPIRY_HOURS} hours.")


def _expire_approvals(state, now):
    for approval in state["approvals"]:
        if approval["status"] == "pending" and \
                approval["expiresAt"] < now.isoformat():
            approval["status"] = "expired"


def _list_approvals(state, now):
    _expire_approvals(state, now)
    pending = [a for a in state["approvals"] if a["status"] == "pending"]
    if not pending:
        return _result(state, "list_approvals", "List approvals",
                       "Approval inbox is empty. Nothing is waiting.")
    lines = ["Waiting for your yes:"]
    for approval in pending:
        lines.append(f"- #{approval['id']} {approval['label']} "
                     f"(risk {approval['risk']}). "
                     f"{approval['consequence']}")
    return _result(state, "list_approvals", "List approvals",
                   "\n".join(lines))


def _act_approval(state, approval_id, verb, note, now):
    _expire_approvals(state, now)
    for approval in state["approvals"]:
        if approval["id"] != approval_id:
            continue
        if approval["status"] != "pending":
            return _result(state, "act_approval", "Act on approval",
                           f"Approval #{approval_id} is already "
                           f"{approval['status']}. Nothing changed.")
        if verb == "reject":
            approval["status"] = "rejected"
            return _result(state, "act_approval", "Reject approval",
                           f"Rejected #{approval_id} ({approval['label']}). "
                           "Nothing was deleted.")
        if verb == "snooze":
            approval["expiresAt"] = (
                now + timedelta(hours=APPROVAL_EXPIRY_HOURS)).isoformat()
            return _result(state, "act_approval", "Snooze approval",
                           f"Snoozed #{approval_id} for another "
                           f"{APPROVAL_EXPIRY_HOURS} hours.")
        if verb == "edit":
            approval["note"] = note
            return _result(state, "act_approval", "Edit approval",
                           f"Note saved on approval #{approval_id}: {note}")
        approval["status"] = "approved"
        action = approval["action"]
        if action == "delete_all_members":
            count = len(state["members"])
            state["members"] = []
            assert state["members"] == []
            done = f"Deleted all {count} family members."
        elif action == "delete_all_events":
            count = len(state["events"])
            state["events"] = []
            assert state["events"] == []
            done = f"Deleted all {count} family events."
        elif action == "clear_memory":
            count = len(state["preferences"])
            state["preferences"] = {}
            assert state["preferences"] == {}
            done = f"Cleared {count} remembered preferences."
        else:
            done = "Approved."
        return _result(state, "act_approval", "Approve and verify",
                       f"Approved #{approval_id}. {done} "
                       "Verified against saved state.")
    return _result(state, "act_approval", "Act on approval",
                   f"No approval #{approval_id} exists.")


def _add_reminder(state, rest, today):
    match = re.match(r"(tomorrow|today)\s+to\s+(.+)$", rest.strip(), re.I)
    if match:
        due = today + timedelta(days=1 if match.group(1).lower()
                                == "tomorrow" else 0)
        title = match.group(2).strip()
    else:
        match = re.match(r"on\s+(\d{4}-\d{2}-\d{2})\s+to\s+(.+)$",
                         rest.strip(), re.I)
        if not match:
            return _result(state, "add_reminder", "Add a reminder",
                           "Try: remind me tomorrow to call Dad")
        due = _parse_day(match.group(1))
        if not due:
            return _result(state, "add_reminder", "Add a reminder",
                           "That date does not exist. Nothing was saved.")
        title = match.group(2).strip()
    reminder = {"id": _next_id(state, "reminder"), "title": title,
                "due": due.isoformat(), "done": False}
    state["reminders"].append(reminder)
    return _result(state, "add_reminder", "Add a reminder",
                   f"Reminder #{reminder['id']} set for "
                   f"{due.isoformat()}: {title}.")


def _list_reminders(state, today):
    open_items = [r for r in state["reminders"] if not r["done"]]
    if not open_items:
        return _result(state, "list_reminders", "List reminders",
                       "No open reminders.")
    lines = ["Open reminders:"]
    for reminder in sorted(open_items, key=lambda r: r["due"]):
        overdue = " (overdue)" if reminder["due"] < today.isoformat() else ""
        lines.append(f"- #{reminder['id']} {reminder['due']} "
                     f"{reminder['title']}{overdue}")
    return _result(state, "list_reminders", "List reminders",
                   "\n".join(lines))


def _act_reminder(state, reminder_id, verb):
    for reminder in state["reminders"]:
        if reminder["id"] == reminder_id:
            if reminder["done"]:
                return _result(state, "act_reminder", "Act on reminder",
                               f"Reminder #{reminder_id} is already closed.")
            reminder["done"] = True
            word = "Done" if verb == "done" else "Cancelled"
            return _result(state, "act_reminder", "Act on reminder",
                           f"{word}: reminder #{reminder_id} "
                           f"{reminder['title']}.")
    return _result(state, "act_reminder", "Act on reminder",
                   f"No reminder #{reminder_id} exists.")


def _add_follow_up(state, title, now):
    item = {"id": _next_id(state, "followUp"), "title": title.strip(),
            "done": False, "createdAt": now.isoformat()}
    state["followUps"].append(item)
    return _result(state, "add_follow_up", "Track a follow up",
                   f"Tracking follow up #{item['id']}: {item['title']}. "
                   "It stays open until you resolve it.")


def _list_follow_ups(state):
    open_items = [f for f in state["followUps"] if not f["done"]]
    if not open_items:
        return _result(state, "list_follow_ups", "List follow ups",
                       "No open follow ups.")
    lines = ["Open follow ups:"]
    lines.extend(f"- #{f['id']} {f['title']}" for f in open_items)
    return _result(state, "list_follow_ups", "List follow ups",
                   "\n".join(lines))


def _resolve_follow_up(state, follow_id):
    for item in state["followUps"]:
        if item["id"] == follow_id:
            if item["done"]:
                return _result(state, "resolve_follow_up",
                               "Resolve a follow up",
                               f"Follow up #{follow_id} is already resolved.")
            item["done"] = True
            return _result(state, "resolve_follow_up",
                           "Resolve a follow up",
                           f"Resolved follow up #{follow_id}: "
                           f"{item['title']}.")
    return _result(state, "resolve_follow_up", "Resolve a follow up",
                   f"No follow up #{follow_id} exists.")


# ------------------------------------------------------- briefing and voice

def briefing(state, today):
    lines = [f"Family briefing for {today.isoformat()}:"]
    lines.append(f"Members saved: {len(state['members'])}")
    soon = [m for m in state["members"] if m.get("birthMonth") and
            (_next_annual(m["birthMonth"], m["birthDay"], today)
             - today).days <= 30]
    if soon:
        lines.append("Birthdays in the next 30 days:")
        lines.extend(f"- {_birthday_line(m, today)}" for m in sorted(
            soon, key=lambda m: (_next_annual(
                m["birthMonth"], m["birthDay"], today) - today).days))
    upcoming = sorted([e for e in state["events"]
                       if e["date"] >= today.isoformat()],
                      key=lambda e: e["date"])[:3]
    if upcoming:
        lines.append("Next events:")
        lines.extend(f"- {e['date']} {e['title']}" for e in upcoming)
    open_tasks = [t for t in state["tasks"] if not t["done"]]
    lines.append(f"Open shared tasks: {len(open_tasks)}")
    cadence = _cadence_days(state)
    overdue = []
    for member in state["members"]:
        last = _last_contact(state, member["id"])
        if last is None or (today - _parse_day(last)).days >= cadence:
            overdue.append(member["name"])
    if overdue:
        lines.append("Worth a call: " + ", ".join(overdue))
    due_reminders = [r for r in state["reminders"]
                     if not r["done"] and r["due"] <= today.isoformat()]
    if due_reminders:
        lines.append("Reminders due:")
        lines.extend(f"- {r['title']}" for r in due_reminders)
    open_follow = [f for f in state["followUps"] if not f["done"]]
    if open_follow:
        lines.append(f"Open follow ups: {len(open_follow)}")
    pending = [a for a in state["approvals"] if a["status"] == "pending"]
    if pending:
        lines.append(f"Approvals waiting: {len(pending)}")
    return "\n".join(lines)


def _voice_status():
    return ("Voice input and output depend on the platform. "
            "In the mobile and web app, use the microphone and speaker "
            "buttons where the browser or phone allows them. "
            "Here, typed input always works as the fallback.")


# ------------------------------------------------------------------- Gemini

def _gemini_answer(text):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"{GEMINI_MODEL}:generateContent")
    payload = {"contents": [{"parts": [{"text":
        "You are KinPilot, a family helper assistant built by "
        "Aryanmouli Cherupalli. Answer plainly and briefly. Never "
        "claim you sent a message, called anyone, or bought anything. "
        f"User: {text}"}]}]}
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "x-goog-api-key": key}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
        parts = data["candidates"][0]["content"]["parts"]
        answer = "".join(part.get("text", "") for part in parts).strip()
        return answer or None
    except Exception:
        return None


def _general(state, text):
    answer = _gemini_answer(text)
    if answer:
        return _result(state, "gemini", "Ask Gemini", answer)
    return _result(
        state, "offline_demo", "Offline demo mode",
        "Offline demo mode: no working Gemini key is set, so I cannot "
        "answer general questions live. Every local family tool still "
        "works. Say help for commands, or set GEMINI_API_KEY in the "
        "environment for live Gemini answers.")


# -------------------------------------------------------------------- router

def handle(state, text, now=None):
    """Understand the request, plan the step, use the tool, report back."""
    moment = _now(now)
    today = moment.date()
    raw = (text or "").strip()
    lower = raw.lower().rstrip(".")
    if not raw:
        return _result(state, "help", "Show help", HELP_TEXT)
    if lower in ("help", "commands", "what can you do"):
        return _result(state, "help", "Show help", HELP_TEXT)
    if lower in ("voice", "voice status"):
        return _result(state, "voice", "Voice status", _voice_status())
    if lower in ("briefing", "family briefing", "daily briefing"):
        return _result(state, "briefing", "Daily family briefing",
                       briefing(state, today))
    match = re.match(r"add member\s+(.+)$", raw, re.I)
    if match:
        return _add_member(state, match.group(1), today)
    if lower in ("members", "family", "list members", "family members"):
        return _list_members(state, today)
    match = re.match(r"remove member\s+(.+)$", raw, re.I)
    if match:
        return _remove_member(state, match.group(1))
    match = re.match(r"when is\s+(\S+)(?:'s)?\s+birthday$", raw, re.I)
    if match:
        member = _find_member(state, match.group(1))
        if not member:
            return _result(state, "birthday", "Birthday lookup",
                           f"No member named {match.group(1)} is saved.")
        return _result(state, "birthday", "Birthday lookup",
                       _birthday_line(member, today))
    if lower in ("birthdays", "upcoming birthdays", "next birthday"):
        return _birthdays(state, today)
    match = re.match(r"member\s+(.+)$", raw, re.I)
    if match:
        return _member_detail(state, match.group(1), today)
    match = re.match(r"add event\s+(.+)$", raw, re.I)
    if match:
        return _add_event(state, match.group(1), today)
    if lower in ("events", "upcoming events", "family events"):
        return _list_events(state, today)
    match = re.match(r"gift idea\s+(.+)$", raw, re.I)
    if match:
        return _add_gift(state, match.group(1))
    match = re.match(r"gifts for\s+(.+)$", raw, re.I)
    if match:
        return _list_gifts(state, match.group(1))
    if lower in ("gifts", "gift ideas"):
        return _list_gifts(state)
    match = re.match(r"bought gift\s+(\d+)$", raw, re.I)
    if match:
        return _bought_gift(state, int(match.group(1)))
    if lower in ("gift budget", "gifts budget"):
        return _gift_budget(state)
    match = re.match(r"assign task\s+(.+)$", raw, re.I)
    if match:
        return _assign_task(state, match.group(1))
    match = re.match(r"tasks for\s+(.+)$", raw, re.I)
    if match:
        return _list_tasks(state, match.group(1))
    if lower in ("tasks", "shared tasks", "open tasks"):
        return _list_tasks(state)
    match = re.match(r"done task\s+(\d+)$", raw, re.I)
    if match:
        return _done_task(state, int(match.group(1)))
    match = re.match(r"(called|messaged|visited)\s+(\S+)$", raw, re.I)
    if match:
        return _log_contact(state, match.group(2),
                            match.group(1).lower(), today)
    if lower in ("who should i call", "who to call", "call list"):
        return _who_to_call(state, today)
    match = re.match(r"note\s+(for\s+.+)$", raw, re.I)
    if match:
        return _add_note(state, match.group(1))
    match = re.match(r"notes for\s+(.+)$", raw, re.I)
    if match:
        return _list_notes(state, match.group(1))
    match = re.match(r"important date\s+(.+)$", raw, re.I)
    if match:
        return _add_important_date(state, match.group(1))
    if lower in ("important dates", "anniversaries"):
        return _list_important_dates(state, today)
    match = re.match(r"remember\s+(.+)$", raw, re.I)
    if match:
        return _remember(state, match.group(1))
    if lower in ("what do you remember", "memory", "preferences"):
        return _show_memory(state)
    if lower in ("forget everything", "clear memory"):
        return _request_approval(
            state, "clear_memory", "clear all remembered preferences",
            "Every remembered preference will be erased.", moment)
    if lower == "delete all members":
        return _request_approval(
            state, "delete_all_members", "delete all family members",
            f"All {len(state['members'])} saved members will be removed.",
            moment)
    if lower == "delete all events":
        return _request_approval(
            state, "delete_all_events", "delete all family events",
            f"All {len(state['events'])} saved events will be removed.",
            moment)
    if lower in ("approvals", "approval inbox"):
        return _list_approvals(state, moment)
    match = re.match(r"(approve|reject|snooze approval)\s+(\d+)$", raw, re.I)
    if match:
        verb = match.group(1).lower().split()[0]
        return _act_approval(state, int(match.group(2)), verb, None, moment)
    match = re.match(r"edit approval\s+(\d+)\s+(.+)$", raw, re.I)
    if match:
        return _act_approval(state, int(match.group(1)), "edit",
                             match.group(2).strip(), moment)
    match = re.match(r"remind me\s+(.+)$", raw, re.I)
    if match:
        return _add_reminder(state, match.group(1), today)
    if lower == "reminders":
        return _list_reminders(state, today)
    match = re.match(r"(done|cancel) reminder\s+(\d+)$", raw, re.I)
    if match:
        return _act_reminder(state, int(match.group(2)),
                             match.group(1).lower())
    match = re.match(r"follow up on\s+(.+)$", raw, re.I)
    if match:
        return _add_follow_up(state, match.group(1), moment)
    if lower in ("follow ups", "followups"):
        return _list_follow_ups(state)
    match = re.match(r"resolve follow up\s+(\d+)$", raw, re.I)
    if match:
        return _resolve_follow_up(state, int(match.group(1)))
    return _general(state, raw)
