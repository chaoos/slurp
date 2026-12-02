"""The web's wording of the help (slurp/helptexts_web.py, decision R4 of M5) through the ? of every view (web/help.py;
NiceGUI's simulated browser): every view and dialog of the web UI (the foundation's list, HELP_OF, and the views of
M5's stage 4) has its own text, none falls back to the terminal's; what is true everywhere and About's text too; the
texts name controls and the web's layout, never a key or the terminal's layout; "the machine slurp runs on" (R5)."""
import re

import pytest

from categorykit import opened, until, with_categories
from endpointkit import dialogs, top
from nicekit import emit

pytest.importorskip("nicegui")

from slurp import about, helptexts, helptexts_web  # noqa: E402
from slurp.web import help as web_help  # noqa: E402
from test_stage4_foundation import HELP_OF  # noqa: E402

STAGE4 = ["OverviewScreen", "ClusterInfoScreen", "QuotaScreen", "ScratchScreen", "H5Screen", "GuidesScreen", "RuleCatalogueScreen", "UpdateScreen"]
KEYS = sorted({key for keys in HELP_OF.values() for key in keys} | set(STAGE4))
# what names a key or the terminal's layout (the web's texts name the control, R4)
KEYED = [r"\bF\d+\b", r"\bCtrl\b", r"Ctrl[-+]", r"(?<![\w$`])`[A-Za-z!/?:.\[\]{}]`(?![\w$`])", r"\bEsc\b", r"\bEnter\b", r"\bSpace\b", r"Backspace", r"`Del`",
         r"pane on the right", r"footer", r"title bar", r"arrow keys", r"`[↑↓]`", r"\(`[a-z]`", r"\bthis machine\b"]


NOT_KEYS = ["`D` waits for I/O"] # (a process's state, as ps shows it)


def keyed(text):
  for words in NOT_KEYS:
    text = text.replace(words, "")
  return [p for p in KEYED if re.search(p, text)]


def test_every_view_has_the_webs_wording(check):
  missing = [k for k in KEYS if k not in helptexts_web.WEB_HELP]
  check("every view's key (the foundation's list and stage 4's) has the web's text", missing == [], missing)
  fallback = [k for k in KEYS if not helptexts.web_help(k)[2] or helptexts.NOT_REWORDED in web_help.help_markdown(k)[1]]
  check("…none falls back to the terminal's, none marked as not reworded (also what is true everywhere)", fallback == [], fallback)
  check("what is true everywhere: the web's", helptexts.web_everywhere()[1] and helptexts.web_everywhere()[0] == helptexts_web.WEB_EVERYWHERE.strip())
  check("About's text: the web's", about.web_about()[1] and about.web_about()[0] == helptexts_web.WEB_ABOUT.strip())
  extra = sorted(set(helptexts_web.WEB_HELP) - set(KEYS))
  check("…and no text for a view the web has not", extra == [], extra)
  titles = [k for k in KEYS if not helptexts_web.WEB_HELP[k][0]]
  check("each with its title", titles == [], titles)

def test_no_keys_in_the_webs_texts(check):
  texts = {**{k: text for k, (_, text) in helptexts_web.WEB_HELP.items()}, "everywhere": helptexts_web.WEB_EVERYWHERE, "about": helptexts_web.WEB_ABOUT}
  found = {k: keyed(text) for k, text in texts.items() if keyed(text)}
  check("no key and no layout of the terminal's in any web text", found == {}, found)
  check("…the test sees them in the terminal's", keyed(helptexts.VIEW_HELP["MainScreen"][1]) and keyed(helptexts.EVERYWHERE), "")
  quit_ = {k: t for k, t in texts.items() if re.search(r"\bQuit\b|`q`", t)}
  check("no Quit in a browser (R3)", quit_ == {}, list(quit_))


def test_every_views_help_shown_by_its_question_mark(check, core):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    shown, wrong = [], []
    for key in KEYS:
      with view.area:
        button = web_help.help_button(key) # (the ? as a view makes it)
      emit(button, "click", {})
      ok = await until(core, lambda: dialogs(user) and any(e.props.get("data-testid") == f"help-dialog-{key}" for e in top(user).descendants()), 2)
      d = top(user)
      text = " ".join(getattr(e, "content", "") or "" for e in d.descendants())
      shown.append(key)
      if not ok or helptexts.NOT_REWORDED in text or helptexts_web.WEB_HELP[key][1].strip()[:40] not in text or "## Everywhere" not in text:
        wrong.append(key)
      d.close()
      await until(core, lambda: not dialogs(user), 2)
      button.delete()
    check("the ? of each view shows the web's text and what is true everywhere, never marked as not reworded", wrong == [] and shown == KEYS, wrong)
  simulate(core, scenario)
