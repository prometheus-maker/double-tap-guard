# Double-tap Guard

On a phone I read in reading view. A second tap lands by accident — one-handed on a bus, or with shaky hands — and the note opens the editor mid-sentence. On a forum thread asking for a way to turn that off, 66 people added their like ([forum request](https://forum.obsidian.md/t/turn-off-or-customize-double-tap-to-switch-to-editing-view/110322)).

This plugin blocks the double-tap on mobile. Reading view stays reading view; I switch to edit mode on purpose with a long-press, the edit button in the note toolbar, the menu, or the **Enter edit mode** command.

![Double-tap stays in reading view; holding a finger down opens edit mode](docs/demo.gif)

![Reading view on an emulated phone, caption: Double-tap stays reading, long-press or the toolbar edit button edits](docs/mobile.png)

## What it does

Double-tapping the note text in reading view no longer switches to edit mode. The tap still reaches Obsidian: links open, task checkboxes tick, tags work, embedded notes and bases keep their own behaviour, and touch scrolling is unchanged.

Holding one finger still on the note text for 500 ms switches to edit mode (300 to 1000 ms in 50 ms steps). I move the finger and it becomes a scroll or drag instead. Long-press on links, checkboxes, buttons, embedded notes and bases, and media is left to those elements. On Android, where the system reports a long-press as a context menu, the hold opens edit mode at once instead of the text menu.

The edit button in the note's top bar, the three-dot menu, the mobile toolbar, and the plugin's **Enter edit mode** command all still open the editor. A second command, **Toggle reading view protection**, pauses and resumes the guard without opening settings.

Desktop is not changed. On desktop the plugin adds no listeners and no commands; Obsidian behaves as if it were not installed.

![The plugin's settings tab on an emulated phone](docs/settings.png)

## Settings

| Setting | Default | Effect |
|---|---|---|
| Block double-tap to edit | On | Off: Obsidian's own double-tap returns at once. |
| Long-press to edit | On | Off: only the toolbar button, menu and command open the editor. |
| Long-press time | 500 ms | How long the finger stays still before edit mode opens. |

The three settings are the only thing stored, in the plugin's own `data.json` in your vault's `.obsidian` folder. No network access and no telemetry.

## How it was tested

`npm test` runs 9 unit tests on the guard decision, the pointer-type rewrite and the long-press detector (timer, movement tolerance, second finger, cancel), plus 5 static tests for the directory rules: manifest fields, matching versions and lockfile, no network or eval calls, no regex lookbehind, no `instanceof HTMLElement`, no `!important` or `:has`, and the docs files.

`test/e2e.py` drives real Obsidian 1.15 headless through `~/prometheus/tools/obsidian/rig.py`:

- Phone emulation (`app.emulateMobile(true)`, 390 x 844): 27 checks passed. Double-taps 110 ms and 320 ms apart stay in reading view; single-tap link and checkbox still work; a swipe still scrolls 449 px; a 150 ms press does nothing; a held press enters edit mode while the finger is still down; movement cancels; long-press on a link or an embedded note does nothing; a context-menu long-press edits at once; the toolbar button and **Enter edit mode** command open the editor once; the settings UI saves the toggle and slider changes; **Toggle reading view protection** saves both states; turning the block off brings Obsidian's own double-tap back; no page errors.
- Desktop: 7 checks passed. The plugin loads, registers no commands, leaves Obsidian's own reading-view touch double-tap behaviour unchanged, and a held touch pointer does nothing.

The GIF and screenshots come from Obsidian 1.15's built-in mobile emulation (`test/screenshots.py`), not from a physical phone. Nothing here has run on a real Android or iOS device yet.

## Install

Not in the community plugin directory yet. Manual install: copy `main.js` and `manifest.json` into `<vault>/.obsidian/plugins/double-tap-guard/`, then enable **Double-tap Guard** in Settings → Community plugins.

## Limits

The guard works by giving touch `pointerdown` events in reading view the pointer type `mouse`, so Obsidian's double-tap detector skips them; the forum workaround does the same. That depends on Obsidian's current reading-view code and was tested on 1.15. Long-press on text opens the editor instead of selecting text, so turn **Long-press to edit** off if you select text by holding. Reading view only; the editor is untouched.

MIT licence.
