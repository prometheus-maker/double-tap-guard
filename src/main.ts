import { App, MarkdownView, Notice, Platform, Plugin, PluginSettingTab, Setting } from "obsidian";
import {
	DEFAULTS,
	decide,
	isExcludedTarget,
	LongPressDetector,
	LONG_PRESS_STEP,
	MAX_LONG_PRESS,
	MIN_LONG_PRESS,
	neutralizePointerType,
	normalizeSettings,
	Settings,
} from "./logic";

interface Data {
	settings?: Partial<Settings>;
}

const READING_VIEW = ".markdown-reading-view";

export default class DoubleTapGuard extends Plugin {
	settings: Settings = { ...DEFAULTS };
	private detector = new LongPressDetector({ ms: DEFAULTS.longPressMs });
	private timer = 0;
	private readingView: HTMLElement | null = null;
	private suppressMenuUntil = 0;

	async onload() {
		const data = ((await this.loadData()) as Data | null) ?? {};
		this.settings = normalizeSettings(data.settings);
		this.addSettingTab(new GuardTab(this.app, this));
		// Desktop is never touched: no listeners, no commands.
		if (!Platform.isMobile) return;

		this.addCommand({
			id: "enter-edit-mode",
			name: "Enter edit mode",
			icon: "pencil",
			callback: () => void this.enterEdit(),
		});
		this.addCommand({
			id: "toggle-guard",
			name: "Toggle reading view protection",
			icon: "shield",
			callback: () => void this.toggleGuard(),
		});

		this.registerDomEvent(window, "pointerdown", (e) => this.onPointerDown(e), { capture: true, passive: true });
		this.registerDomEvent(window, "pointermove", (e) => this.onPointerMove(e), { capture: true, passive: true });
		this.registerDomEvent(window, "pointerup", (e) => this.onPointerEnd(e), { capture: true, passive: true });
		this.registerDomEvent(window, "pointercancel", (e) => this.onPointerEnd(e), { capture: true, passive: true });
		this.registerDomEvent(window, "contextmenu", (e) => this.onContextMenu(e), { capture: true });
		this.registerDomEvent(window, "blur", () => this.cancelHold());
	}

	onunload() {
		this.cancelHold();
	}

	async saveSettings() {
		await this.saveData({ settings: this.settings });
	}

	cancelHold() {
		window.clearTimeout(this.timer);
		this.timer = 0;
		this.detector.cancel();
		this.readingView = null;
	}

	private onPointerDown(e: PointerEvent) {
		const target = e.target as Element | null;
		if (!target || typeof target.closest !== "function") return;
		const rv = target.closest<HTMLElement>(READING_VIEW);
		const d = decide(Platform.isMobile, this.settings, e.pointerType, !!rv, isExcludedTarget(target));
		if (!d.rewrite) return;
		neutralizePointerType(e);
		if (!d.longPress) return;
		if (this.detector.pending) {
			this.cancelHold(); // a second finger: pinch or two-finger scroll, not a long-press
			return;
		}
		this.detector = new LongPressDetector({ ms: this.settings.longPressMs });
		this.detector.down(e.pointerId, e.clientX, e.clientY, Date.now());
		this.readingView = rv;
		window.clearTimeout(this.timer);
		this.timer = window.setTimeout(() => this.holdElapsed(), this.settings.longPressMs);
	}

	private onPointerMove(e: PointerEvent) {
		if (!this.detector.pending) return;
		if (!this.detector.move(e.pointerId, e.clientX, e.clientY)) this.cancelHold();
	}

	private onPointerEnd(e: PointerEvent) {
		if (!this.detector.pending) return;
		this.detector.up(e.pointerId);
		if (!this.detector.pending) this.cancelHold();
	}

	private onContextMenu(e: MouseEvent) {
		const target = e.target as Element | null;
		if (!target || typeof target.closest !== "function") return;
		if (!target.closest(READING_VIEW)) return;
		// The menu our own long-press already replaced: keep it closed.
		if (Date.now() < this.suppressMenuUntil) {
			e.preventDefault();
			e.stopImmediatePropagation();
			return;
		}
		if (!this.settings.longPress || !this.detector.pending || isExcludedTarget(target)) return;
		// Android reports a long-press as contextmenu; use that as the long-press so the timer and the
		// system gesture never race.
		if (!this.detector.fireNow()) return;
		e.preventDefault();
		e.stopImmediatePropagation();
		window.clearTimeout(this.timer);
		this.timer = 0;
		this.fireLongPress();
	}

	private holdElapsed() {
		this.timer = 0;
		if (!this.detector.elapsed(Date.now())) return;
		this.fireLongPress();
	}

	private fireLongPress() {
		const rv = this.readingView;
		this.readingView = null;
		this.suppressMenuUntil = Date.now() + 800;
		if (!rv || !rv.isConnected) return;
		const view = this.viewFor(rv);
		if (view) void this.enterEdit(view);
	}

	private viewFor(rv: HTMLElement): MarkdownView | null {
		const markdown = (leaf: { view: { getViewType(): string } }) =>
			leaf.view.getViewType() === "markdown" ? (leaf.view as MarkdownView) : null;
		const active = this.app.workspace.getActiveViewOfType(MarkdownView);
		const chosen = active ?? null;
		if (chosen && chosen.containerEl.contains(rv)) return chosen.getMode() === "preview" ? chosen : null;
		for (const leaf of this.app.workspace.getLeavesOfType("markdown")) {
			const v = markdown(leaf);
			if (v && v.containerEl.contains(rv)) return v.getMode() === "preview" ? v : null;
		}
		return null;
	}

	/** Switch a note from reading view to edit mode. Does nothing when already editing. */
	async enterEdit(view?: MarkdownView | null) {
		const v = view ?? this.app.workspace.getActiveViewOfType(MarkdownView);
		if (!v || v.getMode() !== "preview") return;
		const leaf = v.leaf;
		const full = leaf.getViewState();
		const state = full.state && typeof full.state === "object" ? full.state : {};
		await leaf.setViewState({ ...full, state: { ...state, mode: "source" } }, { focus: true });
	}

	private async toggleGuard() {
		this.settings = { ...this.settings, enabled: !this.settings.enabled };
		this.cancelHold();
		await this.saveSettings();
		new Notice(this.settings.enabled ? "Reading view protection on" : "Reading view protection off");
	}
}

class GuardTab extends PluginSettingTab {
	constructor(app: App, private plugin: DoubleTapGuard) {
		super(app, plugin);
	}

	display() {
		const { containerEl: el } = this;
		const p = this.plugin;
		const s = p.settings;
		el.empty();
		el.createEl("p", {
			text: "These settings change reading view on phones and tablets only. Desktop behaves exactly as before.",
		});

		new Setting(el)
			.setName("Block double-tap to edit")
			.setDesc("Double-tapping the note in reading view no longer switches to edit mode.")
			.addToggle((t) =>
				t.setValue(s.enabled).onChange(async (v) => {
					p.settings = { ...p.settings, enabled: v };
					p.cancelHold();
					await p.saveSettings();
					this.display();
				}),
			);

		new Setting(el)
			.setName("Long-press to edit")
			.setDesc(
				"Press and hold on the note text to switch to edit mode. Off: use the edit button in the note toolbar, the menu, or the Enter edit mode command.",
			)
			.setDisabled(!s.enabled)
			.addToggle((t) =>
				t.setValue(s.longPress).setDisabled(!s.enabled).onChange(async (v) => {
					p.settings = { ...p.settings, longPress: v };
					p.cancelHold();
					await p.saveSettings();
					this.display();
				}),
			);

		new Setting(el)
			.setName("Long-press time")
			.setDesc(`${s.longPressMs} ms`)
			.setDisabled(!s.enabled || !s.longPress)
			.addSlider((slider) =>
				slider
					.setLimits(MIN_LONG_PRESS, MAX_LONG_PRESS, LONG_PRESS_STEP)
					.setValue(s.longPressMs)
					.setDisabled(!s.enabled || !s.longPress)
					.onChange(async (v) => {
						p.settings = { ...p.settings, longPressMs: normalizeSettings({ longPressMs: v }).longPressMs };
						this.containerEl.querySelectorAll(".setting-item-description")
							.forEach((d) => {
								if (/^\d+ ms$/.test(d.textContent ?? "")) d.textContent = `${p.settings.longPressMs} ms`;
							});
						await p.saveSettings();
					}),
			);
	}
}
