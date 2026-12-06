import assert from "node:assert/strict";
import { test } from "node:test";

import { DEFAULTS, parseSettings, reminders, timeLabel, toEvents, toGames, toParams, upcoming, type ApiGame, type Settings } from "./calendar.ts";

// npm test runs with TZ=America/New_York, so local times below are Eastern.
const local = (y: number, m: number, d: number, h = 0, min = 0) => new Date(y, m - 1, d, h, min);

const game = (over: Partial<ApiGame>): ApiGame => ({
  uid: "g",
  sport: "mbb",
  title: "Men's Basketball vs Purdue",
  start: "2027-01-10T17:00:00Z",
  end: "2027-01-10T19:00:00Z",
  home: true,
  location: "College Park, MD",
  links: [],
  ...over,
});

const settings = (over: Partial<Settings>): Settings => ({ ...DEFAULTS, ...over });

test("a timed game is on the local day it starts", () => {
  const [g] = toGames([game({ start: "2026-12-09T01:30:00Z", end: "2026-12-09T03:30:00Z" })]);
  assert.deepEqual(g.at, new Date("2026-12-09T01:30:00Z"));
  assert.deepEqual(g.s, local(2026, 12, 8));
  assert.deepEqual(g.e, g.s);
});

test("a timed game ending after local midnight stays one day", () => {
  const [g] = toGames([game({ start: "2027-02-15T03:00:00Z", end: "2027-02-15T05:00:00Z" })]);
  assert.deepEqual([g.s, g.e], [local(2027, 2, 14), local(2027, 2, 14)]);
});

test("a date-only game's exclusive end becomes its last day", () => {
  const [g] = toGames([game({ start: "2027-03-03", end: "2027-03-07" })]);
  assert.equal(g.at, undefined);
  assert.deepEqual([g.s, g.e], [local(2027, 3, 3), local(2027, 3, 6)]);
});

test("a date-only range crossing a month ends on the right day", () => {
  const [g] = toGames([game({ start: "2027-02-27", end: "2027-03-02" })]);
  assert.deepEqual(g.e, local(2027, 3, 1));
});

test("a date-only game never ends before it starts", () => {
  const [single, same] = toGames([game({ start: "2027-03-03", end: "2027-03-04" }), game({ start: "2027-03-03", end: "2027-03-03" })]);
  assert.deepEqual(single.e, single.s);
  assert.deepEqual(same.e, same.s);
});

test("timed game reminders are N x 24 hours before, and day of is 2 hours before", () => {
  const [g] = toGames([game({ start: "2027-01-10T17:00:00Z" })]);
  assert.deepEqual(reminders(g, settings({ alerts: [7, 1, 0] }), local(2026, 12, 1)), [
    new Date("2027-01-03T17:00:00Z"),
    new Date("2027-01-09T17:00:00Z"),
    new Date("2027-01-10T15:00:00Z"),
  ]);
});

test("timed game reminders keep 24 hours across a daylight saving change", () => {
  // DST starts Mar 14, 2027: a 7 PM EDT game gets its 1-day reminder at 6 PM EST.
  const [g] = toGames([game({ start: "2027-03-14T23:00:00Z" })]);
  const [r] = reminders(g, settings({ alerts: [1] }), local(2027, 1, 1));
  assert.deepEqual(r, new Date("2027-03-13T23:00:00Z"));
  assert.equal(r.getHours(), 18);
});

test("reminders already past are dropped", () => {
  const [g] = toGames([game({ start: "2027-01-10T17:00:00Z" })]);
  assert.deepEqual(reminders(g, settings({ alerts: [1, 0] }), new Date("2027-01-10T12:00:00Z")), [
    new Date("2027-01-10T15:00:00Z"),
  ]);
});

test("academic and date-only reminders fire at the chosen hour", () => {
  const [academic] = toEvents([{ title: "Spring Break", term: "Spring Semester", start: "2027-03-15", end: "2027-03-19", category: "break" }]);
  const [tba] = toGames([game({ start: "2027-03-03", end: "2027-03-07" })]);
  const s = settings({ alerts: [1], hour: 8 });
  assert.deepEqual(reminders(academic, s, local(2027, 1, 1)), [local(2027, 3, 14, 8)]);
  assert.deepEqual(reminders(tba, s, local(2027, 1, 1)), [local(2027, 3, 2, 8)]);
});

test("upcoming keeps picked sports, home games unless away is on, and today's games", () => {
  const games = toGames([
    game({ uid: "home" }),
    game({ uid: "away", home: false }),
    game({ uid: "wbb", sport: "wbb" }),
    game({ uid: "past", start: "2027-01-09T17:00:00Z", end: "2027-01-09T19:00:00Z" }),
  ]);
  const now = local(2027, 1, 10, 20);
  assert.deepEqual(upcoming(games, settings({ sports: ["mbb"] }), now).map((g) => g.uid), ["home"]);
  assert.deepEqual(upcoming(games, settings({ sports: ["mbb"], away: true }), now).map((g) => g.uid), ["home", "away"]);
  assert.deepEqual(upcoming(games, settings({}), now), []);
});

test("upcoming orders same-day games by start time, after earlier all-day events", () => {
  const events = [
    ...toGames([
      game({ uid: "late", start: "2027-01-10T23:00:00Z" }),
      game({ uid: "early", start: "2027-01-10T17:00:00Z" }),
    ]),
    ...toEvents([{ title: "Classes Begin", term: "Spring Semester", start: "2027-01-10", end: "2027-01-10", category: "classes" }]),
  ];
  const rows = upcoming(events, settings({ sports: ["mbb"] }), local(2027, 1, 1));
  assert.deepEqual(rows.map((r) => r.uid ?? r.title), ["Classes Begin", "early", "late"]);
});

test("game settings round-trip through the URL, and old URLs get the defaults", () => {
  const s = settings({ sports: ["football", "wbb"], away: true });
  assert.deepEqual(parseSettings("?" + toParams(s)), s);
  assert.deepEqual(parseSettings("?alerts=7,1&hour=9&cats=break&terms=fall"), {
    ...DEFAULTS,
    alerts: [7, 1],
    cats: ["break"],
    terms: ["fall"],
  });
  assert.deepEqual(parseSettings("?sports=football,curling").sports, ["football"]);
});

test("timeLabel shows hours and minutes", () => {
  assert.equal(timeLabel(local(2027, 1, 10, 19, 30)), "7:30 PM");
  assert.equal(timeLabel(local(2027, 1, 10, 12)), "12:00 PM");
});
