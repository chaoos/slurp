"""About slurp in a browser (web/about.py; NiceGUI's simulated browser): from the header's ? slurp and the ☰ menu, a
dialog that only shows (no ? of its own, as the terminal's), one at a time: the web's wording of what slurp is and the
facts the terminal shows (the app's, for the tab the page shows: "active tab"; the view as the web UI's), Copy details
(them as text, as the terminal's), Guides and Rule catalogue of the tab shown (none: disabled), Close; the page gone
while the facts are asked."""
import asyncio
import logging

import pytest

from categorykit import choose, opened, until, with_categories
from endpointkit import button, dialogs, text_of, top
from nicekit import emit

pytest.importorskip("nicegui")

from slurp import about as AB  # noqa: E402
from slurp.web import about, catalogue, clipboard, guides  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def about_dialog(user):
  d = top(user)
  return d if d is not None and any(e.props.get("data-testid") == "about-dialog" for e in d.descendants()) else None

def markdown_of(d):
  from nicegui import ui
  return "".join(e.content for e in d.descendants() if isinstance(e, ui.markdown))


def test_about_from_the_header_and_the_menu(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  copied, reached = [], []
  async def copy_text(text, label, caption=None, parent=None, position="bottom"):
    copied.append((text, label))
    return True
  monkeypatch.setattr(clipboard, "copy_text", copy_text)
  monkeypatch.setattr(guides, "open_guides", lambda panel, anchor="": reached.append(("guides", panel.uid)))
  monkeypatch.setattr(catalogue, "open_catalogue", lambda panel, rule_id="": reached.append(("catalogue", panel.uid, rule_id)))
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    header = next(e for e in user.client.elements.values() if e.props.get("data-testid") == "about")
    emit(header, "click", {})
    emit(header, "click", {})
    ok = await until(core, lambda: about_dialog(user) is not None, 2)
    await asyncio.sleep(0.2)
    d = about_dialog(user)
    check("the header's ? slurp: About slurp, once for a double click", ok and len(dialogs(user)) == 1
          and [c for c in core.calls if c[0] == "about"] == [("about", 11)], core.calls)
    text = markdown_of(d)
    check("…the facts the app says, for the tab the page shows, the view as the web UI's", "slurp-host.example" in text and "About slurp 9.9.9" in text
          and "the web UI, in a browser" in text and "## The machine slurp runs on" in text, text[-600:])
    check("…what slurp is, in the web's words", AB.web_about()[0] in text and AB.web_about()[1])
    check("…slurp's name and tagline as the terminal's", "All of slurm in one slurp" in text_of(d))
    check("…no ? of its own (the terminal's About has none)", not any(str(e.props.get("data-testid", "")).startswith("help-") for e in d.descendants()))
    check("…a dialog that only shows: a click beside it closes it", "persistent" not in d.props)
    emit(button(d, "⧉ Copy details"), "click", {})
    ok = await until(core, lambda: copied, 2)
    check("Copy details: the facts as text, as the terminal's", ok and copied[0] == (AB.about_text(core.about_facts), "the details of slurp and the machine it runs on"), copied)
    emit(button(d, "¶ Guides"), "click", {})
    ok = await until(core, lambda: reached and about_dialog(user) is None, 2)
    check("Guides: the guides of the tab shown, About closed", ok and reached == [("guides", 11)], reached)
    choose(user, "about")
    ok = await until(core, lambda: about_dialog(user) is not None, 2)
    check("the menu's About slurp: the same", ok)
    emit(button(about_dialog(user), "☑ Rule catalogue"), "click", {})
    ok = await until(core, lambda: len(reached) == 2 and about_dialog(user) is None, 2)
    check("Rule catalogue: the catalogue of the tab shown, About closed", ok and reached[-1] == ("catalogue", 11, ""), reached)
    view.shown = None # (no tab: e.g. every tab closed)
    choose(user, "about")
    await until(core, lambda: about_dialog(user) is not None, 2)
    d = about_dialog(user)
    check("no tab shown: Guides and the catalogue disabled (they are a tab's), no active tab asked", not button(d, "¶ Guides").enabled
          and not button(d, "☑ Rule catalogue").enabled and core.calls[-1] == ("about", None))
    emit(button(d, "Close"), "click", {})
    ok = await until(core, lambda: about_dialog(user) is None, 2)
    check("Close", ok)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_the_page_gone_while_asked(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  event = asyncio.Event()
  answer = type(core).about
  async def held(uid=None):
    await event.wait()
    return await answer(core, uid)
  monkeypatch.setattr(core, "about", held)
  async def scenario(user, server):
    view = await opened(user, server, core)
    task = asyncio.create_task(about.open_about(view))
    await asyncio.sleep(0.1)
    user.client.delete()
    event.set()
    await asyncio.wait_for(task, 2)
    check("the page gone while the facts are asked: no dialog, it ends, nothing logged", not errors(caplog) and user.client.id not in about.OPEN, errors(caplog))
  simulate(core, scenario)
