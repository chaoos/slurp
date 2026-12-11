"""The app's side of the web UI, for Options (web/options.py): what a browser's dialog shows, its check, its Save, a
rule muted or reported again. The commands of WebCore (ui/webui.py), each an async method: the config is read and
written in a thread (never on an event loop), what the app does then on Textual's loop (self.call).

What the dialog shows is ONE snapshot, made when it opens (options()):

  {"values": what it shows (optionsview.values_of: a text for what is typed, the choice's value for what is chosen,
   "checks_muted" a sorted list): pass it back as Save's "shown",
   "look": the keys a browser does not change (optionsview.LOOK: the terminal's look, decision R2 of M5),
   "look_text": {key: its value in words}, "active": the kind of view that is active ("terminal" or "web"),
   "themes": the terminal's themes, "rules": [(id, title)] of the checks (the muted ones: values["checks_muted"]),
   "remembered": [{"id", "label", "icon", "text", "button"}] (optionsview.remembered: Forget's ids), "tabs": (label,
   text), "path": where it is stored (optionsview.stored_text)}

Nothing in it is a secret (no password, no token, no key: the config keeps none of them; the tabs' destinations and
the drives' paths are what the terminal's Options shows).

Save writes only what was changed in that dialog against what it showed (decision L2.3), on the config as it is now;
a LOOK field changed from a browser is refused. What a view saved is said to every view (the topic "options" of no
tab: {"keys": the config keys written, "by": who (None: slurp's terminal; else the web link a page came through, "":
not known), "said": the notice (None: none), "page": the client id of the page that did it (it says its own answer)});
the terminal is told when a browser did it, and its windows check their jobs again when the muted rules changed, as
after its own Save (app.options_changed)."""

import asyncio

from .. import optionsview as OV
from ..transferwizard import has_control

LOOK_REFUSED = "{fields}: the terminal's, set in slurp's terminal"
LIMIT = 4000 # characters of a value


def clean(values):
  """What a page sent as a dialog's values -> (values, "") or (None, why not): each a text without control characters
  of a sane length, the muted rules a list of such"""
  if not isinstance(values, dict):
    return None, "no values"
  out = {}
  for key in (*OV.WORK, *OV.LOOK):
    value = values.get(key)
    if key == "checks_muted":
      value = [] if value is None else value
      if not isinstance(value, (list, tuple)) or len(value) > 1000 or not all(isinstance(v, str) and len(v) < 32 and not has_control(v) for v in value):
        return None, "the muted rules are no list of rules"
      out[key] = sorted(set(value))
    elif value is None:
      out[key] = ""
    elif not isinstance(value, str) or len(value) > LIMIT or has_control(value):
      return None, "a field has a character that is not text"
    else:
      out[key] = value
  return out, ""


class OptionCommands:
  """(a part of WebCore: self.app, self.call are WebCore's)"""

  async def options(self):
    """What a browser's Options dialog shows when it opens (the module's docstring)"""
    from ..checks import engine as checks
    def app_side():
      themes = sorted(getattr(self.app, "available_themes", None) or ())
      return themes, getattr(self.app, "theme", "") or "", getattr(self.app, "view_kind", "terminal")
    themes, theme, active = await self.call(app_side)
    def read():
      config = OV.current()
      values = OV.values_of(config, themes, theme)
      remembered, tabs = OV.remembered(config)
      return {"values": values, "look": list(OV.LOOK), "look_text": {key: OV.look_text(key, values[key]) for key in OV.LOOK},
              "active": active, "themes": themes, "rules": [(r.id, r.title) for r in checks.RULES.values()],
              "remembered": remembered, "tabs": tabs, "path": OV.stored_text()}
    return await asyncio.to_thread(read)

  async def options_validate(self, values, shown):
    """What Save would do with the dialog's values (shown: options()["values"]) -> {"changes": the keys it would
    write, "errors": what keeps it from being saved (say the first), "warnings": parts (the progress settings: slow),
    "look": the LOOK keys among the changes (refused from a browser)}"""
    values, why = clean(values)
    shown, why_shown = clean(shown) if why == "" else (None, why)
    if why or why_shown:
      return {"changes": [], "errors": [why or why_shown], "warnings": [], "look": []}
    changes, errors, warnings = OV.validate(values, shown)
    return {"changes": sorted(changes), "errors": errors, "warnings": warnings, "look": OV.look_changed(changes)}

  async def options_save(self, values, shown, forget=(), by="", page=None):
    """Save of a browser's dialog: what was changed in it against what it showed (shown: options()["values"]), and
    what was forgotten (ids of options()["remembered"]), written to the config as it is now -> {"ok": True, "saved":
    the keys written ([]: nothing changed, nobody is told)}, {"errors": [what keeps it from being saved]}, or {"error":
    why not} (a LOOK field changed: the terminal's). by: the page's web link (web/tabs.py by(view)), page: its client
    id"""
    values, why = clean(values)
    shown, why_shown = clean(shown) if why == "" else (None, why)
    if why or why_shown:
      return {"error": why or why_shown}
    forget = [f for f in (forget or ()) if isinstance(f, str) and len(f) < LIMIT and not has_control(f)
              and (f.startswith("drive:") or f in dict(OV.REMEMBERED))]
    changes, errors, _warnings = OV.validate(values, shown)
    if errors:
      return {"errors": errors}
    look = OV.look_changed(changes)
    if look:
      return {"error": LOOK_REFUSED.format(fields=", ".join(OV.label(k, web=True) for k in look))}
    if not changes and not forget:
      return {"ok": True, "saved": []}
    keys = await asyncio.to_thread(OV.save, changes, forget, shown)
    await self.call(lambda: self.app.options_changed(keys, by if isinstance(by, str) else "", page=page))
    return {"ok": True, "saved": keys}

  async def options_mute(self, rule_id, muted=True, by="", page=None):
    """A rule muted (never reported again: Mute … everywhere) or reported again, from a browser -> "" or why not.
    Every view hears of it (the topic "options"); the terminal's windows check again"""
    from ..checks import engine as checks
    if rule_id not in checks.RULES:
      return f"there is no rule {rule_id}"
    await asyncio.to_thread(OV.mute, rule_id, muted is not False)
    by = by if isinstance(by, str) else ""
    told = getattr(self.app, "options_changed", None) # (an app without the views to tell: a test's stand-in of the checks)
    if told is not None:
      await self.call(lambda: told(["checks_muted"], by, page=page, said=OV.muted_text(rule_id, muted is not False, by)))
    return ""
