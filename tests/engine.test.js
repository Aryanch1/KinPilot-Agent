// KinPilot engine tests. Author: Aryanmouli Cherupalli.
const test = require('node:test');
const assert = require('node:assert');
const { blankState, handle } = require('../lib/engine');

const NOW = new Date('2026-12-29T12:00:00Z');
const run = (state, command, now = NOW) => handle(state, command, { now });
const withFamily = () => {
  const state = blankState();
  run(state, 'add member Maya sister birthday 1998-03-14');
  run(state, 'add member Dad birthday January 5, 1965');
  run(state, 'add member Mom birthday January 20');
  return state;
};

test('add member with ISO birthday shows turning age', () => {
  const state = blankState();
  const result = run(state, 'add member Maya sister birthday 1998-03-14');
  assert.match(result.reply, /Added Maya \(sister\)/);
  assert.match(result.reply, /turning 29/);
});

test('named birthday without year has no turning age', () => {
  const state = blankState();
  const result = run(state, 'add member Mom birthday January 20');
  assert.match(result.reply, /January 20/);
  assert.doesNotMatch(result.reply, /turning/);
});

test('duplicate member refused', () => {
  const state = withFamily();
  const result = run(state, 'add member Maya cousin');
  assert.match(result.reply, /already in your family list/);
  assert.strictEqual(state.members.length, 3);
});

test('bad birthday refused, nothing saved', () => {
  const state = blankState();
  const result = run(state, 'add member Zoe birthday 2026-02-30');
  assert.match(result.reply, /could not read that birthday/);
  assert.strictEqual(state.members.length, 0);
});

test('birthdays soonest first', () => {
  const state = withFamily();
  const reply = run(state, 'birthdays').reply;
  assert.ok(reply.indexOf('Dad') < reply.indexOf('Mom'));
  assert.ok(reply.indexOf('Mom') < reply.indexOf('Maya'));
  assert.match(reply, /in 7 days/);
});

test('events add, duplicate refused, list', () => {
  const state = blankState();
  assert.match(run(state, 'add event family dinner on 2027-01-05').reply,
    /in 7 days/);
  assert.match(run(state, 'add event family dinner on 2027-01-05').reply,
    /already saved/);
  assert.match(run(state, 'events').reply, /Upcoming events/);
});

test('gift ideas, budget total, bought', () => {
  const state = withFamily();
  assert.match(run(state, 'gift idea for Maya sketchbook budget 40').reply,
    /Nothing was bought/);
  run(state, 'gift idea for Dad chess set budget 60');
  assert.match(run(state, 'gifts').reply, /Open gift budget total: 100/);
  run(state, 'bought gift 1');
  assert.match(run(state, 'gifts').reply, /Open gift budget total: 60/);
});

test('gift for unknown member refused', () => {
  const state = withFamily();
  assert.match(run(state, 'gift idea for Zoe scarf').reply,
    /No member named Zoe/);
  assert.strictEqual(state.gifts.length, 0);
});

test('assign and done task', () => {
  const state = withFamily();
  assert.match(run(state, 'assign task buy flowers to Maya').reply,
    /No message was sent/);
  assert.match(run(state, 'tasks').reply, /buy flowers \(Maya\)/);
  run(state, 'done task 1');
  assert.match(run(state, 'tasks').reply, /All clear/);
});

test('call cadence', () => {
  const state = withFamily();
  assert.match(run(state, 'who should I call').reply,
    /no contact logged yet/);
  run(state, 'called Maya');
  run(state, 'messaged Dad');
  run(state, 'visited Mom');
  assert.match(run(state, 'who should I call').reply, /Nobody is overdue/);
  const later = new Date(NOW.getTime() + 15 * 86400000);
  assert.match(run(state, 'who should I call', later).reply, /15 days ago/);
});

test('notes and important dates', () => {
  const state = withFamily();
  run(state, 'note for Dad prefers morning calls');
  assert.match(run(state, 'notes for Dad').reply, /morning calls/);
  run(state, 'important date parents anniversary 2015-06-20');
  const reply = run(state, 'important dates').reply;
  assert.match(reply, /2027-06-20/);
  assert.match(reply, /12 years since 2015-06-20/);
});

test('memory clear is approval gated', () => {
  const state = blankState();
  run(state, 'remember gift budget is 200');
  assert.match(run(state, 'what do you remember').reply,
    /gift budget is 200/);
  assert.match(run(state, 'forget everything').reply, /Approval #1 needed/);
  run(state, 'reject 1');
  assert.notDeepStrictEqual(state.preferences, {});
  run(state, 'forget everything');
  run(state, 'approve 2');
  assert.deepStrictEqual(state.preferences, {});
});

test('delete all members approval flow with snooze and edit', () => {
  const state = withFamily();
  run(state, 'delete all members');
  assert.strictEqual(state.members.length, 3);
  run(state, 'snooze approval 1');
  run(state, 'edit approval 1 checked twice');
  assert.match(run(state, 'approve 1').reply,
    /Deleted all 3 family members/);
  assert.strictEqual(state.members.length, 0);
});

test('reminders, follow ups, briefing', () => {
  const state = withFamily();
  run(state, 'add event family dinner on 2027-01-05');
  run(state, 'remind me tomorrow to call Dad');
  assert.match(run(state, 'reminders').reply, /2026-12-30/);
  run(state, 'follow up on school forms');
  const reply = run(state, 'briefing').reply;
  assert.match(reply, /Members saved: 3/);
  assert.match(reply, /family dinner/);
  assert.match(reply, /Worth a call/);
});

test('general question is offline demo without a key', () => {
  const state = blankState();
  const result = run(state, 'what is the capital of France');
  assert.strictEqual(result.tool, 'demo');
  assert.match(result.reply, /Offline demo mode/);
});

test('gemini answer passes through when provided', () => {
  const state = blankState();
  const result = handle(state, 'hello', { now: NOW, geminiAnswer: 'Hi there.' });
  assert.strictEqual(result.tool, 'gemini');
  assert.strictEqual(result.reply, 'Hi there.');
});

test('help and voice fallback', () => {
  const state = blankState();
  assert.match(run(state, 'help').reply, /KinPilot commands/);
  assert.match(run(state, 'voice').reply, /typed input always works/);
});
