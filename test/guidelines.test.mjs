// Static checks for the Obsidian directory guidelines: manifest, files, no network, no telemetry.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const read = (p) => readFileSync(path.join(root, p), "utf8");
const manifest = JSON.parse(read("manifest.json"));
const pkg = JSON.parse(read("package.json"));
const versions = JSON.parse(read("versions.json"));

test("manifest has the fields the directory needs", () => {
	assert.equal(manifest.id, "double-tap-guard");
	assert.equal(manifest.name, "Double-tap Guard");
	assert.equal(manifest.isDesktopOnly, false, "must run on mobile");
	assert.match(manifest.version, /^\d+\.\d+\.\d+$/);
	assert.ok(manifest.minAppVersion && manifest.author && manifest.description);
	assert.ok(!/obsidian/i.test(manifest.description), "description must not contain the app name");
	assert.ok(manifest.description.length <= 250);
	for (const k of ["id", "name", "version", "minAppVersion", "description", "author", "isDesktopOnly"]) assert.ok(k in manifest, k);
});

test("versions.json, package.json and the lockfile agree with the manifest", () => {
	assert.equal(versions[manifest.version], manifest.minAppVersion);
	assert.equal(pkg.version, manifest.version);
	assert.ok(existsSync(path.join(root, "package-lock.json")), "lockfile for build verification");
	const lock = JSON.parse(read("package-lock.json"));
	assert.equal(lock.packages[""].version, manifest.version);
	assert.equal(lock.packages[""].name, manifest.id);
});

test("no network, telemetry, eval or innerHTML anywhere in the plugin source or build", () => {
	const files = ["src/main.ts", "src/logic.ts", "main.js"];
	const banned = [/requestUrl\s*\(/, /\bfetch\s*\(/, /XMLHttpRequest/, /WebSocket/, /sendBeacon/, /\beval\s*\(/, /new\s+Function\s*\(/, /innerHTML\s*=/];
	for (const f of files) {
		assert.ok(existsSync(path.join(root, f)), `${f} exists (run npm run build)`);
		const text = read(f);
		for (const re of banned) assert.doesNotMatch(text, re, `${f} matches ${re}`);
	}
});

test("source follows the directory's lint rules (no lookbehind, no instanceof HTMLElement, no !important/:has, no this alias)", () => {
	for (const f of ["src/main.ts", "src/logic.ts"]) {
		const text = read(f);
		assert.doesNotMatch(text, /\(\?<[=!]/, `${f}: regex lookbehind fails on iOS before 16.4`);
		assert.doesNotMatch(text, /instanceof\s+HTMLElement/, `${f}: use el.instanceOf(HTMLElement)`);
		assert.doesNotMatch(text, /const\s+\w+\s*=\s*this\s*;/, `${f}: this aliased to a local`);
		assert.doesNotMatch(text, /new Array\(/, `${f}: new Array()`);
	}
	for (const f of ["styles.css"]) {
		if (!existsSync(path.join(root, f))) continue;
		const css = read(f);
		assert.ok(!css.includes("!important"), `${f}: !important`);
		assert.ok(!css.includes(":has("), `${f}: :has()`);
	}
});

test("README shows the demo GIF and screenshot from the mobile emulator, and says what it stores", () => {
	const readme = read("README.md");
	assert.match(readme, /docs\/demo\.gif/);
	assert.match(readme, /docs\/mobile\.png/);
	assert.match(readme, /no network|nothing leaves|no telemetry/i);
	for (const img of ["docs/demo.gif", "docs/mobile.png"]) {
		assert.ok(existsSync(path.join(root, img)), `${img} exists`);
		assert.ok(statSync(path.join(root, img)).size > 5000, `${img} is a real image`);
	}
});
