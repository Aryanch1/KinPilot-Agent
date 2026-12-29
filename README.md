# KinPilot Agent

A Jarvis like family helper assistant built by Aryanmouli Cherupalli.
You speak in plain words. KinPilot plans the step, uses its tools,
verifies the result against what it stored, and reports back plainly.

KinPilot keeps your family close without pretending to act for you. It
never sends a message, never calls anyone, and never buys a gift. It
only remembers what you tell it, on your own device.

## What it does

- Family members with relations and birthdays, added in plain words.
  Duplicate names are refused, and a birthday it cannot read is refused
  with nothing saved.
- Upcoming birthdays soonest first, with the countdown in days and the
  age turning when a birth year is known.
- Family events with duplicate refusal and countdowns.
- Gift ideas per member with budgets, bought marks, and an open gift
  budget total checked against a remembered overall budget.
- Shared tasks assigned to a member, with open task lists per person.
  Assigning a task sends nothing to anyone.
- Staying in touch: log called, messaged, or visited, and ask who
  should I call. Anyone past your remembered call cadence (14 days by
  default) is listed, longest silence first.
- Notes per member, so the small things are not forgotten.
- Important dates like anniversaries that repeat every year, with the
  years counted honestly from the date you gave.
- Preference memory you can view and clear. Clearing memory, deleting
  all members, and deleting all events wait in an approval inbox with
  risk labels, a plain consequence line, approve, edit, reject, and
  snooze actions, and 48 hour expiry.
- Plain language reminders and follow up tracking that stays open
  until you resolve it.
- A daily family briefing: members, birthdays in the next 30 days,
  next events, open tasks, who is worth a call, reminders due, open
  follow ups, and approvals waiting.
- Voice input and output where the platform allows, with typed
  fallback everywhere.

## How it works

Every command runs the same agent loop: understand the request, plan
the step, use the matching local tool, verify against stored state,
then report. The desktop engine is Python standard library only. The
mobile and web app mirrors the same engine in JavaScript, so both
sides answer the same way.

Gemini governs general questions when a key is present. The key lives
only in the GEMINI_API_KEY environment variable on desktop, or pasted
into the app on mobile and web. It is never in the code. With no
working key, KinPilot says plainly that it is in offline demo mode and
every local family tool still works.

## Example session

Real output from a local run on 2026-12-29 (full session in
examples/trial-session.txt):

```text
you> add member Maya sister birthday 1998-03-14
[offline demo mode] plan: Add member Maya
Added Maya (sister). Maya: March 14 (in 75 days, 2027-03-14), turning 29.

you> birthdays
[offline demo mode] plan: List upcoming birthdays
Upcoming birthdays, soonest first:
- Dad: January 5 (in 7 days, 2027-01-05), turning 62
- Mom: January 20 (in 22 days, 2027-01-20)
- Maya: March 14 (in 75 days, 2027-03-14), turning 29

you> who should I call
[offline demo mode] plan: Who to call
Worth a call (cadence 14 days):
- Dad: no contact logged yet
- Mom: no contact logged yet

you> briefing
[offline demo mode] plan: Daily family briefing
Family briefing for 2026-12-29:
Members saved: 3
Birthdays in the next 30 days:
- Dad: January 5 (in 7 days, 2027-01-05), turning 62
- Mom: January 20 (in 22 days, 2027-01-20)
Next events:
- 2027-01-05 family dinner
Open shared tasks: 1
Worth a call: Dad, Mom
Open follow ups: 1
```

## Run it

### Windows desktop exe

Download KinPilot.exe from the GitHub Releases page (exe-v1.0.0) and
double click it. No install needed. The exe is unsigned, so Windows
SmartScreen may ask you to confirm the first time: choose More info,
then Run anyway.

For live Gemini answers on desktop, set your free Gemini key as an
environment variable before launching:

```powershell
$env:GEMINI_API_KEY = "your key here"
.\KinPilot.exe
```

### Android APK

Download KinPilot.apk from the GitHub Releases page (apk-v1.0.0) and
install it. This build is signed with a debug key, so Android may ask
you to allow installing from your browser or files the first time.
Paste your free Gemini key in the app for live Gemini answers;
without it the app runs in clearly labelled offline demo mode.

### From source

Desktop command line (Python 3.10 or newer, standard library only):

```bash
python desktop/cli.py "add member Maya sister birthday 1998-03-14"
python desktop/cli.py "briefing"
python desktop/cli.py
```

Mobile and web (Expo):

```bash
npm install
npm run web
npm run android
```

## Tests

```bash
python -m pytest tests/test_agent.py -q
npm test
npm run typecheck
npm run lint
npm run export:web
```

26 Python tests and 17 JavaScript tests cover members, birthdays,
events, gifts, tasks, call cadence, notes, important dates, memory,
approvals with expiry, reminders, follow ups, briefing, and the
offline demo and fake key fallbacks.

## Tech

Python standard library for the desktop agent and Tkinter window.
Expo and React Native for mobile and web, with the same engine in
JavaScript. GitHub Actions builds the Windows exe with PyInstaller and
the Android APK with Expo prebuild. Gemini is optional and key driven.

## License

MIT License. Copyright (c) 2026 Aryanmouli Cherupalli.
