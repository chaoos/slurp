"""A new SSH connection from a site, with the user filled in BEFORE the site is chosen: the site's jump host and its
command before the login are filled in with that user, and follow the user when it is changed afterwards (they stayed
with the first user: the form did not know which user it had filled them in with)"""
import asyncio
import os

from slurp.ui.app import Slurp
from slurp.ui.screens.dialogs import AddClusterScreen


async def started(pilot, app):
  for _ in range(100):
    if app.main is not None:
      return
    await pilot.pause(0.05)


def test_the_user_typed_before_the_site(check, monkeypatch, tmp_path):
  monkeypatch.setenv("HOME", str(tmp_path / "home"))
  rules = os.path.join(os.environ["XDG_CONFIG_HOME"], "slurp", "rules")
  os.makedirs(rules, exist_ok=True)
  with open(os.path.join(rules, "gate.toml"), "w") as f:
    f.write('name = "Gate site"\nmatch = ["gate*"]\n[login]\nrequired = ["user"]\njump = "{user}@gate.example"\npre_login = "sign.sh -u {user}"\n'
            '[[clusters]]\nname = "gate1"\nhost = "login.gate.example"\n[[clusters]]\nname = "gate2"\nhost = "login2.gate.example"\n')
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 50)) as pilot:
      await started(pilot, app)
      app.push_screen(AddClusterScreen()); await pilot.pause(0.4)
      dlg = app.screen
      user, jump, pre = dlg.query_one("#ssh-user"), dlg.query_one("#ssh-jump"), dlg.query_one("#ssh-pre-login")
      user.value = "bob"; await pilot.pause(0.2)
      dlg.site_chosen("gate/gate1"); await pilot.pause(0.3)
      check("the user was there first: the site's jump host and command are filled in with it", jump.value == "bob@gate.example" and pre.value == "sign.sh -u bob",
            (jump.value, pre.value))
      user.value = "alice"; await pilot.pause(0.2)
      check("…the user changed: they follow (they stayed with the first user)", jump.value == "alice@gate.example" and pre.value == "sign.sh -u alice",
            (jump.value, pre.value))
      dlg.site_chosen("gate/gate2"); await pilot.pause(0.3)
      user.value = "carol"; await pilot.pause(0.2)
      check("…another cluster of the site chosen, then the user changed again: they follow", jump.value == "carol@gate.example" and pre.value == "sign.sh -u carol"
            and dlg.query_one("#ssh-host").value == "login2.gate.example", (jump.value, pre.value))
      jump.value = "carol@other.example"; await pilot.pause(0.1)
      user.value = "dave"; await pilot.pause(0.2)
      check("…not what you changed yourself", jump.value == "carol@other.example" and pre.value == "sign.sh -u dave", (jump.value, pre.value))
  asyncio.run(main())
