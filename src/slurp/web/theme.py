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
}
.body--dark {
  --s-bg: #161618; --s-panel: #1f1f22; --s-fg: #e8e8ea; --s-muted: #9a9aa2; --s-line: #333338; --s-accent: #6f95f0;
  --s-accent-fg: #0d0d0f; --s-code: #2a2a2e;
  --s-ok: #6fd28f; --s-ok-bg: #18301f; --s-info: #9fb6ec; --s-info-bg: #1d2840; --s-warn: #f0bf5a; --s-warn-bg: #3a2d10;
  --s-err: #ff8a7a; --s-err-bg: #3d1a16; --s-run: #c3a3f5; --s-run-bg: #2c2140;
}

/* toasts: one quiet kind (the page's text colour as their ground), errors in red; a small icon says which */
.q-notification.slurp-toast { background: var(--s-fg) !important; border-radius: 8px; max-width: 520px;
  box-shadow: 0 4px 18px rgba(0, 0, 0, .2); }
.q-notification.slurp-toast, .q-notification.slurp-toast .q-notification__message,
.q-notification.slurp-toast .q-notification__caption { color: var(--s-bg) !important; }
.q-notification.slurp-toast .q-notification__caption { opacity: .75; }
.q-notification.slurp-toast .q-notification__icon { color: var(--s-bg) !important; }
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
  """Quasar's brand colours as the page's: the accent as primary"""
  return {"primary": ACCENT}
