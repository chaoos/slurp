"""Edit… of a transfer whose tab is closed, in the terminal's wizard: Save keeps how the transfer names that tab (its
destination, its name, its SSH settings, the command before its login), so that Open its tab opens it again as it was"""
import asyncio

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferWizard

SSH = {"host": "jedi.example.org", "user": "me", "port": 2222}


def test_save_keeps_the_closed_tab(check, tmp_path):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      here = M.tab_ref(app.clusters[0])
      closed = {"destination": "jedi", "name": "jedi", "ssh": dict(SSH), "pre_login": "kinit me"}
      t = M.Transfer(M.new_id(), "to jedi", {"endpoint": "local", "tab": here, "paths": [str(tmp_path)]},
                     {"endpoint": "tab:jedi", "name": "jedi", "tab": dict(closed), "path": "/scratch/in"}, route="relay", runs_on="slurp",
                     plan={"done": True, "steps": {}, "routes": {"relay": {"ok": True}}, "recommended": "relay"})
      app.transfers.add(t)
      results = []
      app.push_screen(TransferWizard(app, editing=t), results.append); await pilot.pause(0.8)
      wizard = app.screen
      check("the wizard, editing; its destination a tab that is not open", isinstance(wizard, TransferWizard) and wizard.side("dst") is not None
            and wizard.side("dst").state == "tab not open", getattr(wizard.side("dst"), "state", None))
      draft = wizard.draft()
      check("its draft names the closed tab as the transfer did", draft.dest.get("tab") == closed and draft.dest["path"] == "/scratch/in", draft.dest)
      built = wizard.build()
      check("…and so does what Save stores", built.dest.get("tab") == closed and built.source.get("tab") == here, (built.source, built.dest))
      wizard.dismiss({"transfer": built, "saved": True}); await pilot.pause(0.3)
      app.wizard_done(results[-1], t); await pilot.pause(0.5)
      opened = []
      app.add_cluster = lambda destination, activate=True: opened.append(destination)
      app.screen.connect_end(app.transfers.get(t.id), "dst")
      check("saved; Open its tab opens it with its SSH settings and the command before its login", app.transfers.get(t.id).dest.get("tab") == closed
            and opened == [{"ssh": SSH, "pre_login": "kinit me", "pre_login_fallback": False}], (app.transfers.get(t.id).dest, opened))
      # one stored without its tab's reference (saved by a slurp that dropped it): by its destination
      app.transfers.get(t.id).dest.pop("tab")
      opened.clear()
      app.screen.connect_end(app.transfers.get(t.id), "dst")
      check("an end that lost its tab's reference: Open its tab opens its destination (not this machine)",
            opened == [{"destination": "jedi", "pre_login": "", "pre_login_fallback": False}], opened)
      await pilot.press("q")
  asyncio.run(main())
