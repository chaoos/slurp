"""Options in a browser (web/options.py; NiceGUI's simulated browser): the dialog from the ☰ menu with the terminal's
seven sections in its order, slurp's work settings editable, the terminal's look shown as the terminal's, the web's
labels and notes, the progress warning as typed, the muted rules as a list to filter, What slurp remembers with
Forget; Save of only what was changed here (another view's Save meanwhile stays), its refusals said in the dialog,
which stays; who did it passed; Cancel and Esc. Against the app's own commands over the stand-in app (fake_options.py):
the config is the test's, read and written for real."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from categorykit import choose, opened, options_published, until, with_categories
from endpointkit import button, by_testid, click, dialogs, text_of, top, type_in
from nicekit import emit
from tabskit import came_through, notes

pytest.importorskip("nicegui")

from slurp import optionsview as OV  # noqa: E402
from slurp.config import load_config, update_config  # noqa: E402
from slurp.web import options  # noqa: E402
from slurp.web.job_actions import STYLES  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

async def open_dialog(user, core):
  """Options chosen in the ☰ menu -> its dialog (OptionsDialog), once it is there"""
  choose(user, "options")
  await until(core, lambda: options.OPEN.get(user.client.id) is not None and dialogs(user), 3)
  return options.OPEN.get(user.client.id)

def field(dialog, key):
  return dialog.fields[key]

def labels_of(box):
  from nicegui import ui
  return [e.text for e in box.descendants() if isinstance(e, ui.label)]

def style_of(box, words):
  """The classes of the part of box with those words"""
  from nicegui import ui
  return next((" ".join(e.classes) for e in box.descendants() if isinstance(e, ui.label) and words in e.text), None)

def remembered_config():
  update_config(drive_mounts={"daint": {"path": "/scratch/me", "read_only": True}, "lab": {"path": "/tmp/x"}},
                progress_files={"9001": "/scratch/me/p.log"}, tabs=[{"destination": "daint"}, {"destination": ""}])


def test_the_dialog(check, core, caplog):
  from nicegui import ui
  from test_pages import simulate
  from slurp.checks import engine as checks
  caplog.set_level(logging.WARNING)
  with_categories(core)
  remembered_config()
  async def scenario(user, server):
    await opened(user, server, core)
    d = await open_dialog(user, core)
    check("Options from the ☰ menu: a dialog that asks (only its buttons and Esc close it)", d is not None and d.dialog.value
          and d.dialog.props.get("no-backdrop-dismiss") is True, d and d.dialog.props)
    if d is None:
      return
    box = top(user)
    texts = labels_of(box)
    check("its title, the terminal's", texts[0] == "Options", texts[:2])
    sections = [t for t in texts if t in OV.SECTIONS]
    check("the terminal's seven sections, in its order", sections == list(OV.SECTIONS), sections)
    check("slurp's work: each field editable, with the config's values (the defaults)", {k: f.value for k, f in d.fields.items()} == {
          "web_theme": "", "start_page": "", "terminal_scrollback": "10000", "web_shell_minutes": "5", "progress_tail_kib": "64", "progress_tail_lines": "600",
          "progress_pace_points": "6", "link_relay": "ssh-j.com"} and all(f.enabled for f in d.fields.values()), {k: f.value for k, f in d.fields.items()})
    check("…their labels, the terminal's (the web UI's light or dark: its own)", [f.props.get("label") for f in d.fields.values()] == ["Light or dark in the web UI", "At the start a tab shows", "Scrollback (lines)",
          "Browser shells: kept after their page goes (minutes)", "End of a file read", "Of it, the last", "Current pace over", "Relay"],
          [f.props.get("label") for f in d.fields.values()])
    check("…the start page's choices, the terminal's", d.fields["start_page"].options == {"": "its overview", "jobs": "its job list"}, d.fields["start_page"].options)
    tips = {k: [e.text for e in box.descendants() if isinstance(e, ui.tooltip) and e.props.get("target") == f"#{f.html_id}"] for k, f in d.fields.items()}
    check("…the tooltips of the browser shells and the progress settings (their ranges)", tips["web_shell_minutes"] == [OV.web_shell_tip()]
          and tips["progress_tail_kib"] == [OV.progress_tip("progress_tail_kib")] and tips["progress_pace_points"] == [OV.progress_tip("progress_pace_points")], tips)
    looks = {k: text_of(by_testid(box, f"options-look-{k}")) for k in OV.LOOK}
    check("the terminal's look: shown as text with the note that it is the terminal's, no field for it", looks == {
          "theme": "Theme in a terminaltextual-dark(the terminal's: set in slurp's terminal)",
          "theme_web": "Theme of the terminal page in a browseras in the terminal(the terminal's: set in slurp's terminal)",
          "icons": "Iconsicons (slurp's icon font or a Nerd Font)(the terminal's: set in slurp's terminal)",
          "copy": "Copy in a terminalask how to get it, when slurp's machine has no clipboard tool(the terminal's: set in slurp's terminal)",
          "copy_web": "Copy in the terminal page in a browserask how to get it, when slurp's machine has no clipboard tool(the terminal's: set in slurp's terminal)"}
          and not set(d.fields) & set(OV.LOOK), looks)
    for key in ("theme", "icons", "copy", "tabs", "terminal_scrollback", "web_shell_minutes", "link_relay"):
      check(f"the note of {key}: the web's words", OV.note(key, web=True) in texts, key)
    check("…the progress note", OV.PROGRESS_NOTE.replace("job window", "job view") in texts)
    check("no progress warning for the defaults", not by_testid(box, "options-progress-warning").visible)
    rules = [b.text for b in d.rules.values()]
    check("the muted rules: every rule as 'R07  title', none muted", len(rules) == len(checks.RULES) and rules[0] == f"S01  {checks.RULES['S01'].title}"
          and not any(b.value for b in d.rules.values()), rules[:2])
    type_in(d.filter, "r07")
    shown = [rid for rid, b in d.rules.items() if b.visible]
    check("…filtered by what is typed (an id)", shown == ["R07"], shown)
    type_in(d.filter, "line endings")
    shown = [rid for rid, b in d.rules.items() if b.visible]
    check("…or words of its title", "S01" in shown and len(shown) < 5, shown)
    type_in(d.filter, "")
    check("…emptied: all of them", all(b.visible for b in d.rules.values()))
    entries = text_of(by_testid(box, "options-remembered"))
    check("What slurp remembers: the drives, the progress files, the arrays' patterns, the tabs of the next start", "Drive of daint/scratch/me  (read only)Forget" in entries
          and "Drive of lab/tmp/xForget" in entries and "Progress files chosen for jobs1 rememberedForget all" in entries
          and "Progress patterns of arrays0 remembered" in entries and "Tabs at the next startdaint, Local" in entries, entries)
    check("…nothing to forget: no button", by_testid(box, "options-forget-array_progress_patterns") is None)
    check("where it is stored, at the bottom", by_testid(box, "options-path").text == OV.stored_text())
    check("Cancel and Save", button(box, "Cancel") is not None and button(box, "Save") is not None)
    click(button(box, "Cancel"))
    await until(core, lambda: not dialogs(user), 2)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_the_progress_warning_and_refusals(check, core):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    await opened(user, server, core)
    d = await open_dialog(user, core)
    box = top(user)
    warning = by_testid(box, "options-progress-warning")
    type_in(field(d, "progress_tail_kib"), "4096")
    check("much more: a warning that it gets slower, at once as typed", warning.visible and "4096 KiB is a lot" in text_of(warning)
          and "slower" in text_of(warning) and style_of(warning, "4096 KiB") == STYLES["bold yellow"], text_of(warning))
    type_in(field(d, "progress_tail_lines"), "5")
    check("…out of range: said too, red", "Of it, the last: 20 to 200000 lines" in text_of(warning)
          and style_of(warning, "20 to 200000") == STYLES["bold red"], text_of(warning))
    click(button(box, "Save"))
    ok = await until(core, lambda: by_testid(box, "options-result").text, 2)
    check("Save: refused, the first error said in the dialog, which stays with what was typed", ok and by_testid(box, "options-result").text == "Of it, the last: 20 to 200000 lines"
          and top(user) is box and field(d, "progress_tail_lines").value == "5", by_testid(box, "options-result").text)
    check("…nothing written", "progress_tail_kib" not in load_config())
    type_in(field(d, "progress_tail_lines"), "600")
    type_in(field(d, "web_shell_minutes"), "abc")
    click(button(box, "Save"))
    await until(core, lambda: by_testid(box, "options-result").text, 2)
    check("a field that is no number: said", by_testid(box, "options-result").text == "Browser shells: 0 to 1440 minutes" and top(user) is box,
          by_testid(box, "options-result").text)
    type_in(field(d, "web_shell_minutes"), "5")
    type_in(field(d, "progress_tail_kib"), "64")
    check("…fixed: the warning goes", not warning.visible)
    async def refuses(values, shown, forget=(), by="", page=None):
      return {"error": "a field has a character that is not text"}
    core.options_save = refuses
    click(button(box, "Save"))
    await until(core, lambda: by_testid(box, "options-result").text, 2)
    check("what the app refuses otherwise: said, the dialog stays", by_testid(box, "options-result").text == "a field has a character that is not text" and top(user) is box)
    async def ending(*args, **kw):
      raise RuntimeError("slurp is ending")
    core.options_save = ending
    click(button(box, "Save"))
    await until(core, lambda: by_testid(box, "options-result").text == "slurp is ending", 2)
    check("slurp ending: said", by_testid(box, "options-result").text == "slurp is ending" and top(user) is box)
    click(button(box, "Cancel"))
  simulate(core, scenario)


def test_save_writes_only_what_was_changed(check, core):
  from test_pages import simulate
  with_categories(core)
  remembered_config()
  update_config(checks_muted=["R05"])
  async def scenario(user, server):
    await opened(user, server, core)
    came_through(user, server, "w1")
    d = await open_dialog(user, core)
    box = top(user)
    # (another view saves meanwhile, while this dialog is open: the relay, a rule, the scrollback)
    shown = await core.options()
    await core.options_save({**shown["values"], "link_relay": "serveo.net", "terminal_scrollback": "500",
                             "checks_muted": ["R05", "S02"]}, shown["values"], by="w2", page="another")
    type_in(field(d, "web_shell_minutes"), "9")
    d.fields["start_page"].set_value("jobs")
    d.rules["R07"].set_value(True)
    d.rules["R05"].set_value(False)
    click(by_testid(box, "options-forget-drive:lab"))
    click(by_testid(box, "options-forget-progress_files"))
    check("Forget: the button says that it is forgotten on Save, and cannot be clicked again", by_testid(box, "options-forget-drive:lab").text == OV.FORGOTTEN
          and not by_testid(box, "options-forget-drive:lab").enabled and by_testid(box, "options-forget-progress_files").text == OV.FORGOTTEN)
    check("…nothing forgotten before Save", "lab" in load_config()["drive_mounts"])
    published = len(options_published(core))
    click(button(box, "Save"))
    ok = await until(core, lambda: not dialogs(user), 2)
    c = load_config()
    check("Save: closed; written what was changed here (the minutes, the start page, R07 muted, R05 again, the forgotten)", ok
          and c.get("web_shell_minutes") == 9 and c.get("start_page") == "jobs" and c.get("drive_mounts") == {"daint": {"path": "/scratch/me", "read_only": True}}
          and c.get("progress_files") == {}, c)
    check("…what the other view saved meanwhile stays (L2.3): its relay, its scrollback, its muted rule; the muted rules as added and taken out here",
          c.get("link_relay") == "serveo.net" and c.get("terminal_scrollback") == 500 and c.get("checks_muted") == ["R07", "S02"], c)
    check("…'options saved' said in this page", OV.SAVED in notes(user), notes(user))
    told = options_published(core)[published:]
    check("…who did it passed: the page's web link and the page (the others are told, this page says its own answer)", len(told) == 1
          and told[0]["by"] == "w1" and told[0]["page"] == user.client.id and told[0]["keys"] == ["checks_muted", "drive_mounts", "progress_files", "start_page", "web_shell_minutes"]
          and not any("web link w1" in n for n in notes(user)), (told, notes(user)))
    check("…the terminal is told", any(n[0] == told[0]["said"] for n in core.xfer.notes), core.xfer.notes)
  simulate(core, scenario)


def test_nothing_changed_cancel_and_esc(check, core):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    await opened(user, server, core)
    d = await open_dialog(user, core)
    published = len(options_published(core))
    click(button(top(user), "Save"))
    ok = await until(core, lambda: not dialogs(user), 2)
    check("Save with nothing changed: closed, 'options saved' (as the terminal), nothing written, nobody told", ok and OV.SAVED in notes(user)
          and len(options_published(core)) == published and "web_shell_minutes" not in load_config(), notes(user))
    d = await open_dialog(user, core)
    type_in(field(d, "terminal_scrollback"), "1")
    d.rules["R07"].set_value(True)
    click(button(top(user), "Cancel"))
    ok = await until(core, lambda: not dialogs(user) and user.client.id not in options.OPEN, 2)
    check("Cancel: closed, nothing written", ok and "terminal_scrollback" not in load_config() and "checks_muted" not in load_config(), load_config())
    d = await open_dialog(user, core)
    check("opened again: what the config has", field(d, "terminal_scrollback").value == "10000" and not d.rules["R07"].value)
    type_in(field(d, "terminal_scrollback"), "2")
    emit(d.dialog, "update:modelValue", False) # (Esc: Quasar's dialog says it is closed)
    ok = await until(core, lambda: not dialogs(user) and user.client.id not in options.OPEN, 2)
    check("Esc: closed, nothing written", ok and "terminal_scrollback" not in load_config(), (dialogs(user), options.OPEN, load_config()))
  simulate(core, scenario)


def test_one_dialog_per_page(check, core, monkeypatch):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    asked = []
    real = core.options
    async def slow():
      asked.append(1)
      await asyncio.sleep(0.2)
      return await real()
    monkeypatch.setattr(core, "options", slow)
    first = asyncio.ensure_future(options.open_options(view))
    await asyncio.sleep(0.05)
    await options.open_options(view) # (a second click before the dialog is there)
    await until(core, lambda: dialogs(user), 2)
    check("a second Options while the first opens: one dialog, the snapshot read once", len(dialogs(user)) == 1 and asked == [1], (len(dialogs(user)), asked))
    click(button(top(user), "Cancel"))
    await first
    async def ending():
      raise RuntimeError("slurp is ending")
    monkeypatch.setattr(core, "options", ending)
    with view.area:
      await options.open_options(view)
    check("slurp ending: said, no dialog", "slurp is ending" in notes(user) and not dialogs(user) and user.client.id not in options.OPEN, notes(user))
  simulate(core, scenario)


def test_own_save_of_muted_rules_checks_the_pages_views(check, core, monkeypatch):
  """The page's own Save of the muted rules: its job views and scripts check again, as the terminal's windows after its
  Save (the app does not tell this page: it said its own answer)"""
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    ran = stand_in_views(view, monkeypatch)
    d = await open_dialog(user, core)
    type_in(field(d, "terminal_scrollback"), "500")
    click(button(top(user), "Save"))
    await until(core, lambda: not dialogs(user), 2)
    check("a Save without the muted rules: no view checks again", ran == [], ran)
    d = await open_dialog(user, core)
    d.rules["R07"].set_value(True)
    click(button(top(user), "Save"))
    ok = await until(core, lambda: len(ran) == 2, 2)
    check("a Save of the muted rules: the page's job view and script check again, once each", ok and sorted(ran) == ["job", "script"], ran)
  simulate(core, scenario)


def test_closed_while_it_saves(check, core, monkeypatch):
  """Esc while Save is written: saved all the same, so the page says so and its views check again"""
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    ran = stand_in_views(view, monkeypatch)
    d = await open_dialog(user, core)
    d.rules["R07"].set_value(True)
    real, hold = core.options_save, asyncio.Event()
    async def held(*args, **kw):
      await hold.wait()
      return await real(*args, **kw)
    monkeypatch.setattr(core, "options_save", held)
    click(button(top(user), "Save"))
    await until(core, lambda: d.saving, 2)
    emit(d.dialog, "update:modelValue", False) # (Esc)
    await until(core, lambda: not dialogs(user), 2)
    hold.set()
    ok = await until(core, lambda: OV.SAVED in notes(user) and len(ran) == 2, 3)
    check("written; the page says 'options saved' and its views check again", ok and load_config().get("checks_muted") == ["R07"]
          and sorted(ran) == ["job", "script"], (notes(user), ran, load_config()))
  simulate(core, scenario)


def stand_in_views(view, monkeypatch):
  """A job view and a script view in the page's tab daint (the classes' own, not built: their checks stood in for) ->
  what checked again ("job", "script")"""
  from slurp.web.job_checks import ChecksSection
  from slurp.web.jobview import JobView
  from slurp.web.scriptview import ScriptView
  ran = []
  job = JobView.__new__(JobView)
  job.checks = ChecksSection.__new__(ChecksSection)
  job.checks.ran = ran
  monkeypatch.setattr(ChecksSection, "run", lambda self, asked=False: self.ran.append("job"))
  script = ScriptView.__new__(ScriptView)
  script.ran = ran
  monkeypatch.setattr(ScriptView, "check", lambda self: self.ran.append("script"))
  with view.area:
    panel = view.show_cluster(11)
  panel.views["job 9001"] = (None, None, job)
  panel.views["script /w/a.sh"] = (None, None, script)
  panel.views["other"] = (None, None, SimpleNamespace(check=lambda: ran.append("other")))
  return ran
