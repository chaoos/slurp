"""The app's side of a job's actions in the web UI (ui/webcore_actions.py): a browser's change of a tab's categories
(a job's notes, jobs put in a category) is made as the TUI makes it (change_categories, on Textual's loop: on the
cluster in the app's worker; kept here while the cluster cannot be reached); what it says goes to that browser, with
whether it was made; every view of the tab gets the change."""
import asyncio
import json
import os

from clusterkit import Cluster
from textual.app import App

from slurp import joblist
from slurp.cluster import categories as cat
from slurp.state import ClusterSession
from slurp.ui import app as slurp_app
from slurp.ui.webui import WebCore


class Slurp(App):
  """The app, as a browser's change needs it: its tabs (the one it shows), its job list, what it tells the web UI"""
  write_pending_categories = slurp_app.Slurp.write_pending_categories

  def __init__(self, clusters):
    super().__init__()
    self.clusters, self.cluster = clusters, clusters[0]
    self.main = object() # (its job list is there)
    self.published, self.told, self.drawn = [], [], 0

  def offline(self, cluster):
    return joblist.offline(cluster)

  def jobs_changed(self, cluster):
    self.published.append(cluster.name)

  def notice(self, cluster, message, **how):
    self.told.append(message)

  def populate(self):
    self.drawn += 1


def read(path):
  with open(path) as f:
    return f.read()


def test_a_browsers_change_of_the_categories(check, tmp_path):
  here = ClusterSession("Local") # (this machine: its categories in $XDG_CONFIG_HOME, the test's own)
  here.slurm_cluster, here.categories = "lab", cat.Store("lab")
  down = ClusterSession("down", "down.invalid") # (an SSH tab that cannot be reached, its categories kept from before)
  down.slurm_cluster, down.categories = "far", cat.Store("far")
  never = ClusterSession("never", "never.invalid") # (…and one whose categories were never read)
  path = os.path.join(os.environ["XDG_CONFIG_HOME"], "slurp", "categories.json")
  async def run():
    app = Slurp([here, down, never])
    async with app.run_test():
      core = WebCore(app)
      core.loop = asyncio.get_running_loop() # (Textual's: here the test's, NiceGUI's too)
      answer = await core.change_categories(here.uid, ["job_note", "9001", "## Run 1\n"], "writing notes")
      kept = json.loads(read(path))["clusters"]["lab"]["job_notes"] if os.path.exists(path) else None
      check("a job's notes: written to the categories' file (the app's worker), made, nothing to say",
            answer == {"done": True, "result": "9001", "notices": []} and kept == {"9001": "## Run 1"}
            and here.categories.job_notes_of("9001") == "## Run 1", (answer, kept))
      check("…every view of the tab told (the browsers' job lists and views); the TUI's job list, which shows it, drawn again",
            app.published == ["Local"] and app.drawn == 1, (app.published, app.drawn))
      answer = await core.change_categories(down.uid, ["assign", ["9001"], "offline/test", {"9001": "run01"}], "categorizing jobs")
      check("the cluster cannot be reached: made here, kept for its next load; said to the browser that asked (with the TUI's title)",
            answer["done"] and down.categories.category_of("9001") == "offline/test"
            and down.pending_categories == [["assign", ["9001"], "offline/test", {"9001": "run01"}]]
            and answer["notices"] == [("the cluster cannot be reached: the change is kept on the machine slurp runs on and written to the cluster with the next load",
                                       "warning", "down", 8)], answer)
      check("…its views told; the TUI's list (another tab's) not drawn", app.published[-1] == "down" and app.drawn == 1, (app.published, app.drawn))
      down.connection = Cluster(tmp_path / "far", "down.invalid")
      answer = await core.change_categories(down.uid, ["assign", ["9001"], "offline/newer", {}], "categorizing jobs")
      far = json.loads(read(tmp_path / "far" / ".config" / "slurp" / "categories.json"))["clusters"]["far"]
      check("it is back: the change that was kept is written before the newer one, and every view is told of it", answer["done"] and not answer["notices"]
            and far["categories"] == ["offline", "offline/newer", "offline/test"] and far["jobs"]["9001"]["category"] == "offline/newer"
            and not down.pending_categories and [t.partition(":")[0] for t in app.told] == ["1 change to the categories made while the cluster could not be reached"],
            (answer, far, app.told))
      answer = await core.change_categories(never.uid, ["assign", ["9001"], "x", {}], "categorizing jobs")
      check("…and none of its categories kept: not made, said", not answer["done"]
            and answer["notices"] == [("the cluster cannot be reached, and no categories of it are kept on the machine slurp runs on yet", "error", "", None)], answer)
      answer = await core.change_categories(here.uid, ["assign", ["9001"], "  ", {}], "categorizing jobs")
      check("a change the categories refuse: not made, its error said to the browser (titled with the tab, as the TUI's)",
            not answer["done"] and answer["notices"] == [("categorizing jobs failed: give the category a name (a/b: b in the category a)",
                                                          "error", "Local", 10)], answer)
      with open(path, "w") as f:
        f.write("{broken")
      answer = await core.change_categories(here.uid, ["job_note", "9001", "## Run 2\n"], "writing notes")
      check("a file that is not valid JSON: never overwritten, said", not answer["done"] and "is not valid JSON" in answer["notices"][0][0]
            and read(path) == "{broken", answer)
      answer = await core.change_categories(12345678, ["job_note", "9001", "x"], "writing notes")
      check("a tab closed meanwhile: nothing", answer == {"done": False, "result": None, "notices": []}, answer)
  asyncio.run(run())
