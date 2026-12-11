"""A new SSH connection whose destination, host, user or jump host starts with -: refused, by Add and by Test (ssh
would read it as an option of its own: -oProxyCommand=… runs a command on the machine slurp runs on)"""
import asyncio

from test_web_core_tabs import ssh_reads_home

from slurp.ui.app import Slurp
from slurp.ui.screens.dialogs import AddClusterScreen


def test_a_dash_first_is_refused(check, monkeypatch, tmp_path):
  home = tmp_path / "home"
  (home / ".ssh").mkdir(parents=True)
  (home / ".ssh" / "config").write_text("")
  monkeypatch.setenv("HOME", str(home))
  ssh_reads_home(home, monkeypatch) # (the form's ssh -G: the test's config, not the user's)
  monkeypatch.setattr(Slurp, "activate_cluster", lambda app, index, **kw: setattr(app, "cluster_index", index)) # (no login in the test)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      for _ in range(100):
        if app.main is not None:
          break
        await pilot.pause(0.05)
      got = []
      app.push_screen(AddClusterScreen(), got.append); await pilot.pause(0.4)
      dlg = app.screen
      said = lambda: [str(n.message) for n in app._notifications]
      dlg.query_one("#cluster-destination").value = "-oProxyCommand=touch /tmp/x"
      dlg.query_one("#cluster-confirm").press(); await pilot.pause(0.3)
      text = "the SSH destination starts with -: '-oProxyCommand=touch /tmp/x' (ssh would read it as an option)"
      check("a destination that starts with -: Add refuses it, the dialog stays", app.screen is dlg and not got and text in said(), said())
      app.clear_notifications()
      dlg.query_one("#cluster-check-button").press(); await pilot.pause(0.3)
      check("…Test too: no check", app.screen is dlg and text in said(), (app.screen, said()))
      dlg.query_one("#cluster-destination").value = ""
      dlg.query_one("#ssh-host").value = "-oProxyCommand=touch${IFS}/tmp/x"
      dlg.query_one("#cluster-confirm").press(); await pilot.pause(0.3)
      check("the host of the full settings: refused", app.screen is dlg and not got
            and "the host starts with -: '-oProxyCommand=touch${IFS}/tmp/x' (ssh would read it as an option)" in said(), said())
      dlg.query_one("#ssh-host").value = "daint.example"
      dlg.query_one("#ssh-jump").value = "-oProxyCommand=x"
      dlg.query_one("#cluster-confirm").press(); await pilot.pause(0.3)
      check("…the jump host: refused", app.screen is dlg and not got and any(s.startswith("the jump starts with -") for s in said()), said())
      dlg.query_one("#ssh-jump").value = "me@ela-x"
      dlg.query_one("#cluster-confirm").press(); await pilot.pause(0.3)
      check("…a - inside is fine: added", got and got[0]["ssh"]["jump"] == "me@ela-x", got)
  asyncio.run(main())
