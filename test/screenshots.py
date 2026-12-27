#!/home/prometheus/.local/venv-pw/bin/python
"""Makes docs/demo.gif, docs/mobile.png and docs/settings.png in Obsidian 1.15's built-in mobile emulation
(app.emulateMobile(true), 390x844 phone viewport). Run: ~/.local/venv-pw/bin/python test/screenshots.py
The caption bars are drawn in the page for the docs only; the plugin ships no CSS or DOM overlays."""
import json, pathlib, sys, tempfile
sys.path.insert(0, "/home/prometheus/prometheus/tools/obsidian")
from rig import Obsidian
from PIL import Image

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
PLUGIN = str(ROOT)
TMP = pathlib.Path(tempfile.mkdtemp(prefix="dtg-shots-"))

NOTE = """The quiet carriage is the best place to read. I want to scroll and turn pages, not end up with a text cursor in the middle of a paragraph.

- [ ] Check the timetable at the next stop

> [!note] Reading should stay reading.

A double-tap while holding the phone one-handed is easy to do by accident. With Double-tap Guard the note stays still, and holding a finger down opens the editor when I really mean it.

%%Book a seat by the window%%
"""

CAPTION_JS = """([title, sub, progress]) => {
    let bar = document.getElementById('dtg-caption');
    if (!bar) {
        bar = document.createElement('div');
        bar.id = 'dtg-caption';
        bar.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:99999;padding:14px 16px 18px;' +
            'background:#14141A;color:#F3F1EE;font-family:var(--font-interface),sans-serif;' +
            'pointer-events:none;box-shadow:0 -1px 0 rgba(255,255,255,0.08)';
        bar.innerHTML = '<div id="dtg-title" style="font-size:17px;font-weight:600;line-height:1.25;white-space:nowrap"></div>' +
            '<div id="dtg-sub" style="font-size:13px;color:#C9C5CE;margin-top:2px"></div>' +
            '<div id="dtg-track" style="height:4px;margin-top:10px;background:#2A2A35;border-radius:2px;overflow:hidden;display:none">' +
            '<div id="dtg-fill" style="height:100%;width:0;background:#FF4D2E"></div></div>' +
            '<div style="font-size:10px;color:#A19DA6;margin-top:8px">Built-in phone emulation in Obsidian 1.15 (390 x 844)</div>';
        document.body.appendChild(bar);
    }
    document.getElementById('dtg-title').textContent = title;
    document.getElementById('dtg-sub').textContent = sub;
    const track = document.getElementById('dtg-track');
    track.style.display = progress === null ? 'none' : 'block';
    if (progress !== null) document.getElementById('dtg-fill').style.width = Math.round(progress * 100) + '%';
}"""

RIPPLE_JS = """([x, y, r, alpha]) => {
    let el = document.getElementById('dtg-ripple');
    if (!el) {
        el = document.createElement('div');
        el.id = 'dtg-ripple';
        el.style.cssText = 'position:fixed;z-index:99998;pointer-events:none;border-radius:50%;border:2px solid #FF4D2E;background:rgba(255,77,46,0.16);box-sizing:border-box;transform:translate(-50%,-50%)';
        document.body.appendChild(el);
    }
    el.style.left = x + 'px'; el.style.top = y + 'px'; el.style.width = el.style.height = (2 * r) + 'px'; el.style.opacity = alpha;
}"""


def clear_overlays(w):
    w.evaluate("() => { document.getElementById('dtg-ripple')?.remove(); }")


def main():
    vault = pathlib.Path(tempfile.mkdtemp(prefix="dtg-shots-vault-"))
    (vault / "Reading on the train.md").write_text(NOTE)
    frames = []
    with Obsidian(vault, plugins=[PLUGIN], size=(390, 844)) as w:
        w.set_default_timeout(15000)
        w.set_viewport_size({"width": 390, "height": 844})
        w.evaluate("() => app.emulateMobile(true)")
        for _ in range(60):
            w.wait_for_timeout(500)
            try:
                if w.evaluate("() => !!(window.app && app.workspace && app.workspace.layoutReady)"):
                    break
            except Exception:
                pass
        w.wait_for_timeout(1200)
        btn = w.locator("button", has_text="Trust author and enable plugins")
        if btn.count():
            btn.first.click()
            w.wait_for_timeout(1500)
        w.evaluate("""async () => {
            if (!app.plugins.isEnabled()) await app.plugins.setEnable(true);
            if (!app.plugins.plugins['double-tap-guard']) { await app.plugins.loadManifests(); await app.plugins.enablePlugin('double-tap-guard'); }
        }""")
        w.wait_for_timeout(600)
        w.evaluate("async () => { await app.workspace.getLeaf(false).openFile(app.vault.getAbstractFileByPath('Reading on the train.md')); }")
        w.wait_for_timeout(1500)
        mode = lambda: json.loads(w.evaluate("() => JSON.stringify(app.workspace.activeLeaf.getViewState())"))["state"].get("mode")
        if mode() != "preview":
            w.evaluate("() => app.commands.executeCommandById('markdown:toggle-preview')")
            w.wait_for_timeout(1200)
        p = w.evaluate("""() => {
            for (const el of document.querySelectorAll('.markdown-reading-view .markdown-preview-view p')) {
                const r = el.getBoundingClientRect();
                if (r.top > 180 && r.bottom < 520 && r.width > 100) return { x: r.left + r.width * 0.42, y: r.top + 22, top: r.top };
            }
            return null;
        }""")
        cdp = w.context.new_cdp_session(w)

        def tstart(x, y):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y, "id": 1}]})

        def tend():
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

        def shot(name):
            path = TMP / name
            w.screenshot(path=str(path))
            return path

        # Docs-only annotation: the emulated phone clips the bookmark button beside the edit button; hide that
        # one button so the toolbar is readable. The caret is kept visible (no blink) in the edit frame.
        w.evaluate("""() => {
            const st = document.createElement('style');
            st.id = 'dtg-docs-style';
            st.textContent = '.workspace-leaf.mod-active .view-header .view-action.mod-bookmark{display:none}' +
                '.cm-cursor{animation:none;opacity:1}';
            document.head.appendChild(st);
        }""")

        # 1. Before: reading view, invite a double-tap.
        w.evaluate(CAPTION_JS, ["Double-tap the note", "One tap, then a second tap", None])
        w.evaluate(RIPPLE_JS, [p["x"], p["y"], 28, 0.9])
        w.wait_for_timeout(250)
        frames.append((shot("f1.png"), 900))
        w.evaluate(RIPPLE_JS, [p["x"], p["y"], 30, 1.0])
        w.wait_for_timeout(120)
        frames.append((shot("f2.png"), 450))
        # 2. Two real taps arrive; with the plugin the view stays in reading mode.
        tstart(p["x"], p["y"])
        w.wait_for_timeout(35)
        tend()
        w.wait_for_timeout(110)
        tstart(p["x"], p["y"])
        w.wait_for_timeout(35)
        tend()
        w.wait_for_timeout(450)
        assert mode() == "preview", mode()
        w.evaluate(CAPTION_JS, ["Still reading", "Double-tap blocked, no accidental edit", None])
        w.evaluate(RIPPLE_JS, [p["x"], p["y"], 38, 0.55])
        w.wait_for_timeout(150)
        frames.append((shot("f3.png"), 1500))
        # 3. Hold: real touch, progress bar synced to the 500 ms threshold.
        clear_overlays(w)
        w.evaluate(CAPTION_JS, ["Hold to edit", "Keep the finger still on the text", 0])
        w.evaluate("""() => {
            window.__dtgT0 = performance.now();
            window.__dtgProg = () => {
                const el = document.getElementById('dtg-fill');
                if (!el) return;
                el.style.width = Math.min(100, (performance.now() - window.__dtgT0) / 500 * 100) + '%';
                if (performance.now() - window.__dtgT0 < 520) requestAnimationFrame(window.__dtgProg);
            };
            requestAnimationFrame(window.__dtgProg);
        }""")
        w.evaluate(RIPPLE_JS, [p["x"], p["y"], 22, 1.0])
        tstart(p["x"], p["y"])
        w.wait_for_timeout(330)
        frames.append((shot("f4.png"), 500))
        w.wait_for_timeout(360)  # past 500 ms: the plugin enters edit mode while held
        tend()
        w.wait_for_timeout(700)
        assert mode() == "source", mode()
        clear_overlays(w)
        w.evaluate("""() => { const v = app.workspace.activeLeaf.view; if (v.editor) { v.editor.focus(); v.editor.setCursor({ line: 0, ch: 4 }); } }""")
        w.wait_for_timeout(300)
        w.evaluate(CAPTION_JS, ["Edit mode", "Long-press or the toolbar button", None])
        w.wait_for_timeout(300)
        frames.append((shot("f5.png"), 2200))

        # Static screenshot: reading view with the guard on.
        clear_overlays(w)
        w.evaluate("() => app.commands.executeCommandById('markdown:toggle-preview')")
        w.wait_for_timeout(1200)
        assert mode() == "preview", mode()
        w.evaluate("() => { const s = document.querySelector('.markdown-reading-view .markdown-preview-view'); if (s) s.scrollTop = 0; }")
        w.evaluate(CAPTION_JS, ["Double-tap stays reading", "Long-press or the toolbar edit button edits", None])
        w.wait_for_timeout(300)
        w.screenshot(path=str(DOCS / "mobile.png"))

        # Settings tab screenshot (no caption bar over the settings sheet).
        w.evaluate("() => { document.getElementById('dtg-caption')?.remove(); document.getElementById('dtg-docs-style')?.remove(); }")
        w.evaluate("() => { app.setting.open(); app.setting.openTabById('double-tap-guard'); }")
        w.wait_for_timeout(700)
        settings_png = TMP / "settings-full.png"
        w.screenshot(path=str(settings_png))
    # Crop the empty sheet background below the three settings.
    Image.open(settings_png).crop((0, 0, 390, 650)).save(DOCS / "settings.png")

    # Build the GIF.
    imgs = [(Image.open(f).convert("RGB"), ms) for f, ms in frames]
    out = DOCS / "demo.gif"
    imgs[0][0].save(out, save_all=True, append_images=[im for im, _ in imgs[1:]], duration=[ms for _, ms in imgs], loop=0, optimize=True)
    print("wrote", out, out.stat().st_size, "bytes")
    print("wrote", DOCS / "mobile.png", (DOCS / "mobile.png").stat().st_size, "bytes")
    print("wrote", DOCS / "settings.png", (DOCS / "settings.png").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
