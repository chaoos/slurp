"""The look of the web UI's page: colour tokens for light and dark (Quasar's body--light / body--dark, which follow the
system until the page chooses), and the classes the views share: the toasts, the busy state of a control or a part of
the page, the pill that says slurp is not reachable. In the page's head (no files from elsewhere: nothing from a CDN)."""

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
body .q-header { background: #2f5fd0 !important; } /* (the header keeps the deep accent under its white text) */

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
  box-shadow: 0 4px 18px rgba(0, 0, 0, .2) !important; }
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

/* a part of the page that waits for what it asked */
.slurp-busy { opacity: .55; cursor: progress !important; transition: opacity .15s; }
.slurp-busy * { pointer-events: none; }

/* slurp not reachable: a pill at the bottom, the page dimmed and not clickable until it is back */
#slurp-down { display: none; position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%); z-index: 9000;
  align-items: center; gap: 6px; font: 600 13px/1.4 system-ui, sans-serif; padding: 4px 12px; border-radius: 999px;
  color: var(--s-err); background: var(--s-err-bg); box-shadow: 0 2px 10px rgba(0, 0, 0, .15); }
#slurp-down::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: currentColor;
  animation: slurp-pulse 1.1s ease-in-out infinite alternate; }
body.slurp-down #slurp-down { display: inline-flex; }
body.slurp-down #app { opacity: .55; pointer-events: none; transition: opacity .2s; }
body.slurp-down #popup { display: none; } /* (NiceGUI's own "Connection lost": the pill says it) */
@keyframes slurp-pulse { from { opacity: .4; } to { opacity: 1; } }
"""


def dark(config):
  """The page's dark mode from the config's "web_theme": None follows the browser's system (Quasar's auto)"""
  return {"light": False, "dark": True}.get((config or {}).get("web_theme"))

def head():
  """What the page's head gets: the tokens and the shared classes"""
  return f"<style>{CSS}</style>"

def colors():
  """Quasar's brand colours as the page's: the accent as primary, the grounds of dark mode as the tokens'"""
  return {"primary": ACCENT, "dark": "#1f1f22", "dark_page": "#161618"}
