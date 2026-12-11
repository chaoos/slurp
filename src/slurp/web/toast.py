"""The page's notifications (ui.notify's, in one look: theme.py's toasts). At the bottom right unless a caller says
where (the links' dialogs: at the bottom left, clear of their buttons); an error stays longer and is red, the others are
quiet, with a small icon of their kind."""

ICONS = {None: "info", "info": "info", "ongoing": "info", "positive": "check_circle", "warning": "warning", "negative": "error"}
POSITION = "bottom-right"
SECONDS = 4 # (how long one stays, unless its caller says; an error: at least ERROR_SECONDS)
ERROR_SECONDS = 9


def options(type=None, caption=None, timeout=None, position=None, multi_line=False, **kwargs):
  """The options of ui.notify for a toast of this kind (timeout in milliseconds, as ui.notify's)"""
  kind = type if type in ICONS else None
  if timeout is None:
    timeout = SECONDS * 1000
  if kind == "negative":
    timeout = max(timeout, ERROR_SECONDS * 1000) if timeout else timeout
  made = {"position": position or POSITION, "icon": ICONS[kind], "classes": f"slurp-toast slurp-toast-{kind or 'info'}",
          "timeout": timeout, "multi_line": multi_line, **kwargs}
  if caption:
    made["caption"] = caption
  return made

def toast(message, type=None, caption=None, timeout=None, position=None, multi_line=False, **kwargs):
  """A notification on this page, as ui.notify (its type: None, "positive", "warning", "negative"...)"""
  from nicegui import ui
  ui.notify(message, **options(type, caption, timeout, position, multi_line, **kwargs))
