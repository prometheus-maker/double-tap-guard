// Pure logic for Double-tap Guard, no Obsidian imports, so it can be unit-tested.

export interface Settings {
	enabled: boolean;
	longPress: boolean;
	longPressMs: number;
}

export const DEFAULTS: Settings = { enabled: true, longPress: true, longPressMs: 500 };
export const MIN_LONG_PRESS = 300;
export const MAX_LONG_PRESS = 1000;
export const LONG_PRESS_STEP = 50;
export const MOVE_TOLERANCE = 10;

function numberOr(value: unknown, fallback: number): number {
	return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

/** Fill missing or bad saved values with defaults; keep the long-press time on the slider's grid. */
export function normalizeSettings(raw: unknown): Settings {
	const r = (raw && typeof raw === "object" ? raw : {}) as Partial<Settings>;
	const ms = numberOr(r.longPressMs, DEFAULTS.longPressMs);
	const snapped = Math.round(ms / LONG_PRESS_STEP) * LONG_PRESS_STEP;
	return {
		enabled: typeof r.enabled === "boolean" ? r.enabled : DEFAULTS.enabled,
		longPress: typeof r.longPress === "boolean" ? r.longPress : DEFAULTS.longPress,
		longPressMs: Math.min(MAX_LONG_PRESS, Math.max(MIN_LONG_PRESS, snapped)),
	};
}

export interface GuardDecision {
	/** Rewrite pointerType so the app's double-tap detector ignores this pointerdown. */
	rewrite: boolean;
	/** Start watching this press for a long-press to edit. */
	longPress: boolean;
}

/** What to do with a pointerdown: only touch pointers in reading view on mobile are ever touched. */
export function decide(
	platformMobile: boolean,
	settings: Settings,
	pointerType: string | undefined,
	inReadingView: boolean,
	excludedTarget: boolean,
): GuardDecision {
	if (!platformMobile || !settings.enabled || !inReadingView || pointerType !== "touch") {
		return { rewrite: false, longPress: false };
	}
	return { rewrite: true, longPress: settings.longPress && !excludedTarget };
}

/**
 * Make Obsidian's double-tap detector ignore a touch pointerdown. It tracks taps only when
 * pointerType === "touch"; giving the event its own pointerType "mouse" hides it. Other code that
 * tells mouse from touch via pointerType still treats it as touch-like (no real mouse moved).
 */
export function neutralizePointerType(ev: { pointerType?: string }): boolean {
	if (ev.pointerType !== "touch") return false;
	try {
		Object.defineProperty(ev, "pointerType", { value: "mouse", configurable: true });
	} catch {
		return false;
	}
	return (ev as { pointerType?: string }).pointerType === "mouse";
}

export interface ClosestLike {
	closest(selector: string): unknown;
}

/**
 * Elements whose own long-press matters (links, checkboxes, buttons, embedded notes and bases,
 * media) are left alone by long-press-to-edit; double-tap blocking still applies inside them.
 */
export const INTERACTIVE_SELECTOR = [
	"a", "button", "input", "textarea", "select", "option", "label", "summary",
	".internal-link", ".external-link", ".tag", ".task-list-item-checkbox",
	".clickable-icon", ".tappable", ".text-icon-button",
	".internal-embed", ".markdown-embed", ".image-embed", ".media-embed", ".pdf-embed",
	".bases-view", ".bases-embed", ".block-language-base", ".bases-table",
	"img", "video", "audio", "iframe", ".cm-editor",
].join(", ");

export function isExcludedTarget(target: ClosestLike | null | undefined): boolean {
	if (!target || typeof target.closest !== "function") return false;
	return !!target.closest(INTERACTIVE_SELECTOR);
}

export interface LongPressOptions {
	ms: number;
	tolerance?: number;
}

/** Tracks one finger: fires once when it has stayed still for at least `ms` milliseconds. */
export class LongPressDetector {
	private pointerId: number | null = null;
	private x = 0;
	private y = 0;
	private startedAt = 0;
	private moved = 0;

	constructor(private opts: LongPressOptions) {}

	get pending(): boolean {
		return this.pointerId !== null;
	}

	/** A new finger down. A second finger while one is pending cancels the hold. Returns whether it is pending. */
	down(pointerId: number, x: number, y: number, now: number): boolean {
		if (this.pointerId !== null) {
			this.cancel();
			return false;
		}
		this.pointerId = pointerId;
		this.x = x;
		this.y = y;
		this.startedAt = now;
		this.moved = 0;
		return true;
	}

	/** Finger moved. Returns whether the hold is still pending (false once it moved too far). */
	move(pointerId: number, x: number, y: number): boolean {
		if (this.pointerId === null) return false;
		if (pointerId !== this.pointerId) return true;
		this.moved += Math.hypot(x - this.x, y - this.y);
		this.x = x;
		this.y = y;
		if (this.moved > (this.opts.tolerance ?? MOVE_TOLERANCE)) {
			this.cancel();
			return false;
		}
		return true;
	}

	/** The timer elapsed. True exactly once when the hold is old enough and has not moved. */
	elapsed(now: number): boolean {
		if (this.pointerId === null || now - this.startedAt < this.opts.ms) return false;
		return this.fireNow();
	}

	/** The platform's own long-press (contextmenu) arrived: fire now regardless of the timer. */
	fireNow(): boolean {
		if (this.pointerId === null) return false;
		this.pointerId = null;
		return true;
	}

	up(pointerId: number): void {
		if (pointerId === this.pointerId) this.cancel();
	}

	cancel(): void {
		this.pointerId = null;
	}
}
