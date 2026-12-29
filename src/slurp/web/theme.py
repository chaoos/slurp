"""The look of the web UI's page: colour tokens for light and dark (Quasar's body--light / body--dark, which follow the
system until the page chooses), and the classes the views share: the toasts, the busy state of a control or a part of
the page, the pill that says slurp is not reachable. In the page's head (no files from elsewhere: nothing from a CDN)."""

from .narrow import NARROW, row_classes, row_height # noqa: F401 (the tables' two: what the views call them by)

ACCENT = "#2f5fd0" # (the page's one accent: buttons, links, the chosen tab)
ACCENT_DARK = "#6f95f0"

CSS = """
.body--light {
  --s-bg: #f7f7f5; --s-panel: #fff; --s-fg: #1d1d1f; --s-muted: #6b6b70; --s-line: #e2e2de; --s-accent: #2f5fd0;
  --s-accent-fg: #fff; --s-code: #f0f0ec;
  --s-ok: #1d7a3e; --s-ok-bg: #e2f3e7; --s-info: #3c5a99; --s-info-bg: #e5ecf9; --s-warn: #8a5a00; --s-warn-bg: #fbefd4;
  --s-err: #b42318; --s-err-bg: #fde5e2; --s-run: #6d3fc0; --s-run-bg: #efe7fb;
  --s-fg2: #3a3a3e; --s-cyan: #0b7285; --s-cyan-bg: #e0f2f5; --s-orange: #c2410c;
}
.body--dark {
  --s-bg: #161618; --s-panel: #1f1f22; --s-fg: #e8e8ea; --s-muted: #9a9aa2; --s-line: #333338; --s-accent: #6f95f0;
  --s-accent-fg: #0d0d0f; --s-code: #2a2a2e;
  --s-ok: #6fd28f; --s-ok-bg: #18301f; --s-info: #9fb6ec; --s-info-bg: #1d2840; --s-warn: #f0bf5a; --s-warn-bg: #3a2d10;
  --s-err: #ff8a7a; --s-err-bg: #3d1a16; --s-run: #c3a3f5; --s-run-bg: #2c2140;
  --s-fg2: #c8c8cc; --s-cyan: #6cc7d6; --s-cyan-bg: #12303a; --s-orange: #f59e5b;
}

/* NiceGUI loads Quasar in cascade layers (theme, base, quasar, …, quasar_importants): a rule of no layer wins over
   Quasar's plain ones; Quasar's !important ones (its palette's text-* and bg-*) lose only to !important ones in the
   first layer, "theme": the overrides are there, each !important */
body.body--light, body.body--dark { background: var(--s-bg); color: var(--s-fg); }
.q-card { background: var(--s-panel); }
@layer theme {
body.body--light { --q-positive: #1d7a3e !important; --q-negative: #b42318 !important; --q-warning: #b7791f !important;
  --q-info: #3c5a99 !important; }
body.body--dark { --q-primary: #6f95f0 !important; --q-positive: #6fd28f !important; --q-negative: #ff8a7a !important;
  --q-warning: #f0bf5a !important; --q-info: #9fb6ec !important; } /* (over NiceGUI's, on the body's own style) */
body .text-primary { color: var(--s-accent) !important; }
body.body--dark .q-btn.bg-primary { color: var(--s-accent-fg) !important; }
/* the script editors (CodeMirror) in a dark page: a dark theme (EDITOR_JS) on slurp's own code colour; a line with
   findings in the dark tones of its severity (Quasar's bg-*-1 are pale, its text would be unreadable) */
body.body--dark .nicegui-codemirror .cm-editor, body.body--dark .nicegui-codemirror .cm-gutters {
  background-color: var(--s-code) !important; }
body.body--dark .nicegui-codemirror .cm-gutters { border-right: 1px solid var(--s-line) !important; color: var(--s-muted) !important; }
body.body--dark .nicegui-codemirror .cm-activeLine, body.body--dark .nicegui-codemirror .cm-activeLineGutter {
  background-color: rgba(255, 255, 255, .05) !important; }
body.body--dark .nicegui-codemirror .cm-line.bg-red-1 { background: var(--s-err-bg) !important; }
body.body--dark .nicegui-codemirror .cm-line.bg-amber-1 { background: var(--s-warn-bg) !important; }
body.body--dark .nicegui-codemirror .cm-line.bg-cyan-1 { background: var(--s-cyan-bg) !important; }
/* the header: quiet, the panel's colour with a line under it (no coloured bar); its controls in the text's colour */
body .q-header.slurp-header { background: var(--s-panel) !important; color: var(--s-fg) !important;
  border-bottom: 1px solid var(--s-line) !important; box-shadow: none !important; }
body .slurp-header .q-btn { color: var(--s-fg) !important; }
body .slurp-header .q-btn.text-red-8 { color: var(--s-err) !important; }
body .slurp-header .q-btn.text-amber-9 { color: var(--s-warn) !important; }
body .slurp-header .q-btn.slurp-update { color: var(--s-accent) !important; }

/* the palette's classes the views use (the terminal's colours: green, red, yellow…) as the tokens: right in light
   and dark alike */
body .text-grey-5, body .text-grey-6, body .text-grey-7 { color: var(--s-muted) !important; }
body .text-grey-8, body .text-grey-9 { color: var(--s-fg2) !important; }
body .text-green-5, body .text-green-8 { color: var(--s-ok) !important; }
body .text-red-5, body .text-red-8 { color: var(--s-err) !important; }
body .text-amber-6, body .text-amber-9 { color: var(--s-warn) !important; }
body .text-blue-4, body .text-blue-5, body .text-blue-8 { color: var(--s-info) !important; }
body .text-cyan-5, body .text-cyan-8 { color: var(--s-cyan) !important; }
body .text-purple-4, body .text-purple-7 { color: var(--s-run) !important; }
body .bg-grey-2 { background: var(--s-code) !important; }
body .bg-blue-1 { background: var(--s-info-bg) !important; }
body .bg-red-1 { background: var(--s-err-bg) !important; }
body .bg-amber-1 { background: var(--s-warn-bg) !important; }
body .bg-cyan-1 { background: var(--s-cyan-bg) !important; }

/* toasts: one quiet kind (the page's text colour as their ground), errors in red; a small icon says which */
.q-notification.slurp-toast { background: var(--s-fg) !important; border-radius: 8px !important; max-width: 520px !important;
  box-shadow: 0 4px 18px rgba(0, 0, 0, .2) !important; overflow-wrap: anywhere; } /* (a long path) */
.q-notification.slurp-toast, .q-notification.slurp-toast .q-notification__message,
.q-notification.slurp-toast .q-notification__caption, .q-notification.slurp-toast .q-notification__icon { color: var(--s-bg) !important; }
.q-notification.slurp-toast .q-notification__caption { opacity: .75 !important; }
.q-notification.slurp-toast-warning .q-notification__icon { color: #f0bf5a !important; }
.q-notification.slurp-toast-positive .q-notification__icon { color: #6fd28f !important; }
.body--dark .q-notification.slurp-toast-warning .q-notification__icon { color: #8a5a00 !important; }
.body--dark .q-notification.slurp-toast-positive .q-notification__icon { color: #1d7a3e !important; }
.q-notification.slurp-toast-negative { background: var(--s-err) !important; }
.q-notification.slurp-toast-negative, .q-notification.slurp-toast-negative .q-notification__message,
.q-notification.slurp-toast-negative .q-notification__caption,
.q-notification.slurp-toast-negative .q-notification__icon { color: #fff !important; }
.body--dark .q-notification.slurp-toast-negative, .body--dark .q-notification.slurp-toast-negative .q-notification__message,
.body--dark .q-notification.slurp-toast-negative .q-notification__caption,
.body--dark .q-notification.slurp-toast-negative .q-notification__icon { color: #0d0d0f !important; }
}

/* the tabs of the header: pills, the chosen one filled (no underline) */
.slurp-nav .q-tab { border-radius: 6px; min-height: 30px; padding: 0 10px; margin: 0 1px; color: var(--s-fg); opacity: .85; }
@media (hover: hover) { .slurp-nav .q-tab:hover { background: var(--s-code); opacity: 1; } } /* (a tap would leave it on) */
.slurp-nav .q-tab--active { background: var(--s-code); font-weight: 600; opacity: 1; }
.slurp-nav .q-tab__indicator { display: none; }
.slurp-nav .q-tab .q-btn { opacity: .55; margin-left: 2px; }
.slurp-nav .q-tab:hover .q-btn, .slurp-nav .q-tab--active .q-btn { opacity: 1; }
.slurp-brand { font-weight: 650; font-size: 16px; letter-spacing: -.01em; }
.slurp-version { color: var(--s-muted); font-size: 12.5px; }

/* the subtabs: underlined in the accent, over a line */
.slurp-subnav { border-bottom: 1px solid var(--s-line); }
.slurp-subnav .q-tab { color: var(--s-muted); padding: 0 12px; }
.slurp-subnav .q-tab--active { color: var(--s-fg); font-weight: 600; background: transparent !important; }
.slurp-subnav .q-btn--outline { font-size: 12.5px; }
.slurp-subnav .q-tab__indicator { color: var(--s-accent); height: 2px; }
.slurp-subnav .q-tab .q-btn { opacity: .55; }
.slurp-subnav .q-tab:hover .q-btn, .slurp-subnav .q-tab--active .q-btn { opacity: 1; }

/* a pill (the state of the tab's connection: a dot of its level, its words) */
.slurp-pill { display: inline-flex; align-items: center; gap: 7px; padding: 3px 11px; border-radius: 999px;
  background: var(--s-code); font-size: 13px; max-width: 46vw; }
.slurp-pill > .q-field, .slurp-pill .nicegui-label { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.slurp-dot { width: 8px; height: 8px; flex: none; border-radius: 50%; background: var(--s-muted); }
.slurp-dot.good { background: var(--s-ok); } .slurp-dot.warn { background: var(--s-warn); } .slurp-dot.bad { background: var(--s-err); }
.slurp-dot.idle { background: transparent; border: 1.5px solid var(--s-muted); }
.slurp-dot.busy { background: transparent; border: 1.5px solid var(--s-warn); animation: slurp-pulse 1.1s ease-in-out infinite alternate; }
.slurp-dot.none { display: none; }
.slurp-dot:not(.none) + .slurp-dotted::first-letter { font-size: 0; line-height: 0; } /* (a ● in the words too: one is enough) */

/* buttons and dialogs: flat (no shadow), slightly rounded; a dialog's card with room around its contents */
.q-btn:not(.q-btn--round) { border-radius: 6px; }
.q-btn--standard:before { box-shadow: none; }
.q-dialog .q-card { border-radius: 10px; border: 1px solid var(--s-line); padding: 18px 20px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, .18); }
.q-menu { border-radius: 8px; border: 1px solid var(--s-line); box-shadow: 0 6px 24px rgba(0, 0, 0, .12); }

/* a badge (a state: its icon and words on its colour's ground); an icon in front of words in a text or a cell */
.slurp-badge { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px 1px 6px; border-radius: 999px;
  font-size: 12px; font-weight: 600; line-height: 18px; white-space: nowrap; background: var(--s-code); color: var(--s-muted); }
.slurp-badge.b-ok { background: var(--s-ok-bg); color: var(--s-ok); }
.slurp-badge.b-err { background: var(--s-err-bg); color: var(--s-err); }
.slurp-badge.b-warn { background: var(--s-warn-bg); color: var(--s-warn); }
.slurp-badge.b-run { background: var(--s-run-bg); color: var(--s-run); }
.slurp-badge.b-info { background: var(--s-info-bg); color: var(--s-info); }
/* an icon's ligature name ("list", "refresh") is no text to copy: a selection leaves it out */
.q-icon { user-select: none; -webkit-user-select: none; }
.slurp-pi { font-size: 1.15em; margin-right: .3em; vertical-align: -.2em; }
.slurp-badge .slurp-pi { margin-right: 0; font-size: 14px; vertical-align: 0; }

/* a section's title (in place of an underlined heading): small, upper case, muted */
.slurp-section { font-size: 12px; font-weight: 650; text-transform: uppercase; letter-spacing: .05em; color: var(--s-muted);
  margin-top: 8px; }

/* tables: a thin frame, rounded, no shadow; headers small and muted; numbers of one width */
.q-table__card { box-shadow: none !important; border: 1px solid var(--s-line); border-radius: 8px; background: var(--s-panel); }
.q-table th { font-size: 11.5px; font-weight: 650; text-transform: uppercase; letter-spacing: .03em; color: var(--s-muted); }
.q-table td { font-variant-numeric: tabular-nums; }
@media (hover: hover) { .q-table tbody tr:hover > td { background: var(--s-code); } } /* (a tap would leave it on) */

/* a panel: a part of the page on the panel's ground with a line around it */
.slurp-panel { background: var(--s-panel); border: 1px solid var(--s-line); border-radius: 10px; padding: 10px 14px; }

/* a toggle chip (Only problems): outlined, filled in the accent when on */
.q-chip.slurp-chip { background: transparent; border: 1px solid var(--s-line); color: var(--s-fg); }
.q-chip.slurp-chip.q-chip--selected { background: var(--s-accent); border-color: var(--s-accent); color: var(--s-accent-fg); }

/* a dialog's title (its first bold line) a little larger */
.q-dialog .q-card > .nicegui-label.text-weight-bold:first-of-type { font-size: 15px; font-weight: 650; }
/* what a window shows is as wide as the window: a wide table in it (the quotas) scrolls in its own frame, not all of it */
.q-dialog .q-scrollarea__content { max-width: 100%; }

/* Markdown's headings near the text's size (NiceGUI's go up to 3rem, a poster's): bold rather than large */
body .nicegui-markdown :is(h1, h2, h3, h4, h5, h6) { font-weight: 650; letter-spacing: -.005em; margin: 1em 0 .4em; }
body .nicegui-markdown h1 { font-size: 1.45em; line-height: 1.25; }
body .nicegui-markdown h2 { font-size: 1.25em; line-height: 1.3; padding-bottom: .2em; border-bottom: 1px solid var(--s-line); }
body .nicegui-markdown h3 { font-size: 1.1em; line-height: 1.35; }
body .nicegui-markdown :is(h4, h5, h6) { font-size: 1em; line-height: 1.4; }
body .nicegui-markdown h6 { color: var(--s-muted); }
body .nicegui-markdown > :first-child { margin-top: 0; }

/* a transfer's flow picture (web/flow.py: Mermaid, its light "neutral" theme, drawn once for both) in a dark page: the boxes and the
   labels on the arrows in the panel's tones, the arrows muted; what runs the transfer keeps its cyan frame */
body.body--dark .slurp-flow .node :is(rect, polygon, path, circle) { fill: var(--s-code) !important; }
body.body--dark .slurp-flow .node:not(.mover) :is(rect, polygon, path, circle) { stroke: var(--s-muted) !important; stroke-opacity: .45; }
body.body--dark .slurp-flow :is(.nodeLabel, .edgeLabel, .label) { color: var(--s-fg) !important; }
body.body--dark .slurp-flow svg :is(span:not([class]), span.text-weight-bold, span.text-italic) { color: inherit !important; } /* (Mermaid's: black) */
body.body--dark .slurp-flow :is(.edgeLabel, .edgeLabel p, .edgeLabel span, .labelBkg) { background-color: var(--s-panel) !important; }
body.body--dark .slurp-flow .edgeLabel rect { fill: var(--s-panel) !important; }
body.body--dark .slurp-flow :is(.flowchart-link, .edgePath path) { stroke: var(--s-muted) !important; }
body.body--dark .slurp-flow :is(marker path, .arrowheadPath, .arrowMarkerPath) { fill: var(--s-muted) !important; stroke: var(--s-muted) !important; }
.mermaidTooltip { top: 0; } /* (Mermaid's empty tooltip, which stays in the page: under it, it would make each view 6px higher than the window) */

/* a file's pager (pagertext.js): the panel's colour, its sticky line numbers on the same (light or dark) */
.slurp-pager { background: var(--s-panel); --slurp-pager-bg: var(--s-panel); }

/* code in a text (an option, a variable, a command: codetext.py), as Markdown's inline code */
.nicegui-markdown :not(pre) > code, .slurp-code { font-family: monospace; font-size: .92em; background: var(--s-code); border-radius: 3px; padding: 0 .15em;
  display: inline-block; max-width: 100%; vertical-align: bottom; } /* (one piece: not broken after an option's dashes) */

/* a command's output as it printed it (the site's quota command) */
.slurp-output { font-family: monospace; font-size: 12.5px; background: var(--s-code); border-radius: 6px; padding: 8px 10px;
  margin: 4px 0 0; white-space: pre; overflow-x: auto; max-height: 40vh; }

/* the login's output in the connection window, a line per row: one block of code */
.slurp-login-line { grid-column: 1 / -1; font-family: monospace; font-size: 12.5px; background: var(--s-code); padding: 0 10px;
  white-space: pre-wrap; overflow-wrap: anywhere; }
:not(.slurp-login-line) + .slurp-login-line { border-radius: 6px 6px 0 0; padding-top: 6px; margin-top: 2px; }
.slurp-login-line:not(:has(+ .slurp-login-line)) { border-bottom-left-radius: 6px; border-bottom-right-radius: 6px; padding-bottom: 6px; margin-bottom: 2px; }

/* a copy button that just copied: its check mark green */
.q-btn.slurp-copied .q-icon { color: var(--s-ok); }

/* a tooltip that a finger has let go of (FINGER_JS) */
.slurp-lifted .q-tooltip, .q-tooltip.slurp-old { display: none; }

/* text that keeps its spaces (on a phone it wraps: narrow.py) */
.slurp-pre, .slurp-plot-text { white-space: pre; }

/* the page's content: at most 1600px wide, centred, 16px from the edges */
.nicegui-content { max-width: 1600px; margin: 0 auto; padding: 12px 16px; }

/* the countdown to the next automatic refresh: a pill with the refresh icon, digits of one width */
.q-btn.slurp-countdown { border-radius: 999px; background: var(--s-code); color: var(--s-muted); padding: 0 10px;
  font-variant-numeric: tabular-nums; font-size: 12.5px; min-height: 26px; }
.q-btn.slurp-countdown .q-icon { font-size: 16px; margin-right: 4px; }

/* a part of the page that waits for what it asked */
.slurp-busy { opacity: .55; cursor: progress !important; transition: opacity .15s; }
.slurp-busy * { pointer-events: none; }

/* slurp not reachable: a pill at the bottom (narrow.py: at the top), the page dimmed and not clickable until it is back */
#slurp-down { display: none; position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%); z-index: 9000;
  width: max-content; max-width: calc(100vw - 24px); /* (else half of the screen at most: two lines on a phone) */
  align-items: center; gap: 6px; font: 600 13px/1.4 system-ui, sans-serif; padding: 4px 12px; border-radius: 999px;
  color: var(--s-err); background: var(--s-err-bg); box-shadow: 0 2px 10px rgba(0, 0, 0, .15); }
#slurp-down::before { content: ""; flex: none; width: 8px; height: 8px; border-radius: 50%; background: currentColor;
  animation: slurp-pulse 1.1s ease-in-out infinite alternate; }
body.slurp-down #slurp-down { display: inline-flex; }
/* (an iPad's keyboard lies over the page's bottom: what is said there, or over the whole page, is over the keyboard then) */
body.slurp-keyboard #slurp-down { top: calc(var(--slurp-top, 0px) + 9px); bottom: auto; }
body.slurp-keyboard .q-notifications__list--bottom { top: calc(var(--slurp-top, 0px) + 30px); bottom: auto; }
body.slurp-keyboard #slurp-gone { top: var(--slurp-top, 0px); bottom: auto; height: var(--slurp-vh, 100dvh); }
body.slurp-down #app { opacity: .55; transition: opacity .2s; }
body.slurp-down:not(.slurp-keyboard) :is(.q-dialog__inner > *, .q-menu) { filter: grayscale(.7) brightness(.85); } /* (what is behind one must not
  show through it; a terminal over the keyboard would move: a filter makes a dialog the place that position: fixed goes by) */
body.slurp-down :is(#app, [id^="q-portal--"], [id^="q-portal--"] *) { pointer-events: none !important; } /* (a dialog, a menu are beside the page) */
body.slurp-down #popup { display: none; } /* (NiceGUI's own "Connection lost": the pill says it) */
/* …for a minute: said over the whole page (one that did not begin has none of these colours: the browser's) */
#slurp-gone { position: fixed; inset: 0; z-index: 10000; background: var(--s-bg, Canvas); color: var(--s-fg, CanvasText); padding: 24px;
  font: 18px system-ui, sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 12px; text-align: center; }
#slurp-gone button { font: inherit; padding: 8px 20px; cursor: pointer; color: inherit; background: var(--s-panel, transparent);
  border: 1px solid var(--s-muted, currentColor); border-radius: 6px; }
/* …for good, with edits that are not saved: each script's text, to copy */
#slurp-gone:has(textarea) { justify-content: flex-start; overflow-y: auto; }
#slurp-gone:has(textarea) p { margin: 0; flex: none; max-width: 100%; overflow-wrap: anywhere; }
#slurp-gone textarea { flex: 1 0 9em; width: min(100%, 110ch); resize: none; padding: 8px; font: 14px/1.5 monospace;
  color: inherit; background: var(--s-panel); border: 1px solid var(--s-line); border-radius: 6px; }
@keyframes slurp-pulse { from { opacity: .4; } to { opacity: 1; } }
"""


# what is typed in slurp are names, paths and commands: a phone's keyboard must not change them (iOS makes a dash of --,
# a capital of the first letter); a field for prose (notes, a reason) has PROSE
LITERAL = "autocapitalize=off autocorrect=off spellcheck=false"
PROSE = "autocapitalize=sentences autocorrect=on spellcheck=true"

# the field a dialog opens with the cursor in; not under a finger: the keyboard would come with it and cover half of what
# was opened before one read it (asked in the browser: only it knows)
AUTOFOCUS = """:autofocus="!matchMedia('(pointer: coarse)').matches\""""

def field_defaults():
  """The look of every field (NiceGUI's defaults of its classes, for the elements made afterwards): outlined, dense; what
  is typed in it is taken as it is"""
  from nicegui import ui
  for kind in (ui.input, ui.select, ui.number):
    kind.default_props("outlined dense")
  ui.input.default_props(LITERAL)
  ui.textarea.default_props("outlined " + LITERAL)

def dark(config):
  """The page's dark mode from the config's "web_theme": None follows the browser's system (Quasar's auto)"""
  return {"light": False, "dark": True}.get((config or {}).get("web_theme"))

EDITOR_LIGHT, EDITOR_DARK = "basicLight", "vscodeDark" # (CodeMirror's themes, as NiceGUI has them)

# the countdowns to the next refresh count down in the browser (show_countdown): data-countdown="<deadline>:<seconds
# left when it was sent>"; the seconds are counted from when the page got them (no clock of the server's needed)
COUNTDOWN_JS = """<script>
setInterval(() => {
  for (const el of document.querySelectorAll("[data-countdown]")) {
    const key = el.getAttribute("data-countdown");
    if (el._slurpKey !== key) { el._slurpKey = key; el._slurpLeft = +key.split(":")[1]; el._slurpAt = performance.now(); }
    const left = Math.max(0, Math.ceil(el._slurpLeft - (performance.now() - el._slurpAt) / 1000));
    const text = Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
    const said = el.querySelector(".q-btn__content .block")?.firstChild; // (the text itself: one put in its place would not hear what slurp says next)
    if (said && said.nodeValue !== text) said.nodeValue = text;
  }
}, 250);
</script>"""

# the script editors (CodeMirror) follow the page's light or dark (also an automatic one, which only the browser knows):
# a dark theme while the body is dark, the light one else; an editor not yet made is looked at again in the next round
EDITOR_JS = """<script>
setInterval(() => {
  const theme = document.body.classList.contains("body--dark") ? "%s" : "%s";
  for (const el of document.querySelectorAll(".nicegui-codemirror")) {
    if (el._slurpTheme === theme) continue;
    const editor = typeof getElement === "function" ? getElement(el) : null;
    if (!editor || !editor.editor || !editor.setTheme) continue;
    editor.setTheme(theme); el._slurpTheme = theme;
  }
}, 300);
</script>""" % (EDITOR_DARK, EDITOR_LIGHT)

# the rows of tabs (the header's and the subtabs: Quasar's, which scroll only by their arrows) scroll sideways with the
# mouse wheel too (and a touchpad's sideways swipe); at their end the wheel scrolls the page as before
WHEEL_JS = """<script>
document.addEventListener("wheel", (e) => {
  const row = e.target.closest ? e.target.closest(".q-tabs__content") : null;
  if (!row || row.scrollWidth <= row.clientWidth + 1) return;
  const d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
  if (!d) return;
  const before = row.scrollLeft;
  row.scrollLeft += e.deltaMode === 1 ? d * 32 : e.deltaMode === 2 ? d * row.clientWidth : d;
  if (row.scrollLeft !== before) e.preventDefault();
}, {passive: false});
</script>"""

# a tooltip shows while a finger presses, not after it: a field that was tapped keeps the focus, and Quasar its tooltip
# with it, over what is under it as long as one types. (The mouse, and a keyboard's Tab: as before)
FINGER_JS = """<script>
(() => {
  const finger = (e) => {
    const touch = e.pointerType === "touch";
    if (touch ? e.type === "pointermove" : e.type === "keydown" && e.key !== "Tab") return;
    if (touch && e.type === "pointerdown") for (const tip of document.querySelectorAll(".q-tooltip")) tip.classList.add("slurp-old");
    document.body.classList.toggle("slurp-lifted", touch && e.type !== "pointerdown");
  };
  for (const type of ["pointerdown", "pointermove", "pointerup", "pointercancel", "keydown"]) addEventListener(type, finger, {capture: true, passive: true});
})();
</script>"""

# a table sorted by a click on a header (sortable): first the order it came in (slurp's, the "natural" one), then
# ascending, descending, and that order again (Quasar's three clicks). Values compared as what they say: numbers,
# sizes (12 KiB, 1.5 GB), durations (1-02:03:04, 5:00), percentages, else words with their numbers as numbers
# (node9 < node10); a cell made of parts (a list) by its words; empty cells last. A row's _first stays at the top (..),
# its _group goes before its order (directories before files)
SORT_JS = r"""<script>
window.slurpSort = (() => {
  const words = new Intl.Collator(undefined, {numeric: true, sensitivity: "base"});
  const UNITS = {b: 1, k: 1e3, kb: 1e3, kib: 1024, m: 1e6, mb: 1e6, mib: 1024 ** 2, g: 1e9, gb: 1e9, gib: 1024 ** 3,
                 t: 1e12, tb: 1e12, tib: 1024 ** 4, p: 1e15, pb: 1e15, pib: 1024 ** 5};
  const text = (v) => Array.isArray(v) ? v.map((p) => p && typeof p === "object" ? (p.text ?? p[0] ?? "") : p).join("")
    : v && typeof v === "object" ? (v.text ?? JSON.stringify(v)) : String(v ?? "");
  const key = (v) => {
    if (typeof v === "number" || typeof v === "boolean") return [0, +v];
    const t = text(v).replace(/<[^>]*>/g, "").trim();
    if (!t || t === "—" || t === "-") return [2, ""];
    let m = t.match(/^[-+]?\d+(?:[.,]\d+)?%?$/);
    if (m) return [0, parseFloat(t.replace(",", "."))];
    m = t.match(/^(\d+(?:\.\d+)?)\s*([kmgtp]?i?b|[kmgtp])$/i);
    if (m && UNITS[m[2].toLowerCase()]) return [0, parseFloat(m[1]) * UNITS[m[2].toLowerCase()]];
    m = t.match(/^(?:(\d+)-)?(?:(\d+):)?(\d+):(\d\d)(?:\.\d+)?$/);
    if (m) return [0, ((+(m[1] || 0) * 24 + +(m[2] || 0)) * 60 + +m[3]) * 60 + +m[4]];
    return [1, t];
  };
  return (rows, by, descending) => {
    if (!by) return rows;
    const dir = descending ? -1 : 1;
    const value = (row) => row._sort && by in row._sort ? row._sort[by] : row[by];
    const keyed = rows.map((row, i) => ({row, i, k: key(value(row))}));
    keyed.sort((a, b) => {
      if (!!a.row._first !== !!b.row._first) return a.row._first ? -1 : 1;
      const g = (a.row._group ?? 0) - (b.row._group ?? 0);
      if (g) return g;
      if (a.k[0] !== b.k[0]) return a.k[0] === 2 ? 1 : b.k[0] === 2 ? -1 : (a.k[0] - b.k[0]) * dir;
      const c = a.k[0] === 0 ? a.k[1] - b.k[1] : words.compare(a.k[1], b.k[1]);
      return c ? c * dir : a.i - b.i;
    });
    return keyed.map((x) => x.row);
  };
})();
</script>"""

def sortable(table, skip=()):
  """A table sorted by a click on a header (SORT_JS: from the order it came in, then up, down, back), each column with
  a label but those in skip; its columns may be set anew later: those keep the flag (dict(c, …))"""
  table.columns = [dict(c, sortable=True) if c.get("label") and c["name"] not in skip else c for c in table.columns]
  table.props(':sort-method="(rows, by, descending) => window.slurpSort(rows, by, descending)"')
  return table

# every terminal of the page (a shell, a tab's login, a transfer's login, the SSH check: xterm.js) on a dark page: a
# background of its own, darker than the page's (--s-bg #161618) but not black, easier on the eye; on a light page
# xterm's own. Set as xterm's theme whenever the page turns dark or light, or a terminal comes (then also what
# web/termkeys.py does to it: a phone's font, a finger)
TERMINAL_DARK_BG = "#0e0e10"
TERMINAL_JS = """<script>
(() => {
  const DARK = {background: "DARK_BG"};
  function apply() {
    const dark = document.body.classList.contains("body--dark");
    for (const el of document.querySelectorAll(".xterm")) {
      const host = el.parentElement, m = host && /^ng-(\\d+)$/.exec(host.id);
      const c = m && getElement(Number(m[1]));
      if (!c || !c.terminal) continue;
      window.slurpKeys?.dress(c);
      if (c.terminal.slurpDark === dark) continue;
      c.terminal.slurpDark = dark;
      try { c.terminal.options.theme = dark ? DARK : {}; } catch (e) {}
    }
  }
  let queued = false;
  const later = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; apply(); }); } };
  window.slurpTerminalTheme = apply;
  const start = () => { new MutationObserver(later).observe(document.body, {attributes: true, attributeFilter: ["class"], childList: true, subtree: true}); later(); };
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
})();
</script>""".replace("DARK_BG", TERMINAL_DARK_BG)

# (a table with virtual scroll renders only the rows that fit where it is, measured when its rows come: rows that came
# while it was hidden (its subtab or tab not shown, a list behind Connect) were measured in no room, a dozen drawn under
# a scrollbar for all of them until a scroll. Each such table of the page: measured again when it comes into view, its
# height from none to some. It also keeps the heights of the rows it measured: measured again when they are others: the
# page turned narrow or wide (a phone's rows are two lines; the page's elements are drawn anew, so that row_height is
# asked again), or on a phone the table's width changed (it was turned: what wrapped fits); the row at the top stays.
# And Quasar draws what changed in the page's next frame, and of two changes before it often the first alone (a page in
# the background gets no frames, a slow one late ones): of a list that lost a row and got one the last was missing when one
# looked, one that was emptied and filled again had none, until a row came or went or it was scrolled. So after each change
# of their number, and each measuring: where rows are missing that are to be in sight, it is measured again (not while it is
# scrolled: there they come). A list whose last row is drawn always is, after a tenth of a second without a frame: Quasar has
# measured the rows of one change as the other's by then, and past the last one it loses count, which shows only later: the
# list goes to its top, and its last rows are out of reach. Elsewhere nothing is lost, and measured again it would move by up
# to a row in a browser that does not hold what is in sight (Safari))
VIRTUAL_JS = """<script>
(() => {
  const narrow = window.matchMedia("NARROW");
  const watched = new Set(), sizes = new WeakMap(), checks = new WeakMap(), waits = new WeakSet(), ends = new WeakSet();
  const table = (el) => { const m = /^ng-(\\d+)$/.exec(el.id), c = m && getElement(Number(m[1])); return c && c.$refs && c.$refs.qRef; };
  const place = (el) => el.querySelector(".q-table__middle").scrollTop;
  const again = (el, tries = 4) => {
    const q = table(el);
    if (!q || !q.computedRows.length) return; // (none yet: Quasar measures them as they come. Measured without, it does not draw those of the next moment)
    q.resetVirtualScroll();
    check(el, tries);
  };
  const check = (el, tries = 4) => {
    const at = place(el), mine = {};
    checks.set(el, mine); // (the last one counts: in the background they all wait for the same frame)
    setTimeout(() => requestAnimationFrame(() => { // (after Quasar's own, which wait for it too)
      if (checks.get(el) === mine && tries && el.isConnected && lacks(el)) (place(el) === at ? again : check)(el, tries - 1);
    }), 200);
  };
  const atEnd = (el) => !(parseFloat([...el.querySelectorAll(".q-virtual-scroll__padding td")].pop()?.style.height) >= 1); // (no space for rows after those drawn)
  const changed = (el) => { // (the number of its rows)
    check(el);
    if (atEnd(el)) ends.add(el);
    if (waits.has(el)) return;
    waits.add(el);
    const since = Date.now();
    requestAnimationFrame(() => setTimeout(() => { // (after all that waited for this frame, before Quasar looks again)
      waits.delete(el);
      if ((ends.delete(el) || atEnd(el)) && Date.now() - since > 100 && el.isConnected && el.clientHeight) again(el);
    }, 0));
  };
  const lacks = (el) => { // (rows that are to be in sight: the space of rows not drawn is, or not even that is there)
    const q = table(el), view = el.querySelector(".q-table__middle").getBoundingClientRect();
    if (!q || !view.height || el.querySelector(".q-virtual-scroll__content").rows.length >= q.computedRows.length) return false;
    const [before, after] = [...el.querySelectorAll(".q-virtual-scroll__padding")].map(e => e.getBoundingClientRect());
    return before.height + after.height < 1 || before.height > 1 && before.bottom > view.top + 1 || after.height > 1 && after.top < view.bottom - 1;
  };
  const seen = new ResizeObserver(entries => {
    for (const e of entries) {
      const el = e.target, h = el.clientHeight, w = el.clientWidth, before = sizes.get(el) || [0, w];
      sizes.set(el, [h, h ? w : before[1]]);
      if (h > 0 && (before[0] === 0 || narrow.matches && w !== before[1])) again(el);
      else if (h > before[0]) check(el); // (a window that got higher: Quasar looks only when it is scrolled)
    }
  });
  narrow.addEventListener("change", () => {
    if (!watched.size) return; // (none yet, maybe no page yet: a table that comes later asks for itself)
    getElement(0).$root.$forceUpdate();
    setTimeout(() => { for (const el of watched) if (el.isConnected && el.clientHeight) again(el); }, 0);
  });
  function watch() {
    for (const el of document.querySelectorAll(".q-table__container[id^='ng-']")) {
      const q = table(el);
      if (watched.has(el) || !q || !el.querySelector(".q-virtual-scroll__content")) continue;
      watched.add(el);
      sizes.set(el, [el.clientHeight, el.clientWidth]);
      seen.observe(el);
      q.$watch(() => q.computedRows.length, () => changed(el));
      check(el); // (rows that came before)
    }
    for (const el of watched) if (!el.isConnected) { watched.delete(el); seen.unobserve(el); }
  }
  let queued = false;
  const later = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; watch(); }); } };
  const start = () => { new MutationObserver(later).observe(document.body, {childList: true, subtree: true}); later(); };
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
})();
</script>""".replace("NARROW", NARROW)

# (on a phone what slurp says lies over the rows of tabs, for seconds: a tap on it takes it away. One that goes through it
# meets what is under it, unseen: a tab, the ✕ of a shell, which ends with all that runs in it. On a tablet it is there only
# while the keyboard is: a tap on it does nothing, but it leaves the keyboard: else it would go down with it, and the next tap
# go through)
TOAST_JS = """<script>
document.addEventListener("DOMContentLoaded", () => {
  const say = Quasar.Notify.create, narrow = window.matchMedia("NARROW");
  Quasar.Notify.create = (o) => {
    const end = say({...o, position: narrow.matches ? "bottom-right" : o.position, // (there all are in one list, a new one under the others: it moves none away from a finger)
      attrs: {...o.attrs, onClick: () => { if (narrow.matches) end(); },
        onMousedown: (e) => { if (narrow.matches || document.body.classList.contains("slurp-keyboard")) e.preventDefault(); }}}); // (the field or shell one types in keeps the keyboard)
    return end;
  };
});
</script>""".replace("NARROW", NARROW)

def head():
  """What the page's head gets: the tokens and the shared classes (a phone's last: web/narrow.py), the countdowns', the
  editors', the tab rows' (the wheel, a tab moved: web/tabmove.py), the tooltips', the notifications', the tables' and
  terminals' scripts (their keys for a finger: web/termkeys.py), the views' boxes' (web/viewbox.py), a phone's fields'
  (web/fields.py), what a finger pulls down (web/pull.py), the copy buttons' (web/clipboard.py)"""
  from . import clipboard, fields, narrow, pull, tabmove, termkeys, viewbox
  return (f"<style>{CSS}{tabmove.CSS}{termkeys.CSS}{narrow.css()}</style>{COUNTDOWN_JS}{EDITOR_JS}{WHEEL_JS}{tabmove.MOVE_JS}{FINGER_JS}{TOAST_JS}{SORT_JS}{termkeys.KEYS_JS}"
          f"{TERMINAL_JS}{VIRTUAL_JS}{viewbox.JS}{fields.JS}{pull.head()}{clipboard.JS}")

def colors():
  """Quasar's brand colours as the page's: the accent as primary, the grounds of dark mode as the tokens'"""
  return {"primary": ACCENT, "dark": "#1f1f22", "dark_page": "#161618"}

# the TUI's concepts (resources/icons.py) as icons of Material Symbols (Outlined, NiceGUI's own copy: no CDN); the
# web shows these in place of the terminal's plain symbols in front of a label
ICON = {
  "local": "computer", "cluster": "dns", "jobs": "list", "shell": "terminal", "drive": "storage", "folder": "folder",
  "file": "draft", "script": "description", "docs": "menu_book", "status": "traffic", "health": "monitor_heart",
  "quota": "pie_chart", "scratch": "cleaning_services", "rules": "fact_check", "steps": "format_list_numbered",
  "progress": "pie_chart", "options": "settings", "web": "language", "interactive": "keyboard", "categories": "sell",
  "new_script": "add", "filter": "search", "key": "key", "about": "info", "quit": "logout", "array": "grid_view",
  "transfer": "swap_vert",
  "connect": "power", "reconnect": "sync", "disconnect": "power_off", "reload": "refresh", "copy": "content_copy",
  "revoke": "link_off", "check": "fact_check", "edit": "edit", "submit": "send", "test": "science",
  "explain": "lightbulb", "restart": "restart_alt", "cancel_job": "cancel",
  "pending": "schedule", "running": "play_circle", "completed": "check_circle", "failed": "error",
  "cancelled": "cancel", "timeout": "timer_off", "suspended": "pause_circle", "requeued": "replay",
  "markdown": "article", "hdf5": "database", "core": "bug_report", "text": "description", "code": "code",
  "image": "image", "archive": "folder_zip",
}

# a style of the TUI's texts (joblist.state_style: its colour) -> the badge's kind
BADGE = {"green": "b-ok", "bold green": "b-ok", "red": "b-err", "bold red": "b-err", "yellow": "b-warn", "bold yellow": "b-warn",
         "magenta": "b-run", "bold magenta": "b-run", "blue": "b-info", "bold blue": "b-info", "cyan": "b-info"}

def badge_class(style):
  return f"slurp-badge {BADGE.get(style, 'b-muted')}"

def countdown(text):
  """The words of the terminal's countdown (⟳ 0:42, ⟳ off, ⟳ <why it waits>) without its ⟳: the pill's icon says it"""
  return text.removeprefix("⟳").strip()

def show_countdown(button, on, every, last, now, waits=None):
  """A countdown pill (each second, from the view's tick): while it counts to a known moment, the browser counts
  (COUNTDOWN_JS) and the server sends only a new moment; off or waiting: its words, when they change"""
  import math
  from .. import joblist
  text = countdown(joblist.countdown(on, every, last, now, waits))
  counting = bool(on and last and not waits)
  state = ("count", round(last + every, 3)) if counting else ("words", text)
  if getattr(button, "slurp_count", None) == state:
    return
  button.slurp_count = state
  button.text = text
  if counting:
    button.props(f'data-countdown="{state[1]}:{max(0, math.ceil(last + every - now))}"')
  else:
    button.props(remove="data-countdown")

def icon(name):
  """A concept's icon, as Quasar names it ("" when it has none)"""
  found = ICON.get(name)
  return f"sym_o_{found}" if found else ""
