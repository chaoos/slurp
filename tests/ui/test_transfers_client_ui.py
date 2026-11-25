"""The cluster that runs a transfer's mover, as the Transfers tab names it: rclone on the cluster runs on the end that
is a tab, also when that is the destination (the source an S3 endpoint: no tab): If slurp closes names it, the pause
question of its transfer job names it, Its job opens in its tab"""
import asyncio

from slurp.transfer import endpoints as E, model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.dialogs import ConfirmScreen
from slurp.ui.screens.transfers import TransferScreen


async def until(pilot, cond, seconds=10):
  for _ in range(int(seconds / 0.1)):
    if cond():
      return True
    await pilot.pause(0.1)
  return cond()


def down(app, runs_on, **run):
  """A transfer from an S3 endpoint into this machine's tab, rclone on the tab's cluster, its run under way"""
  app.transfers.endpoint_store.add(E.EndpointDef("s1", "bucket", "s3", {"bucket": "b"}, ["access_key", "secret_key"]))
  ref = M.tab_ref(app.clusters[0])
  t = M.Transfer(M.new_id(), f"down {runs_on}", {"endpoint": "s1", "name": "bucket", "paths": ["/runs"]},
                 {"endpoint": "local", "name": "Local", "tab": ref, "path": "/tmp/in"}, route="rclone-cluster", runs_on=runs_on)
  t.state, t.run = "queued" if runs_on == "job" else "running", {"kind": runs_on, "started": 1.0, "route": t.route, **run}
  app.transfers.add(t)
  return t


def test_the_tab_is_the_destination(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      here = app.clusters[0]
      t = down(app, "job", job="4242")
      check("the manager: its client is the tab", app.transfers.client_cluster(t) is here, app.transfers.client_cluster(t))
      app.open_transfer(t); await pilot.pause(0.8)
      s = app.screen
      closes = str(s.query_one("#xd-closes").render())
      check("If slurp closes: the cluster it runs on", isinstance(s, TransferScreen) and f"as a Slurm job on {here.name}:" in closes, closes)
      await pilot.press("p")
      check("Pause of its job: asked", await until(pilot, lambda: isinstance(app.screen, ConfirmScreen)))
      asked = app.screen.dialog_message
      check("…naming the cluster of the job", f"cancels Slurm job 4242 on {here.name}." in asked, asked)
      await pilot.press("escape"); await pilot.pause(0.3)
      said = []
      app.notify = lambda message, **kw: said.append(message)
      opened, was = [], (here.loaded, here.jobs, app.activate_cluster)
      app.open_job_subtab = lambda job: opened.append(job)
      app.activate_cluster = lambda index, connect=True: opened.append(app.clusters[index].name) # (its job list: not drawn here)
      here.loaded, here.jobs = True, {"4242": "the job"}
      try:
        app.open_transfer_job(t)
      finally:
        here.loaded, here.jobs, app.activate_cluster = was
      check("Its job: in the tab of that cluster", opened == [here.name, "the job"] and not said, (opened, said))
      app.show_transfers(); await pilot.pause(0.3)
      d = down(app, "detached", host="login02")
      app.open_transfer(d); await pilot.pause(0.8)
      closes = str(app.screen.query_one("#xd-closes").render())
      check("detached: the cluster and its login node", f"It runs on {here.name} (login02), detached from slurp" in closes, closes)
      await pilot.press("q")
  asyncio.run(main())


def test_the_other_routes(check):
  """rsync's routes as before: the source's cluster runs it, a pull: the destination's"""
  import types
  from slurp.transfer.manager import Manager
  alps, jedi = (types.SimpleNamespace(name=n, destination=n, connection=None, ssh=None, pre_login="") for n in ("alps", "jedi"))
  m = Manager(types.SimpleNamespace(clusters=[alps, jedi]))
  def transfer(route, source, dest):
    return M.Transfer(M.new_id(), route, source, dest, route=route)
  tab = lambda c, **more: {"endpoint": f"tab:{c.name}", "tab": M.tab_ref(c), **more}
  check("a push: the source", m.client_cluster(transfer("direct-push", tab(alps, paths=["/a"]), tab(jedi, path="/b"))) is alps)
  check("a pull: the destination", m.client_cluster(transfer("direct-pull", tab(alps, paths=["/a"]), tab(jedi, path="/b"))) is jedi)
  check("the relay: the source", m.client_cluster(transfer("relay", tab(alps, paths=["/a"]), tab(jedi, path="/b"))) is alps)
  check("rclone on the cluster, the tab the source", m.client_cluster(transfer("rclone-cluster", tab(alps, paths=["/a"]), {"endpoint": "s1", "path": "/b"})) is alps)
  check("…the destination", m.client_cluster(transfer("rclone-cluster", {"endpoint": "s1", "paths": ["/a"]}, tab(jedi, path="/b"))) is jedi)
  gone = {"endpoint": "tab:eiger", "tab": {"destination": "eiger", "name": "eiger"}, "path": "/b"}
  check("its tab closed: none", m.client_cluster(transfer("rclone-cluster", {"endpoint": "s1", "paths": ["/a"]}, gone)) is None)
