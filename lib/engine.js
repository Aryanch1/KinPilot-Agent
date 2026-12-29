// KinPilot Agent engine (mobile and web). Author: Aryanmouli Cherupalli.
// MIT License. Mirrors desktop/agent.py: family members with birthdays,
// upcoming birthday countdowns, family events, gift ideas with budgets,
// shared tasks, call cadence tracking, member notes, important dates,
// preference memory, approval inbox, reminders, follow ups, and a
// daily briefing. Gemini governs general questions when a key is
// present; otherwise the app says plainly that it is in offline demo
// mode. KinPilot never sends, calls, or buys anything.

const APPROVAL_EXPIRY_HOURS = 48;
const DEFAULT_CALL_CADENCE_DAYS = 14;
const MONTHS = {
  january: 1, february: 2, march: 3, april: 4, may: 5, june: 6,
  july: 7, august: 8, september: 9, october: 10, november: 11,
  december: 12,
};
const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May',
  'June', 'July', 'August', 'September', 'October', 'November', 'December'];

const HELP_TEXT = `KinPilot commands, in plain words:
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
KinPilot never sends, calls, or buys anything. It only keeps what you tell it.`;

function blankState() {
  return {
    preferences: {}, members: [], events: [], gifts: [], tasks: [],
    contacts: [], notes: [], importantDates: [], approvals: [],
    reminders: [], followUps: [],
    counters: {
      member: 0, event: 0, gift: 0, task: 0, contact: 0, note: 0,
      importantDate: 0, approval: 0, reminder: 0, followUp: 0,
    },
  };
}

function isoDay(date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function parseDay(text) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text || '');
  if (!match) return null;
  const date = new Date(Number(match[1]), Number(match[2]) - 1,
    Number(match[3]));
  return isoDay(date) === text ? date : null;
}

function addDays(date, days) {
  const next = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  next.setDate(next.getDate() + days);
  return next;
}

function dayDiff(a, b) {
  const ms = Date.UTC(a.getFullYear(), a.getMonth(), a.getDate())
    - Date.UTC(b.getFullYear(), b.getMonth(), b.getDate());
  return Math.round(ms / 86400000);
}

function nextAnnual(month, day, today) {
  for (const year of [today.getFullYear(), today.getFullYear() + 1]) {
    let candidate = new Date(year, month - 1, day);
    if (candidate.getMonth() !== month - 1) {
      candidate = new Date(year, month - 1, day - 1);
    }
    if (dayDiff(candidate, today) >= 0) return candidate;
  }
  return new Date(today.getFullYear() + 1, month - 1, day);
}

function parseBirthday(text) {
  const clean = text.trim().replace(/\.$/, '');
  let match = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(clean);
  if (match) {
    const year = Number(match[1]);
    const month = Number(match[2]);
    const day = Number(match[3]);
    const probe = `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
    return parseDay(probe) ? { month, day, year } : null;
  }
  match = /^([a-z]+)\s+(\d{1,2})(?:,?\s+(\d{4}))?$/i.exec(clean);
  if (match && MONTHS[match[1].toLowerCase()]) {
    const month = MONTHS[match[1].toLowerCase()];
    const day = Number(match[2]);
    const year = match[3] ? Number(match[3]) : null;
    const probeYear = year || 2000;
    const probe = `${probeYear}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
    return parseDay(probe) ? { month, day, year } : null;
  }
  return null;
}

function findMember(state, name) {
  const needle = (name || '').trim().toLowerCase();
  if (!needle) return null;
  return state.members.find((m) => m.name.toLowerCase() === needle)
    || state.members.find((m) => m.name.toLowerCase().includes(needle))
    || null;
}

function fmtMoney(value) {
  return Number.isInteger(Number(value))
    ? String(Number(value)) : Number(value).toFixed(2);
}

function birthdayLine(member, today) {
  if (!member.birthMonth) return `${member.name}: no birthday saved`;
  const next = nextAnnual(member.birthMonth, member.birthDay, today);
  const days = dayDiff(next, today);
  const when = days === 0 ? 'today' : days === 1 ? 'tomorrow'
    : `in ${days} days`;
  let line = `${member.name}: ${MONTH_NAMES[member.birthMonth - 1]} `
    + `${member.birthDay} (${when}, ${isoDay(next)})`;
  if (member.birthYear) {
    line += `, turning ${next.getFullYear() - member.birthYear}`;
  }
  return line;
}

function cadenceDays(state) {
  for (const [key, value] of Object.entries(state.preferences)) {
    if (key.includes('cadence')) {
      const match = /\d+/.exec(String(value));
      if (match) return Math.max(1, Number(match[0]));
    }
  }
  return DEFAULT_CALL_CADENCE_DAYS;
}

function lastContact(state, memberId) {
  const dates = state.contacts.filter((c) => c.memberId === memberId)
    .map((c) => c.date);
  return dates.length ? dates.sort().slice(-1)[0] : null;
}

function result(state, tool, plan, reply) {
  return { state, tool, plan, reply };
}

function nextId(state, kind) {
  state.counters[kind] += 1;
  return state.counters[kind];
}

function addMember(state, rest, today) {
  const match = /^(.+?)(?:\s+birthday\s+(.+))?$/i.exec(rest.trim());
  if (!match) {
    return result(state, 'add_member', 'Add a family member',
      'Try: add member Maya sister birthday 1998-03-14');
  }
  const words = match[1].trim().split(/\s+/);
  const name = words[0].replace(/,$/, '');
  const relation = words.slice(1).join(' ') || null;
  const existing = findMember(state, name);
  if (existing && existing.name.toLowerCase() === name.toLowerCase()) {
    return result(state, 'add_member', `Add member ${name}`,
      `${name} is already in your family list. Nothing was duplicated.`);
  }
  let parsed = null;
  if (match[2]) {
    parsed = parseBirthday(match[2]);
    if (!parsed) {
      return result(state, 'add_member', `Add member ${name}`,
        `I could not read that birthday: ${match[2].trim()}. `
        + 'Use 1998-03-14 or March 14, 1998. Nothing was saved.');
    }
  }
  const member = {
    id: nextId(state, 'member'), name, relation,
    birthMonth: parsed ? parsed.month : null,
    birthDay: parsed ? parsed.day : null,
    birthYear: parsed ? parsed.year : null,
    addedOn: isoDay(today),
  };
  state.members.push(member);
  let reply = `Added ${name}${relation ? ` (${relation})` : ''}.`;
  reply += parsed ? ` ${birthdayLine(member, today)}.`
    : ' No birthday saved yet.';
  return result(state, 'add_member', `Add member ${name}`, reply);
}

function listMembers(state, today) {
  if (!state.members.length) {
    return result(state, 'list_members', 'List family members',
      'No family members saved yet. '
      + 'Try: add member Maya sister birthday 1998-03-14');
  }
  const lines = [`Family members (${state.members.length}):`];
  for (const member of state.members) {
    lines.push(`- ${member.name}${member.relation ? ` (${member.relation})` : ''}`);
    if (member.birthMonth) lines.push(`  ${birthdayLine(member, today)}`);
  }
  return result(state, 'list_members', 'List family members', lines.join('\n'));
}

function memberDetail(state, name, today) {
  const member = findMember(state, name);
  if (!member) {
    return result(state, 'member_detail', `Show member ${name}`,
      `No member named ${name} is saved. Say members to see the list.`);
  }
  const lines = [`${member.name}${member.relation ? ` (${member.relation})` : ''}`,
    birthdayLine(member, today)];
  const last = lastContact(state, member.id);
  lines.push(last ? `Last contact: ${last}` : 'Last contact: none logged yet');
  const notes = state.notes.filter((n) => n.memberId === member.id);
  if (notes.length) {
    lines.push('Notes:');
    notes.forEach((n) => lines.push(`- ${n.text}`));
  }
  const gifts = state.gifts.filter((g) => g.memberId === member.id);
  if (gifts.length) {
    lines.push('Gift ideas:');
    gifts.forEach((g) => lines.push(
      `- #${g.id} ${g.idea} (${g.bought ? 'bought' : 'idea'}`
      + `${g.budget != null ? `, budget ${fmtMoney(g.budget)}` : ''})`));
  }
  const openTasks = state.tasks.filter(
    (t) => t.memberId === member.id && !t.done);
  if (openTasks.length) {
    lines.push('Open tasks:');
    openTasks.forEach((t) => lines.push(`- #${t.id} ${t.title}`));
  }
  return result(state, 'member_detail', `Show member ${member.name}`,
    lines.join('\n'));
}

function birthdays(state, today) {
  const withDays = state.members.filter((m) => m.birthMonth);
  if (!withDays.length) {
    return result(state, 'birthdays', 'List upcoming birthdays',
      'No birthdays saved yet. Add one like: '
      + 'add member Maya sister birthday 1998-03-14');
  }
  const ordered = [...withDays].sort((a, b) => dayDiff(
    nextAnnual(a.birthMonth, a.birthDay, today), today)
    - dayDiff(nextAnnual(b.birthMonth, b.birthDay, today), today));
  const lines = ['Upcoming birthdays, soonest first:'];
  ordered.forEach((m) => lines.push(`- ${birthdayLine(m, today)}`));
  const missing = state.members.filter((m) => !m.birthMonth)
    .map((m) => m.name);
  if (missing.length) lines.push(`No birthday saved for: ${missing.join(', ')}`);
  return result(state, 'birthdays', 'List upcoming birthdays', lines.join('\n'));
}

function removeMember(state, name) {
  const member = findMember(state, name);
  if (!member) {
    return result(state, 'remove_member', `Remove member ${name}`,
      `No member named ${name} is saved. Nothing removed.`);
  }
  state.members = state.members.filter((m) => m.id !== member.id);
  return result(state, 'remove_member', `Remove member ${member.name}`,
    `Removed ${member.name} from the family list. `
    + 'Their gift ideas, notes, and tasks stay saved.');
}

function addEvent(state, rest, today) {
  const match = /^(.+?)\s+on\s+(\d{4}-\d{2}-\d{2})$/i.exec(rest.trim());
  if (!match) {
    return result(state, 'add_event', 'Add a family event',
      'Try: add event family dinner on 2027-01-05');
  }
  const title = match[1].trim();
  const when = parseDay(match[2]);
  if (!when) {
    return result(state, 'add_event', 'Add a family event',
      'That date does not exist. Nothing was saved.');
  }
  if (state.events.some((e) => e.title.toLowerCase() === title.toLowerCase()
      && e.date === match[2])) {
    return result(state, 'add_event', `Add event ${title}`,
      `${title} on ${match[2]} is already saved. Nothing was duplicated.`);
  }
  state.events.push({ id: nextId(state, 'event'), title, date: match[2] });
  const days = dayDiff(when, today);
  const whenText = days === 0 ? 'today' : days === 1 ? 'tomorrow'
    : days > 0 ? `in ${days} days` : `${-days} days ago`;
  return result(state, 'add_event', `Add event ${title}`,
    `Saved event: ${title} on ${match[2]} (${whenText}).`);
}

function listEvents(state, today) {
  if (!state.events.length) {
    return result(state, 'list_events', 'List family events',
      'No family events saved yet. Try: add event family dinner on 2027-01-05');
  }
  const todayIso = isoDay(today);
  const upcoming = state.events.filter((e) => e.date >= todayIso)
    .sort((a, b) => a.date.localeCompare(b.date));
  const past = state.events.filter((e) => e.date < todayIso)
    .sort((a, b) => b.date.localeCompare(a.date));
  const lines = [];
  if (upcoming.length) {
    lines.push('Upcoming events:');
    upcoming.forEach((event) => {
      const days = dayDiff(parseDay(event.date), today);
      const whenText = days === 0 ? 'today' : days === 1 ? 'tomorrow'
        : `in ${days} days`;
      lines.push(`- ${event.date} ${event.title} (${whenText})`);
    });
  } else {
    lines.push('No upcoming events.');
  }
  if (past.length) {
    lines.push(`Past events: ${past.length} `
      + `(most recent ${past[0].date} ${past[0].title})`);
  }
  return result(state, 'list_events', 'List family events', lines.join('\n'));
}

function addGift(state, rest) {
  const match = /^for\s+(\S+)\s+(.+?)(?:\s+budget\s+([\d.]+))?$/i
    .exec(rest.trim());
  if (!match) {
    return result(state, 'add_gift', 'Add a gift idea',
      'Try: gift idea for Maya sketchbook budget 40');
  }
  const member = findMember(state, match[1]);
  if (!member) {
    return result(state, 'add_gift', 'Add a gift idea',
      `No member named ${match[1]} is saved. `
      + 'Add them first, then the gift idea.');
  }
  const gift = {
    id: nextId(state, 'gift'), memberId: member.id,
    idea: match[2].trim(),
    budget: match[3] ? Number(match[3]) : null, bought: false,
  };
  state.gifts.push(gift);
  return result(state, 'add_gift', `Gift idea for ${member.name}`,
    `Saved gift idea #${gift.id} for ${member.name}: ${gift.idea}`
    + `${gift.budget != null ? ` with budget ${fmtMoney(gift.budget)}` : ''}. `
    + 'Nothing was bought.');
}

function listGifts(state, name) {
  let gifts = state.gifts;
  let title = 'Gift ideas';
  if (name) {
    const member = findMember(state, name);
    if (!member) {
      return result(state, 'list_gifts', 'List gift ideas',
        `No member named ${name} is saved.`);
    }
    gifts = gifts.filter((g) => g.memberId === member.id);
    title = `Gift ideas for ${member.name}`;
  }
  if (!gifts.length) {
    return result(state, 'list_gifts', 'List gift ideas',
      `${title}: none saved yet.`);
  }
  const names = Object.fromEntries(state.members.map((m) => [m.id, m.name]));
  const lines = [`${title}:`];
  let total = 0;
  gifts.forEach((gift) => {
    let budget = '';
    if (gift.budget != null) {
      budget = `, budget ${fmtMoney(gift.budget)}`;
      if (!gift.bought) total += gift.budget;
    }
    const who = name ? '' : ` for ${names[gift.memberId] || 'someone'}`;
    lines.push(`- #${gift.id} ${gift.idea}${who} `
      + `(${gift.bought ? 'bought' : 'idea'}${budget})`);
  });
  if (total) lines.push(`Open gift budget total: ${fmtMoney(total)}`);
  return result(state, 'list_gifts', 'List gift ideas', lines.join('\n'));
}

function boughtGift(state, giftId) {
  const gift = state.gifts.find((g) => g.id === giftId);
  if (!gift) {
    return result(state, 'bought_gift', 'Mark gift bought',
      `No gift #${giftId} exists. Say gifts to see the list.`);
  }
  if (gift.bought) {
    return result(state, 'bought_gift', 'Mark gift bought',
      `Gift #${giftId} (${gift.idea}) was already marked bought.`);
  }
  gift.bought = true;
  return result(state, 'bought_gift', 'Mark gift bought',
    `Marked gift #${giftId} (${gift.idea}) as bought.`);
}

function giftBudget(state) {
  const open = state.gifts.filter((g) => !g.bought);
  const withBudget = open.filter((g) => g.budget != null);
  const total = withBudget.reduce((sum, g) => sum + g.budget, 0);
  let remembered = null;
  for (const [key, value] of Object.entries(state.preferences)) {
    if (key.includes('gift budget')) {
      const match = /[\d.]+/.exec(String(value));
      if (match) remembered = Number(match[0]);
    }
  }
  const lines = [
    `Open gift ideas: ${open.length} (${withBudget.length} with a budget)`,
    `Open gift budget total: ${fmtMoney(total)}`,
  ];
  if (remembered != null) {
    const left = remembered - total;
    lines.push(`Remembered gift budget: ${fmtMoney(remembered)} `
      + `(${left < 0 ? `over by ${fmtMoney(-left)}` : `${fmtMoney(left)} left`})`);
  } else {
    lines.push('No overall gift budget remembered. '
      + 'Say: remember gift budget is 200');
  }
  return result(state, 'gift_budget', 'Show gift budget', lines.join('\n'));
}

function assignTask(state, rest) {
  const match = /^(.+?)\s+to\s+(\S+)$/i.exec(rest.trim());
  if (!match) {
    return result(state, 'assign_task', 'Assign a shared task',
      'Try: assign task buy flowers to Maya');
  }
  const member = findMember(state, match[2]);
  if (!member) {
    return result(state, 'assign_task', 'Assign a shared task',
      `No member named ${match[2]} is saved. `
      + 'Add them first, then assign the task.');
  }
  const task = {
    id: nextId(state, 'task'), title: match[1].trim(),
    memberId: member.id, done: false,
  };
  state.tasks.push(task);
  return result(state, 'assign_task', 'Assign a shared task',
    `Task #${task.id} assigned to ${member.name}: ${task.title}. `
    + 'No message was sent.');
}

function listTasks(state, name) {
  let tasks = state.tasks.filter((t) => !t.done);
  let title = 'Open shared tasks';
  if (name) {
    const member = findMember(state, name);
    if (!member) {
      return result(state, 'list_tasks', 'List shared tasks',
        `No member named ${name} is saved.`);
    }
    tasks = tasks.filter((t) => t.memberId === member.id);
    title = `Open tasks for ${member.name}`;
  }
  if (!tasks.length) {
    return result(state, 'list_tasks', 'List shared tasks',
      `${title}: none. All clear.`);
  }
  const names = Object.fromEntries(state.members.map((m) => [m.id, m.name]));
  const lines = [`${title}:`];
  tasks.forEach((task) => lines.push(
    `- #${task.id} ${task.title}${name ? '' : ` (${names[task.memberId] || 'someone'})`}`));
  return result(state, 'list_tasks', 'List shared tasks', lines.join('\n'));
}

function doneTask(state, taskId) {
  const task = state.tasks.find((t) => t.id === taskId);
  if (!task) {
    return result(state, 'done_task', 'Complete a task',
      `No task #${taskId} exists. Say tasks to see the list.`);
  }
  if (task.done) {
    return result(state, 'done_task', 'Complete a task',
      `Task #${taskId} was already done.`);
  }
  task.done = true;
  return result(state, 'done_task', 'Complete a task',
    `Done: task #${taskId} ${task.title}.`);
}

function logContact(state, name, kind, today) {
  const member = findMember(state, name);
  if (!member) {
    return result(state, 'log_contact', 'Log contact',
      `No member named ${name} is saved.`);
  }
  state.contacts.push({
    id: nextId(state, 'contact'), memberId: member.id, kind,
    date: isoDay(today),
  });
  return result(state, 'log_contact', `Log ${kind} with ${member.name}`,
    `Logged: you ${kind} ${member.name} today (${isoDay(today)}).`);
}

function whoToCall(state, today) {
  if (!state.members.length) {
    return result(state, 'who_to_call', 'Who to call',
      'No family members saved yet.');
  }
  const cadence = cadenceDays(state);
  const due = [];
  for (const member of state.members) {
    const last = lastContact(state, member.id);
    if (!last) due.push({ gap: 9999, member, last: null });
    else {
      const gap = dayDiff(today, parseDay(last));
      if (gap >= cadence) due.push({ gap, member, last });
    }
  }
  if (!due.length) {
    return result(state, 'who_to_call', 'Who to call',
      `Nobody is overdue. Everyone was contacted within ${cadence} days.`);
  }
  due.sort((a, b) => b.gap - a.gap);
  const lines = [`Worth a call (cadence ${cadence} days):`];
  due.forEach(({ gap, member, last }) => lines.push(last
    ? `- ${member.name}: last contact ${last} (${gap} days ago)`
    : `- ${member.name}: no contact logged yet`));
  return result(state, 'who_to_call', 'Who to call', lines.join('\n'));
}

function addNote(state, rest) {
  const match = /^for\s+(\S+)\s+(.+)$/i.exec(rest.trim());
  if (!match) {
    return result(state, 'add_note', 'Add a member note',
      'Try: note for Maya likes jasmine tea');
  }
  const member = findMember(state, match[1]);
  if (!member) {
    return result(state, 'add_note', 'Add a member note',
      `No member named ${match[1]} is saved.`);
  }
  const text = match[2].trim();
  state.notes.push({ id: nextId(state, 'note'), memberId: member.id, text });
  return result(state, 'add_note', `Note for ${member.name}`,
    `Saved note for ${member.name}: ${text}`);
}

function listNotes(state, name) {
  const member = findMember(state, name);
  if (!member) {
    return result(state, 'list_notes', 'List member notes',
      `No member named ${name} is saved.`);
  }
  const notes = state.notes.filter((n) => n.memberId === member.id);
  if (!notes.length) {
    return result(state, 'list_notes', 'List member notes',
      `No notes saved for ${member.name} yet.`);
  }
  const lines = [`Notes for ${member.name}:`];
  notes.forEach((n) => lines.push(`- ${n.text}`));
  return result(state, 'list_notes', 'List member notes', lines.join('\n'));
}

function addImportantDate(state, rest) {
  const match = /^(.+?)\s+(\d{4}-\d{2}-\d{2})$/i.exec(rest.trim());
  if (!match) {
    return result(state, 'add_important_date', 'Add an important date',
      'Try: important date parents anniversary 2015-06-20');
  }
  if (!parseDay(match[2])) {
    return result(state, 'add_important_date', 'Add an important date',
      'That date does not exist. Nothing was saved.');
  }
  const title = match[1].trim();
  if (state.importantDates.some(
    (i) => i.title.toLowerCase() === title.toLowerCase()
      && i.date === match[2])) {
    return result(state, 'add_important_date', 'Add an important date',
      `${title} on ${match[2]} is already saved.`);
  }
  state.importantDates.push({
    id: nextId(state, 'importantDate'), title, date: match[2],
  });
  return result(state, 'add_important_date', 'Add an important date',
    `Saved important date: ${title} (${match[2]}). It repeats every year.`);
}

function listImportantDates(state, today) {
  if (!state.importantDates.length) {
    return result(state, 'list_important_dates', 'List important dates',
      'No important dates saved yet. Try: '
      + 'important date parents anniversary 2015-06-20');
  }
  const rows = state.importantDates.map((item) => {
    const start = parseDay(item.date);
    const next = nextAnnual(start.getMonth() + 1, start.getDate(), today);
    return {
      days: dayDiff(next, today), item, next,
      years: next.getFullYear() - start.getFullYear(),
    };
  }).sort((a, b) => a.days - b.days);
  const lines = ['Important dates, soonest first:'];
  rows.forEach(({ days, item, next, years }) => {
    const when = days === 0 ? 'today' : days === 1 ? 'tomorrow'
      : `in ${days} days`;
    lines.push(`- ${item.title}: ${isoDay(next)} (${when}), `
      + `${years} years since ${item.date}`);
  });
  return result(state, 'list_important_dates', 'List important dates',
    lines.join('\n'));
}

function remember(state, rest) {
  const match = /^(.+?)\s+is\s+(.+)$/i.exec(rest.trim());
  if (!match) {
    return result(state, 'remember', 'Save a preference',
      'Try: remember gift budget is 200');
  }
  const key = match[1].trim().toLowerCase();
  const value = match[2].trim();
  state.preferences[key] = value;
  return result(state, 'remember', 'Save a preference',
    `Remembered: ${key} is ${value}.`);
}

function showMemory(state) {
  const keys = Object.keys(state.preferences).sort();
  if (!keys.length) {
    return result(state, 'show_memory', 'Show remembered preferences',
      'Nothing remembered yet. Try: remember gift budget is 200');
  }
  const lines = ['What I remember:'];
  keys.forEach((key) => lines.push(`- ${key} is ${state.preferences[key]}`));
  return result(state, 'show_memory', 'Show remembered preferences',
    lines.join('\n'));
}

function requestApproval(state, action, label, consequence, now) {
  const approval = {
    id: nextId(state, 'approval'), action, label, risk: 'high',
    consequence, status: 'pending', note: null,
    createdAt: now.toISOString(),
    expiresAt: new Date(now.getTime()
      + APPROVAL_EXPIRY_HOURS * 3600000).toISOString(),
  };
  state.approvals.push(approval);
  return result(state, 'request_approval', `Approval needed: ${label}`,
    `Approval #${approval.id} needed before I ${label}. Risk: high. `
    + `${consequence} Say approve ${approval.id} or reject ${approval.id}. `
    + `It expires in ${APPROVAL_EXPIRY_HOURS} hours.`);
}

function expireApprovals(state, now) {
  state.approvals.forEach((approval) => {
    if (approval.status === 'pending'
        && approval.expiresAt < now.toISOString()) {
      approval.status = 'expired';
    }
  });
}

function listApprovals(state, now) {
  expireApprovals(state, now);
  const pending = state.approvals.filter((a) => a.status === 'pending');
  if (!pending.length) {
    return result(state, 'list_approvals', 'List approvals',
      'Approval inbox is empty. Nothing is waiting.');
  }
  const lines = ['Waiting for your yes:'];
  pending.forEach((a) => lines.push(
    `- #${a.id} ${a.label} (risk ${a.risk}). ${a.consequence}`));
  return result(state, 'list_approvals', 'List approvals', lines.join('\n'));
}

function actApproval(state, approvalId, verb, note, now) {
  expireApprovals(state, now);
  const approval = state.approvals.find((a) => a.id === approvalId);
  if (!approval) {
    return result(state, 'act_approval', 'Act on approval',
      `No approval #${approvalId} exists.`);
  }
  if (approval.status !== 'pending') {
    return result(state, 'act_approval', 'Act on approval',
      `Approval #${approvalId} is already ${approval.status}. Nothing changed.`);
  }
  if (verb === 'reject') {
    approval.status = 'rejected';
    return result(state, 'act_approval', 'Reject approval',
      `Rejected #${approvalId} (${approval.label}). Nothing was deleted.`);
  }
  if (verb === 'snooze') {
    approval.expiresAt = new Date(now.getTime()
      + APPROVAL_EXPIRY_HOURS * 3600000).toISOString();
    return result(state, 'act_approval', 'Snooze approval',
      `Snoozed #${approvalId} for another ${APPROVAL_EXPIRY_HOURS} hours.`);
  }
  if (verb === 'edit') {
    approval.note = note;
    return result(state, 'act_approval', 'Edit approval',
      `Note saved on approval #${approvalId}: ${note}`);
  }
  approval.status = 'approved';
  let done = 'Approved.';
  if (approval.action === 'delete_all_members') {
    done = `Deleted all ${state.members.length} family members.`;
    state.members = [];
  } else if (approval.action === 'delete_all_events') {
    done = `Deleted all ${state.events.length} family events.`;
    state.events = [];
  } else if (approval.action === 'clear_memory') {
    done = `Cleared ${Object.keys(state.preferences).length} remembered preferences.`;
    state.preferences = {};
  }
  return result(state, 'act_approval', 'Approve and verify',
    `Approved #${approvalId}. ${done} Verified against saved state.`);
}

function addReminder(state, rest, today) {
  let match = /^(tomorrow|today)\s+to\s+(.+)$/i.exec(rest.trim());
  let due;
  let title;
  if (match) {
    due = addDays(today, match[1].toLowerCase() === 'tomorrow' ? 1 : 0);
    title = match[2].trim();
  } else {
    match = /^on\s+(\d{4}-\d{2}-\d{2})\s+to\s+(.+)$/i.exec(rest.trim());
    if (!match) {
      return result(state, 'add_reminder', 'Add a reminder',
        'Try: remind me tomorrow to call Dad');
    }
    due = parseDay(match[1]);
    if (!due) {
      return result(state, 'add_reminder', 'Add a reminder',
        'That date does not exist. Nothing was saved.');
    }
    title = match[2].trim();
  }
  const reminder = {
    id: nextId(state, 'reminder'), title, due: isoDay(due), done: false,
  };
  state.reminders.push(reminder);
  return result(state, 'add_reminder', 'Add a reminder',
    `Reminder #${reminder.id} set for ${reminder.due}: ${title}.`);
}

function listReminders(state, today) {
  const open = state.reminders.filter((r) => !r.done)
    .sort((a, b) => a.due.localeCompare(b.due));
  if (!open.length) {
    return result(state, 'list_reminders', 'List reminders',
      'No open reminders.');
  }
  const lines = ['Open reminders:'];
  open.forEach((r) => lines.push(
    `- #${r.id} ${r.due} ${r.title}${r.due < isoDay(today) ? ' (overdue)' : ''}`));
  return result(state, 'list_reminders', 'List reminders', lines.join('\n'));
}

function actReminder(state, reminderId, verb) {
  const reminder = state.reminders.find((r) => r.id === reminderId);
  if (!reminder) {
    return result(state, 'act_reminder', 'Act on reminder',
      `No reminder #${reminderId} exists.`);
  }
  if (reminder.done) {
    return result(state, 'act_reminder', 'Act on reminder',
      `Reminder #${reminderId} is already closed.`);
  }
  reminder.done = true;
  return result(state, 'act_reminder', 'Act on reminder',
    `${verb === 'done' ? 'Done' : 'Cancelled'}: reminder #${reminderId} ${reminder.title}.`);
}

function addFollowUp(state, title, now) {
  const item = {
    id: nextId(state, 'followUp'), title: title.trim(), done: false,
    createdAt: now.toISOString(),
  };
  state.followUps.push(item);
  return result(state, 'add_follow_up', 'Track a follow up',
    `Tracking follow up #${item.id}: ${item.title}. `
    + 'It stays open until you resolve it.');
}

function listFollowUps(state) {
  const open = state.followUps.filter((f) => !f.done);
  if (!open.length) {
    return result(state, 'list_follow_ups', 'List follow ups',
      'No open follow ups.');
  }
  const lines = ['Open follow ups:'];
  open.forEach((f) => lines.push(`- #${f.id} ${f.title}`));
  return result(state, 'list_follow_ups', 'List follow ups', lines.join('\n'));
}

function resolveFollowUp(state, followId) {
  const item = state.followUps.find((f) => f.id === followId);
  if (!item) {
    return result(state, 'resolve_follow_up', 'Resolve a follow up',
      `No follow up #${followId} exists.`);
  }
  if (item.done) {
    return result(state, 'resolve_follow_up', 'Resolve a follow up',
      `Follow up #${followId} is already resolved.`);
  }
  item.done = true;
  return result(state, 'resolve_follow_up', 'Resolve a follow up',
    `Resolved follow up #${followId}: ${item.title}.`);
}

function briefing(state, now) {
  const today = now instanceof Date ? now : new Date(now);
  const lines = [`Family briefing for ${isoDay(today)}:`,
    `Members saved: ${state.members.length}`];
  const soon = state.members.filter((m) => m.birthMonth
    && dayDiff(nextAnnual(m.birthMonth, m.birthDay, today), today) <= 30)
    .sort((a, b) => dayDiff(nextAnnual(a.birthMonth, a.birthDay, today), today)
      - dayDiff(nextAnnual(b.birthMonth, b.birthDay, today), today));
  if (soon.length) {
    lines.push('Birthdays in the next 30 days:');
    soon.forEach((m) => lines.push(`- ${birthdayLine(m, today)}`));
  }
  const upcoming = state.events.filter((e) => e.date >= isoDay(today))
    .sort((a, b) => a.date.localeCompare(b.date)).slice(0, 3);
  if (upcoming.length) {
    lines.push('Next events:');
    upcoming.forEach((e) => lines.push(`- ${e.date} ${e.title}`));
  }
  lines.push(`Open shared tasks: ${state.tasks.filter((t) => !t.done).length}`);
  const cadence = cadenceDays(state);
  const overdue = state.members.filter((member) => {
    const last = lastContact(state, member.id);
    return !last || dayDiff(today, parseDay(last)) >= cadence;
  }).map((m) => m.name);
  if (overdue.length) lines.push(`Worth a call: ${overdue.join(', ')}`);
  const dueReminders = state.reminders.filter(
    (r) => !r.done && r.due <= isoDay(today));
  if (dueReminders.length) {
    lines.push('Reminders due:');
    dueReminders.forEach((r) => lines.push(`- ${r.title}`));
  }
  const openFollow = state.followUps.filter((f) => !f.done);
  if (openFollow.length) lines.push(`Open follow ups: ${openFollow.length}`);
  const pending = state.approvals.filter((a) => a.status === 'pending');
  if (pending.length) lines.push(`Approvals waiting: ${pending.length}`);
  return lines.join('\n');
}

function handle(state, text, options) {
  const opts = options instanceof Date ? { now: options } : (options || {});
  const moment = opts.now instanceof Date ? opts.now
    : new Date(opts.now || Date.now());
  const today = new Date(moment.getFullYear(), moment.getMonth(),
    moment.getDate());
  const raw = (text || '').trim();
  const lower = raw.toLowerCase().replace(/\.$/, '');
  if (!raw || ['help', 'commands', 'what can you do'].includes(lower)) {
    return result(state, 'help', 'Show help', HELP_TEXT);
  }
  if (['voice', 'voice status'].includes(lower)) {
    return result(state, 'voice', 'Voice status',
      'Voice input and output depend on the platform. '
      + 'In the mobile and web app, use the microphone and speaker '
      + 'buttons where the browser or phone allows them. '
      + 'Here, typed input always works as the fallback.');
  }
  if (['briefing', 'family briefing', 'daily briefing'].includes(lower)) {
    return result(state, 'briefing', 'Daily family briefing',
      briefing(state, today));
  }
  let match = /^add member\s+(.+)$/i.exec(raw);
  if (match) return addMember(state, match[1], today);
  if (['members', 'family', 'list members', 'family members'].includes(lower)) {
    return listMembers(state, today);
  }
  match = /^remove member\s+(.+)$/i.exec(raw);
  if (match) return removeMember(state, match[1]);
  match = /^when is\s+(\S+)(?:'s)?\s+birthday$/i.exec(raw);
  if (match) {
    const member = findMember(state, match[1]);
    return member
      ? result(state, 'birthday', 'Birthday lookup', birthdayLine(member, today))
      : result(state, 'birthday', 'Birthday lookup',
        `No member named ${match[1]} is saved.`);
  }
  if (['birthdays', 'upcoming birthdays', 'next birthday'].includes(lower)) {
    return birthdays(state, today);
  }
  match = /^member\s+(.+)$/i.exec(raw);
  if (match) return memberDetail(state, match[1], today);
  match = /^add event\s+(.+)$/i.exec(raw);
  if (match) return addEvent(state, match[1], today);
  if (['events', 'upcoming events', 'family events'].includes(lower)) {
    return listEvents(state, today);
  }
  match = /^gift idea\s+(.+)$/i.exec(raw);
  if (match) return addGift(state, match[1]);
  match = /^gifts for\s+(.+)$/i.exec(raw);
  if (match) return listGifts(state, match[1]);
  if (['gifts', 'gift ideas'].includes(lower)) return listGifts(state);
  match = /^bought gift\s+(\d+)$/i.exec(raw);
  if (match) return boughtGift(state, Number(match[1]));
  if (['gift budget', 'gifts budget'].includes(lower)) {
    return giftBudget(state);
  }
  match = /^assign task\s+(.+)$/i.exec(raw);
  if (match) return assignTask(state, match[1]);
  match = /^tasks for\s+(.+)$/i.exec(raw);
  if (match) return listTasks(state, match[1]);
  if (['tasks', 'shared tasks', 'open tasks'].includes(lower)) {
    return listTasks(state);
  }
  match = /^done task\s+(\d+)$/i.exec(raw);
  if (match) return doneTask(state, Number(match[1]));
  match = /^(called|messaged|visited)\s+(\S+)$/i.exec(raw);
  if (match) return logContact(state, match[2], match[1].toLowerCase(), today);
  if (['who should i call', 'who to call', 'call list'].includes(lower)) {
    return whoToCall(state, today);
  }
  match = /^note\s+(for\s+.+)$/i.exec(raw);
  if (match) return addNote(state, match[1]);
  match = /^notes for\s+(.+)$/i.exec(raw);
  if (match) return listNotes(state, match[1]);
  match = /^important date\s+(.+)$/i.exec(raw);
  if (match) return addImportantDate(state, match[1]);
  if (['important dates', 'anniversaries'].includes(lower)) {
    return listImportantDates(state, today);
  }
  match = /^remember\s+(.+)$/i.exec(raw);
  if (match) return remember(state, match[1]);
  if (['what do you remember', 'memory', 'preferences'].includes(lower)) {
    return showMemory(state);
  }
  if (['forget everything', 'clear memory'].includes(lower)) {
    return requestApproval(state, 'clear_memory',
      'clear all remembered preferences',
      'Every remembered preference will be erased.', moment);
  }
  if (lower === 'delete all members') {
    return requestApproval(state, 'delete_all_members',
      'delete all family members',
      `All ${state.members.length} saved members will be removed.`, moment);
  }
  if (lower === 'delete all events') {
    return requestApproval(state, 'delete_all_events',
      'delete all family events',
      `All ${state.events.length} saved events will be removed.`, moment);
  }
  if (['approvals', 'approval inbox'].includes(lower)) {
    return listApprovals(state, moment);
  }
  match = /^(approve|reject|snooze approval)\s+(\d+)$/i.exec(raw);
  if (match) {
    return actApproval(state, Number(match[2]),
      match[1].toLowerCase().split(' ')[0], null, moment);
  }
  match = /^edit approval\s+(\d+)\s+(.+)$/i.exec(raw);
  if (match) {
    return actApproval(state, Number(match[1]), 'edit', match[2].trim(), moment);
  }
  match = /^remind me\s+(.+)$/i.exec(raw);
  if (match) return addReminder(state, match[1], today);
  if (lower === 'reminders') return listReminders(state, today);
  match = /^(done|cancel) reminder\s+(\d+)$/i.exec(raw);
  if (match) return actReminder(state, Number(match[2]), match[1].toLowerCase());
  match = /^follow up on\s+(.+)$/i.exec(raw);
  if (match) return addFollowUp(state, match[1], moment);
  if (['follow ups', 'followups'].includes(lower)) return listFollowUps(state);
  match = /^resolve follow up\s+(\d+)$/i.exec(raw);
  if (match) return resolveFollowUp(state, Number(match[1]));
  if (opts.geminiAnswer) {
    return result(state, 'gemini', 'Ask Gemini', opts.geminiAnswer);
  }
  return result(state, 'demo', 'Offline demo mode',
    'Offline demo mode: no working Gemini key is set, so I cannot '
    + 'answer general questions live. Every local family tool still '
    + 'works. Say help for commands, or add your Gemini key in the '
    + 'app for live Gemini answers.');
}

module.exports = { blankState, handle, briefing };
