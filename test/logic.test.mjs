import { test } from "node:test";
import assert from "node:assert/strict";
import {
	DEFAULTS, MAX_LONG_PRESS, MIN_LONG_PRESS, MOVE_TOLERANCE, LongPressDetector, decide,
	isExcludedTarget, neutralizePointerType, normalizeSettings,
} from "../build/logic.mjs";

test("defaults: block on, long-press on, 500 ms", () => {
	assert.deepEqual(DEFAULTS, { enabled: true, longPress: true, longPressMs: 500 });
});

test("normalizeSettings fills bad values and clamps the time", () => {
	assert.deepEqual(normalizeSettings(undefined), DEFAULTS);
	assert.deepEqual(normalizeSettings({}), DEFAULTS);
	assert.deepEqual(normalizeSettings({ enabled: false, longPress: false, longPressMs: 600 }), { enabled: false, longPress: false, longPressMs: 600 });
	assert.equal(normalizeSettings({ longPressMs: 10 }).longPressMs, MIN_LONG_PRESS);
	assert.equal(normalizeSettings({ longPressMs: 99999 }).longPressMs, MAX_LONG_PRESS);
	assert.equal(normalizeSettings({ longPressMs: 437 }).longPressMs, 450);
	assert.equal(normalizeSettings({ longPressMs: NaN }).longPressMs, 500);
	assert.equal(normalizeSettings({ enabled: "no" }).enabled, true);
	assert.equal(normalizeSettings({ longPress: 0 }).longPress, true);
});

test("decide: only touch in reading view on mobile with the setting on", () => {
	const s = DEFAULTS;
	assert.deepEqual(decide(true, s, "touch", true, false), { rewrite: true, longPress: true });
	assert.deepEqual(decide(false, s, "touch", true, false), { rewrite: false, longPress: false }, "desktop untouched");
	assert.deepEqual(decide(true, { ...s, enabled: false }, "touch", true, false), { rewrite: false, longPress: false });
	assert.deepEqual(decide(true, s, "mouse", true, false), { rewrite: false, longPress: false });
	assert.deepEqual(decide(true, s, "pen", true, false), { rewrite: false, longPress: false });
	assert.deepEqual(decide(true, s, "touch", false, false), { rewrite: false, longPress: false }, "outside reading view");
	assert.deepEqual(decide(true, s, "touch", true, true), { rewrite: true, longPress: false }, "links: block double-tap, no long-press edit");
	assert.deepEqual(decide(true, { ...s, longPress: false }, "touch", true, false), { rewrite: true, longPress: false });
});

test("neutralizePointerType hides a touch pointerdown from the double-tap detector", () => {
	const ev = { get pointerType() { return "touch"; } };
	assert.equal(neutralizePointerType(ev), true);
	assert.equal(ev.pointerType, "mouse");
	assert.equal(neutralizePointerType(ev), false, "already rewritten");
	assert.equal(neutralizePointerType({ pointerType: "mouse" }), false);
	assert.equal(neutralizePointerType({ pointerType: "pen" }), false);
	assert.equal(neutralizePointerType({ pointerType: "touch" }), true);
	const frozen = Object.freeze({ pointerType: "touch" });
	assert.equal(neutralizePointerType(frozen), false, "never throws when the event cannot be changed");
});

test("isExcludedTarget: links, checkboxes, embeds and controls; plain text is not", () => {
	const make = (matched) => ({ closest: (sel) => (sel.includes("a") && matched === "link" ? {} : matched === "embed" && sel.includes(".internal-embed") ? {} : null) });
	assert.equal(isExcludedTarget(make("link")), true);
	assert.equal(isExcludedTarget(make("embed")), true);
	assert.equal(isExcludedTarget(make("text")), false);
	assert.equal(isExcludedTarget(null), false);
	assert.equal(isExcludedTarget({}), false);
});

test("LongPressDetector fires once after the time when the finger stays still", () => {
	const d = new LongPressDetector({ ms: 500 });
	assert.equal(d.pending, false);
	assert.equal(d.down(1, 100, 100, 1000), true);
	assert.equal(d.pending, true);
	assert.equal(d.elapsed(1499), false);
	assert.equal(d.pending, true);
	assert.equal(d.elapsed(1500), true);
	assert.equal(d.pending, false);
	assert.equal(d.elapsed(2000), false, "fires only once");
});

test("LongPressDetector cancels when the finger lifts early or is cancelled", () => {
	const d = new LongPressDetector({ ms: 500 });
	d.down(1, 100, 100, 0);
	d.up(2);
	assert.equal(d.pending, true, "another pointer lifting does not cancel");
	d.up(1);
	assert.equal(d.pending, false);
	assert.equal(d.elapsed(600), false);
	d.down(3, 10, 10, 1000);
	d.cancel();
	assert.equal(d.elapsed(2000), false);
});

test("LongPressDetector cancels after moving past the tolerance, not before", () => {
	const d = new LongPressDetector({ ms: 500 });
	d.down(1, 100, 100, 0);
	assert.equal(d.move(1, 105, 100), true, "5 px is still a hold");
	assert.equal(d.move(1, 110, 100), true, `total ${MOVE_TOLERANCE} px is the limit`);
	assert.equal(d.move(1, 111, 100), false, "one more pixel cancels");
	assert.equal(d.pending, false);
	assert.equal(d.elapsed(600), false);
	assert.equal(d.move(99, 0, 0), false);
});

test("LongPressDetector: slow drift adds up, a second finger cancels", () => {
	const d = new LongPressDetector({ ms: 500 });
	d.down(1, 0, 0, 0);
	assert.equal(d.move(1, 0, 4), true);
	assert.equal(d.move(1, 0, 8), true, "8 px total");
	assert.equal(d.move(1, 0, 12), false, "12 px total cancels");
	const e = new LongPressDetector({ ms: 500 });
	assert.equal(e.down(1, 50, 50, 0), true);
	assert.equal(e.down(2, 60, 60, 50), false, "second finger cancels the hold");
	assert.equal(e.pending, false);
	assert.equal(e.elapsed(1000), false);
});
