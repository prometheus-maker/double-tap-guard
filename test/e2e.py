#!/home/prometheus/.local/venv-pw/bin/python
"""End-to-end tests in real Obsidian 1.15 (tools/obsidian/rig.py).

Mobile suite: Obsidian's built-in mobile emulation (app.emulateMobile(true), phone viewport 390x844).
Desktop suite: plain desktop Obsidian, proving the plugin never touches desktop behaviour.
Run: ~/.local/venv-pw/bin/python test/e2e.py
"""
import json, pathlib, sys, tempfile
sys.path.insert(0, "/home/prometheus/prometheus/tools/obsidian")
from rig import Obsidian

HERE = pathlib.Path(__file__).parent
PLUGIN = str(HERE.parent)
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + ((": " + str(detail)) if detail else ""), flush=True)


def wait_app(w, tries=60):
    for _ in range(tries):
        w.wait_for_timeout(500)
        try:
            if w.evaluate("() => !!(window.app && app.workspace && app.workspace.layoutReady)"):
                return True
        except Exception:
            pass
    return False


def enable_plugin(w):
    btn = w.locator("button", has_text="Trust author and enable plugins")
    if btn.count():
        btn.first.click()
        w.wait_for_timeout(1500)
    w.evaluate("""async () => {
        if (!app.plugins.isEnabled()) await app.plugins.setEnable(true);
        if (!app.plugins.plugins['double-tap-guard']) {
            await app.plugins.loadManifests();
            await app.plugins.enablePlugin('double-tap-guard');
        }
    }""")
    w.wait_for_timeout(500)


POINT_JS = """([sel, minY, maxY, skipEmbed]) => {
    for (const el of document.querySelectorAll(sel)) {
        if (skipEmbed && el.closest('.markdown-embed')) continue;
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) continue;
        if (r.top < minY || r.bottom > maxY) continue;
        return { x: r.left + Math.min(60, Math.max(10, r.width / 2)), y: r.top + Math.min(r.height / 2, 14) };
    }
    return null;
}"""

TOOLBAR_JS = """() => {
    const leaf = document.querySelector('.workspace-leaf.mod-active') || document;
    for (const b of leaf.querySelectorAll('.view-header .clickable-icon, .view-header .view-action')) {
        const a = b.getAttribute('aria-label') || '';
        if (/edit/i.test(a) && /reading|edit/i.test(a)) {
            const r = b.getBoundingClientRect();
            if (r.width > 4 && r.height > 4) return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
        }
    }
    return null;
}"""


def read_json(path):
    try:
        return json.loads(pathlib.Path(path).read_text())
    except Exception:
        return None


def mobile_suite():
    print("== mobile emulation suite ==", flush=True)
    vault = pathlib.Path(tempfile.mkdtemp(prefix="dtg-mobile-"))
    (vault / "Target.md").write_text("# Target\n\nArrived at the target note.\n")
    filler = "".join(f"Paragraph {i}: reading should be calm and a double tap should never open the editor by accident.\n\n" for i in range(1, 40))
    (vault / "Test.md").write_text(
        "# Reading on a phone\n\nSome text to read with a [[Target|link to target]] inside.\n\n"
        "- [ ] Task one\n\n![[Target]]\n\n" + filler
    )
    data_file = vault / ".obsidian/plugins/double-tap-guard/data.json"
    errs = []
    with Obsidian(vault, plugins=[PLUGIN], size=(390, 844)) as w:
        w.set_default_timeout(15000)
        w.on("pageerror", lambda e: errs.append(str(e)[:300]))
        w.set_viewport_size({"width": 390, "height": 844})
        w.evaluate("() => app.emulateMobile(true)")
        ok_app = wait_app(w)
        check("mobile emulation: Obsidian reloads into phone mode", ok_app and w.evaluate("() => document.body.classList.contains('is-mobile') && document.body.classList.contains('is-phone')"))
        enable_plugin(w)
        check("mobile: plugin loaded", w.evaluate("() => !!app.plugins.plugins['double-tap-guard']"))
        check("mobile: commands registered (Platform.isMobile is true inside the plugin)", w.evaluate("() => !!app.commands.commands['double-tap-guard:enter-edit-mode'] && !!app.commands.commands['double-tap-guard:toggle-guard']"))
        check("mobile: defaults saved as block on, long-press on, 500 ms", w.evaluate("() => { const s = app.plugins.plugins['double-tap-guard'].settings; return s.enabled === true && s.longPress === true && s.longPressMs === 500; }"))

        def state():
            return json.loads(w.evaluate("() => JSON.stringify(app.workspace.activeLeaf.getViewState())")).get("state", {})

        def mode():
            return state().get("mode")

        def active_path():
            return w.evaluate("() => app.workspace.getActiveFile()?.path")

        def to_preview():
            if mode() != "preview":
                w.evaluate("() => app.commands.executeCommandById('markdown:toggle-preview')")
                w.wait_for_timeout(900)
            w.wait_for_timeout(200)

        def open_test():
            w.evaluate("async () => { const f = app.vault.getAbstractFileByPath('Test.md'); await app.workspace.getLeaf(false).openFile(f); }")
            w.wait_for_timeout(1300)
            to_preview()
            w.evaluate("() => { const s = document.querySelector('.markdown-reading-view .markdown-preview-view'); if (s) s.scrollTop = 0; }")
            w.wait_for_timeout(300)

        cdp = w.context.new_cdp_session(w)

        def tstart(p):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": p["x"], "y": p["y"], "id": 1}]})

        def tmove(x, y):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y, "id": 1}]})

        def tend():
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

        def tcancel():
            cdp.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})

        def tap(p, hold=40):
            tstart(p)
            w.wait_for_timeout(hold)
            tend()

        def double_tap(p, gap=110):
            tap(p)
            w.wait_for_timeout(gap)
            tap(p)

        def point(sel, skip_embed=True, min_y=110, max_y=660):
            return w.evaluate(POINT_JS, [sel, min_y, max_y, skip_embed])

        def scroll_top():
            return w.evaluate("() => document.querySelector('.markdown-reading-view .markdown-preview-view')?.scrollTop ?? -1")

        def open_settings():
            w.evaluate("() => { app.setting.open(); app.setting.openTabById('double-tap-guard'); }")
            w.wait_for_timeout(600)

        def close_settings():
            w.evaluate("() => app.setting.close()")
            w.wait_for_timeout(500)

        def toggle_setting(name):
            item = w.locator(".vertical-tab-content .setting-item", has_text=name).first
            item.locator(".checkbox-container").click()
            w.wait_for_timeout(700)

        open_test()
        check("reading view is showing Test.md", mode() == "preview" and active_path() == "Test.md", f"{mode()} {active_path()}")

        # 1. Double-tap is blocked (the ask).
        p = point(".markdown-reading-view .markdown-preview-view p")
        double_tap(p, 110)
        w.wait_for_timeout(700)
        check("double-tap on note text stays in reading view", mode() == "preview", mode())

        # 2. A slower double-tap (still inside Obsidian's 500 ms window) is blocked too.
        double_tap(p, 320)
        w.wait_for_timeout(700)
        check("double-tap 320 ms apart still stays in reading view", mode() == "preview", mode())

        # 3. Links still work on a single tap.
        lk = point(".markdown-reading-view a.internal-link", skip_embed=False)
        tap(lk)
        w.wait_for_timeout(1300)
        check("single tap on an internal link still opens the target", active_path() == "Target.md", active_path())

        open_test()

        # 4. Task checkboxes still toggle on a single tap.
        cb = point(".markdown-reading-view .task-list-item-checkbox", skip_embed=False)
        tap(cb)
        w.wait_for_timeout(1200)
        check("single tap on a checkbox still toggles the task", "- [x] Task one" in (vault / "Test.md").read_text())

        # 5. Touch scrolling still works and never enters edit mode.
        tstart({"x": 200, "y": 620})
        for y in range(600, 220, -25):
            tmove(200, y)
            w.wait_for_timeout(16)
        tend()
        w.wait_for_timeout(700)
        st = scroll_top()
        check("touch swipe still scrolls the reading view", st > 100 and mode() == "preview", f"scrollTop={st} mode={mode()}")
        w.evaluate("() => { const s = document.querySelector('.markdown-reading-view .markdown-preview-view'); if (s) s.scrollTop = 0; }")
        w.wait_for_timeout(350)

        # 6. A short press does nothing.
        p = point(".markdown-reading-view .markdown-preview-view p")
        tap(p, hold=150)
        w.wait_for_timeout(600)
        check("short press stays in reading view", mode() == "preview", mode())

        # 7. Long-press enters edit mode while the finger is still down.
        tstart(p)
        w.wait_for_timeout(700)
        during = mode()
        tend()
        w.wait_for_timeout(500)
        check("long-press on note text enters edit mode (fires while held)", during == "source" and mode() == "source", f"held={during} released={mode()}")
        to_preview()

        # 8. Moving the finger during the hold cancels the edit (it is a scroll/drag).
        w.evaluate("() => { const s = document.querySelector('.markdown-reading-view .markdown-preview-view'); if (s) s.scrollTop = 0; }")
        w.wait_for_timeout(300)
        p = point(".markdown-reading-view .markdown-preview-view p")
        tstart(p)
        for dy in (8, 16, 24, 32):
            tmove(p["x"], p["y"] + dy)
            w.wait_for_timeout(40)
        w.wait_for_timeout(600)
        tend()
        w.wait_for_timeout(500)
        check("long-press that moves is not an edit", mode() == "preview", mode())
        w.evaluate("() => { const s = document.querySelector('.markdown-reading-view .markdown-preview-view'); if (s) s.scrollTop = 0; }")
        w.wait_for_timeout(300)

        # 9. Long-press on a link is left to the link (no edit).
        lk = point(".markdown-reading-view a.internal-link", skip_embed=False)
        tstart(lk)
        w.wait_for_timeout(700)
        during = mode()
        tcancel()
        w.wait_for_timeout(500)
        check("long-press on a link does not enter edit mode", during == "preview" and mode() == "preview", f"held={during} released={mode()}")

        # 10. Long-press inside an embedded note is left alone.
        ep = point(".markdown-reading-view .markdown-embed p", skip_embed=False)
        if ep:
            tstart(ep)
            w.wait_for_timeout(700)
            during = mode()
            tcancel()
            w.wait_for_timeout(500)
            check("long-press inside an embedded note does not enter edit mode", during == "preview" and mode() == "preview", f"held={during} released={mode()}")
        else:
            check("long-press inside an embedded note does not enter edit mode", False, "embed paragraph not found")

        # 11. Android reports long-press as contextmenu: that fires edit at once, before the timer.
        open_test()
        p = point(".markdown-reading-view .markdown-preview-view p")
        tstart(p)
        w.wait_for_timeout(120)
        w.evaluate("""([x, y]) => {
            const el = document.elementFromPoint(x, y) || document.querySelector('.markdown-reading-view p');
            el.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: x, clientY: y }));
        }""", [p["x"], p["y"]])
        w.wait_for_timeout(250)
        during = mode()
        tcancel()
        w.wait_for_timeout(500)
        check("platform contextmenu from a held touch enters edit mode at once", during == "source", during)
        to_preview()

        # 12. The built-in toolbar button still enters edit mode.
        btn = w.evaluate(TOOLBAR_JS)
        if btn:
            tap(btn)
            w.wait_for_timeout(1000)
            check("toolbar edit button still enters edit mode", mode() == "source", mode())
        else:
            check("toolbar edit button still enters edit mode", False, "edit button not found in view header")
        to_preview()

        # 13. The Enter edit mode command enters edit mode and does not toggle back.
        w.evaluate("() => app.commands.executeCommandById('double-tap-guard:enter-edit-mode')")
        w.wait_for_timeout(900)
        first = mode()
        w.evaluate("() => app.commands.executeCommandById('double-tap-guard:enter-edit-mode')")
        w.wait_for_timeout(500)
        check("Enter edit mode command enters edit mode once (no toggle back)", first == "source" and mode() == "source", f"{first} -> {mode()}")
        to_preview()

        # 14. Settings UI: slider steps, saves and steps back; long-press off -> long-press and double-tap both stay in reading view.
        open_settings()
        desc_before = w.evaluate("() => [...document.querySelectorAll('.vertical-tab-content .setting-item-description')].map(d => d.textContent)")
        slider = w.locator(".vertical-tab-content input[type=range]").first
        slider.focus()
        w.keyboard.press("ArrowRight")
        w.wait_for_timeout(700)
        saved_slider = read_json(data_file)
        desc_after = w.evaluate("() => [...document.querySelectorAll('.vertical-tab-content .setting-item-description')].map(d => d.textContent)")
        w.keyboard.press("ArrowLeft")
        w.wait_for_timeout(700)
        saved_back = read_json(data_file)
        check("settings: long-press slider steps 500 -> 550 ms, saves, and steps back",
              "500 ms" in desc_before and (saved_slider or {}).get("settings", {}).get("longPressMs") == 550 and "550 ms" in desc_after and (saved_back or {}).get("settings", {}).get("longPressMs") == 500,
              f"{desc_before} -> {desc_after} / {saved_slider} -> {saved_back}")
        toggle_setting("Long-press to edit")
        saved = read_json(data_file)
        close_settings()
        check("settings: Long-press to edit saves false", saved and saved.get("settings", {}).get("longPress") is False, saved)
        to_preview()
        w.evaluate("() => { const s = document.querySelector('.markdown-reading-view .markdown-preview-view'); if (s) s.scrollTop = 0; }")
        w.wait_for_timeout(300)
        p = point(".markdown-reading-view .markdown-preview-view p")
        tstart(p)
        w.wait_for_timeout(700)
        tend()
        w.wait_for_timeout(500)
        lp_mode = mode()
        double_tap(p)
        w.wait_for_timeout(700)
        check("with long-press off: long-press stays reading, double-tap still blocked", lp_mode == "preview" and mode() == "preview", f"longpress={lp_mode} doubletap={mode()}")

        # 15. Settings UI: turn long-press back on, then block off -> Obsidian's double-tap returns.
        open_settings()
        toggle_setting("Long-press to edit")
        toggle_setting("Block double-tap to edit")
        saved = read_json(data_file)
        close_settings()
        check("settings: Block double-tap to edit saves false", saved and saved.get("settings", {}).get("enabled") is False, saved)
        to_preview()
        p = point(".markdown-reading-view .markdown-preview-view p")
        double_tap(p)
        w.wait_for_timeout(900)
        check("with block off: Obsidian's own double-tap to edit works again", mode() == "source", mode())
        to_preview()

        # 16. Settings UI: turn block back on -> double-tap blocked again, and long-press works again.
        open_settings()
        toggle_setting("Block double-tap to edit")
        saved = read_json(data_file)
        close_settings()
        check("settings: Block double-tap to edit saves true again", saved and saved.get("settings", {}).get("enabled") is True, saved)
        to_preview()
        p = point(".markdown-reading-view .markdown-preview-view p")
        double_tap(p)
        w.wait_for_timeout(700)
        blocked = mode()
        tstart(p)
        w.wait_for_timeout(700)
        tend()
        w.wait_for_timeout(500)
        check("block on again: double-tap blocked, long-press edits", blocked == "preview" and mode() == "source", f"doubletap={blocked} longpress={mode()}")
        to_preview()

        # 17. Toggle command pauses and resumes protection, and saves it.
        w.evaluate("() => app.commands.executeCommandById('double-tap-guard:toggle-guard')")
        w.wait_for_timeout(500)
        off = w.evaluate("() => app.plugins.plugins['double-tap-guard'].settings.enabled")
        saved_off = read_json(data_file)
        to_preview()
        p = point(".markdown-reading-view .markdown-preview-view p")
        double_tap(p)
        w.wait_for_timeout(900)
        editable = mode()
        to_preview()
        w.evaluate("() => app.commands.executeCommandById('double-tap-guard:toggle-guard')")
        w.wait_for_timeout(500)
        on = w.evaluate("() => app.plugins.plugins['double-tap-guard'].settings.enabled")
        saved_on = read_json(data_file)
        double_tap(p)
        w.wait_for_timeout(700)
        check("toggle command pauses and resumes protection, saving both states",
              off is False and saved_off.get("settings", {}).get("enabled") is False and editable == "source" and on is True and saved_on.get("settings", {}).get("enabled") is True and mode() == "preview",
              f"off={off}/{saved_off} editable={editable} on={on} final={mode()}")

        check("mobile: no page errors", not errs, errs)
    return errs


def desktop_suite():
    print("== desktop suite ==", flush=True)
    vault = pathlib.Path(tempfile.mkdtemp(prefix="dtg-desktop-"))
    (vault / "Test.md").write_text("# Desktop\n\nSome text to read here.\n\n" + "More words to read comfortably. " * 20 + "\n")
    errs = []
    with Obsidian(vault, plugins=[PLUGIN], size=(1280, 860)) as w:
        w.set_default_timeout(15000)
        w.on("pageerror", lambda e: errs.append(str(e)[:300]))
        check("desktop: plugin loaded", w.evaluate("() => !!app.plugins.plugins['double-tap-guard']"))
        check("desktop: not in mobile mode", w.evaluate("() => !document.body.classList.contains('is-mobile')"))
        check("desktop: no mobile commands registered", w.evaluate("() => !app.commands.commands['double-tap-guard:enter-edit-mode'] && !app.commands.commands['double-tap-guard:toggle-guard']"))
        w.evaluate("async () => { await app.workspace.getLeaf(false).openFile(app.vault.getAbstractFileByPath('Test.md')); }")
        w.wait_for_timeout(1300)
        w.evaluate("() => app.commands.executeCommandById('markdown:toggle-preview')")
        w.wait_for_timeout(1000)
        mode = lambda: json.loads(w.evaluate("() => JSON.stringify(app.workspace.activeLeaf.getViewState())"))["state"].get("mode")
        check("desktop: reading view open", mode() == "preview", mode())
        # Obsidian's reading-view double-tap listener also answers synthetic touch pointers. The plugin must not change that.
        w.evaluate("""() => {
            const p = document.querySelector('.markdown-reading-view p');
            const r = p.getBoundingClientRect();
            const x = r.left + 40, y = r.top + 8;
            const el = document.elementFromPoint(x, y);
            const mk = (type) => new PointerEvent(type, { bubbles: true, cancelable: true, pointerType: 'touch', pointerId: 1, isPrimary: true, clientX: x, clientY: y });
            el.dispatchEvent(mk('pointerdown')); el.dispatchEvent(mk('pointerup'));
            setTimeout(() => { el.dispatchEvent(mk('pointerdown')); el.dispatchEvent(mk('pointerup')); }, 100);
        }""")
        w.wait_for_timeout(900)
        check("desktop: Obsidian's own touch double-tap behaviour is unchanged with the plugin loaded", mode() == "source", mode())
        w.evaluate("() => app.commands.executeCommandById('markdown:toggle-preview')")
        w.wait_for_timeout(1000)
        # A held touch pointer must not trigger anything on desktop (the plugin has no listeners there).
        w.evaluate("""() => {
            const p = document.querySelector('.markdown-reading-view p');
            const r = p.getBoundingClientRect();
            const x = r.left + 40, y = r.top + 8;
            const el = document.elementFromPoint(x, y);
            const down = new PointerEvent('pointerdown', { bubbles: true, cancelable: true, pointerType: 'touch', pointerId: 7, isPrimary: true, clientX: x, clientY: y });
            const up = new PointerEvent('pointerup', { bubbles: true, cancelable: true, pointerType: 'touch', pointerId: 7, isPrimary: true, clientX: x, clientY: y });
            el.dispatchEvent(down);
            window.__dtgUp = () => el.dispatchEvent(up);
        }""")
        w.wait_for_timeout(800)
        w.evaluate("() => { window.__dtgUp && window.__dtgUp(); }")
        w.wait_for_timeout(500)
        check("desktop: holding a touch pointer does nothing", mode() == "preview", mode())
        check("desktop: no page errors", not errs, errs)
    return errs


def main():
    if "--desktop" not in sys.argv:
        mobile_suite()
    if "--mobile" not in sys.argv:
        desktop_suite()
    passed = sum(1 for _, ok in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} passed")
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
