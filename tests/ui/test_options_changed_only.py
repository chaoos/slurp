"""Options' Save writes only what was changed in that dialog (decision L2.3 of M5): what another view saved while it
was open stays (a rule muted with Mute … everywhere, a drive remembered, another setting), the muted rules as the ones
added and taken out, a forgotten drive taken out of the drives as they are then"""
import asyncio

from slurp import findings
from slurp.config import load_config, update_config
from slurp.ui.app import Slurp
from slurp.ui.screens.options import OptionsScreen


async def until(pilot, cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def test_save_writes_only_what_was_changed(check):
  async def main():
    update_config(checks_muted=["R07"], drive_mounts={"a": {"path": "/x"}, "b": {"path": "/y"}}, progress_tail_kib=128)
    app = Slurp()
    async with app.run_test(size=(140, 50)) as pilot:
      await until(pilot, lambda: app.main is not None)
      app.action_options() # (as F3: its answer is said)
      await until(pilot, lambda: isinstance(app.screen, OptionsScreen) and app.screen.query("#op-web-shell"))
      op = app.screen
      # (meanwhile, elsewhere: a rule muted, a drive remembered, the scrollback and the relay saved)
      findings.mute_rule("S07")
      update_config(drive_mounts={**load_config()["drive_mounts"], "c": {"path": "/z"}}, terminal_scrollback=50, link_relay="serveo.net")
      op.query_one("#op-web-shell").value = "7"
      op.query_one("#op-muted").select("R08")
      op.query_one("#op-muted").deselect("R07")
      for b in op.query(".op-forget"):
        if b.name == "drive:a":
          b.press()
      await pilot.pause(0.2)
      await pilot.click("#op-save")
      ok = await until(pilot, lambda: not isinstance(app.screen, OptionsScreen))
      cfg = load_config()
      check("what was changed in the dialog is written", ok and cfg.get("web_shell_minutes") == 7, cfg)
      check("what another view saved meanwhile stays (the scrollback, the relay)", cfg.get("terminal_scrollback") == 50 and cfg.get("link_relay") == "serveo.net", cfg)
      check("the muted rules: the one muted elsewhere stays, the one added is in, the one taken out is out", cfg.get("checks_muted") == ["R08", "S07"], cfg.get("checks_muted"))
      check("a forgotten drive goes, the one remembered meanwhile stays", sorted(cfg.get("drive_mounts")) == ["b", "c"], cfg.get("drive_mounts"))
      check("what was not touched is not written (the theme, the progress settings as they were)", "theme" not in cfg and cfg.get("progress_tail_kib") == 128, cfg)
      check("the notice: saved, no word of the icons (not changed)", await until(pilot, lambda: any(n.message == "options saved" for n in app._notifications), 3),
            [n.message for n in app._notifications])
  asyncio.run(main())


def test_a_muted_rule_no_dialog_lists_stays(check):
  """A muted id that is no rule of this slurp (a newer slurp's, a hand edit): the dialogs list only the rules there are,
  so it is not taken out, and Save of another field writes no muted rules"""
  from slurp import optionsview as OV
  shown = OV.values_of({"checks_muted": ["R07", "X99"]})
  values = {**shown, "web_shell_minutes": "9", "checks_muted": ["R07"]} # (as a dialog reads it back: X99 has no box)
  changes, errors, _ = OV.validate(values, shown)
  check("validate: only the field changed", changes == {"web_shell_minutes": 9} and not errors, changes)
  changes, _, _ = OV.validate({**shown, "checks_muted": []}, shown)
  check("a listed rule taken out: written without the unknown one going", changes == {"checks_muted": ["X99"]}, changes)

  async def main():
    update_config(checks_muted=["R07", "X99"])
    app = Slurp()
    published = []
    async with app.run_test(size=(140, 50)) as pilot:
      await until(pilot, lambda: app.main is not None)
      app.webui.publish = lambda tab, topic, data: published.append((topic, data))
      app.action_options()
      await until(pilot, lambda: isinstance(app.screen, OptionsScreen) and app.screen.query("#op-web-shell"))
      app.screen.query_one("#op-web-shell").value = "9"
      await pilot.pause(0.2)
      await pilot.click("#op-save")
      ok = await until(pilot, lambda: not isinstance(app.screen, OptionsScreen))
      cfg = load_config()
      check("the terminal's Save of the shells' minutes: written, the unknown muted id kept",
            ok and cfg.get("web_shell_minutes") == 9 and cfg.get("checks_muted") == ["R07", "X99"], cfg)
      check("the browsers are told of the minutes only", [d["keys"] for t, d in published if t == "options"] == [["web_shell_minutes"]], published)
  asyncio.run(main())
