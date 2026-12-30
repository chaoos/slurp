"""slurp writes the tabs it has into config.json, for its next start. Where it started without those of the file (the disk of the home gave no answer
just then, or a comma too many was typed by hand) it does not write over them once they can be read; and a file that it had to set aside as it was
ending is said at the next start"""
import asyncio
import builtins
import errno
import json
import os
import pathlib

import pytest

from slurp import config
from slurp.state import collector, log
from slurp.ui.app import Slurp

TABS = [{"destination": None}, {"destination": "daint", "name": "Alps"}]
GOOD = json.dumps({"tabs": TABS, "active": 1, "theme": "nord", "terminal_scrollback": 5000}, indent=2, sort_keys=True)
BROKEN = GOOD.replace("5000,", "5000,,")
SAID = "cannot read config.json: …; it is kept beside it as config.json.unreadable, slurp goes on with new settings"


@pytest.fixture
def path():
  path = pathlib.Path(config.config_path())
  path.parent.mkdir(parents=True)
  return path


def tabs(app):
  return [c.destination for c in app.clusters]


def kept(path):
  return json.loads(path.read_text())


def test_no_answer_as_slurp_starts(check, path, monkeypatch):
  path.write_text(GOOD)
  def fails(name, *args, **how):
    if str(name) == str(path):
      raise OSError(errno.ESTALE, os.strerror(errno.ESTALE), str(name))
    return builtins.open(name, *args, **how)
  with monkeypatch.context() as m:
    m.setattr(config, "open", fails, raising=False)
    app = Slurp() # (not run)
    check("(no tabs but the first)", tabs(app) == [None], tabs(app))
    app.save_tabs()
  check("(nothing written meanwhile)", path.read_text() == GOOD, path.read_text())
  app.save_tabs()
  config.update_config(theme="dracula")
  check("it answers again: the tabs stay, a setting is kept", (kept(path)["tabs"], kept(path)["active"], kept(path)["theme"]) == (TABS, 1, "dracula"), kept(path))
  app = Slurp()
  check("the next start has them", tabs(app) == [None, "daint"], tabs(app))
  del app.clusters[0]
  app.save_tabs()
  check("(and writes what one changes)", [t["destination"] for t in kept(path)["tabs"]] == ["daint"], kept(path))


def test_repaired_while_slurp_runs(check, path, monkeypatch):
  path.write_text(BROKEN)
  app = Slurp()
  check("(it cannot be read)", path.with_name("config.json.unreadable").read_text() == BROKEN and tabs(app) == [None], tabs(app))
  app.save_tabs()
  check("(new settings, with the tabs of this run)", [t["destination"] for t in kept(path)["tabs"]] == [None] and "theme" not in kept(path), kept(path))
  app.clusters.append(app.clusters[0])
  with monkeypatch.context() as m:
    m.setattr(config.json, "dump", lambda *_, **__: os.stat(path / "nothing")) # (an OSError: the disk is full)
    app.save_tabs()
  check("(one not written)", [t["destination"] for t in kept(path)["tabs"]] == [None], kept(path))
  app.save_tabs()
  check("(it is with the next)", [t["destination"] for t in kept(path)["tabs"]] == [None, None], kept(path))
  path.with_name("config.json.unreadable").rename(path)
  path.write_text(GOOD)
  app.save_tabs() # (as at its end)
  check("the tabs in it stay", kept(path) == json.loads(GOOD), kept(path))


def test_the_first_start_beside_another(check, path):
  """(there are none in it to be kept) The last to save them wins, as at any other start"""
  app, other = Slurp(), Slurp()
  app.save_tabs()
  other.clusters.append(other.clusters[0])
  other.save_tabs()
  app.clusters.extend(app.clusters * 2)
  app.save_tabs()
  check("what the first one has is kept", [t["destination"] for t in kept(path)["tabs"]] == [None] * 3, kept(path))


def test_new_settings_beside_another(check, path):
  """(a file had to be set aside) So it is there too: the tabs of the other one are none that somebody has repaired"""
  path.write_text(BROKEN)
  app = Slurp()
  app.save_tabs()
  other = Slurp()
  other.clusters.append(other.clusters[0])
  other.save_tabs()
  check("(the other one's)", [t["destination"] for t in kept(path)["tabs"]] == [None] * 2, kept(path))
  app.clusters.extend(app.clusters * 2)
  app.save_tabs()
  check("what the first one has is kept", [t["destination"] for t in kept(path)["tabs"]] == [None] * 3, kept(path))


@pytest.mark.parametrize("broken", [False, True])
def test_the_other_one_saves_first(check, path, broken):
  """(it was quit, say, before this one had a tab to save) So those in it are the other one's, and none that were there before"""
  if broken:
    path.write_text(BROKEN)
  app, other = Slurp(), Slurp()
  other.save_tabs()
  app.clusters.extend(app.clusters * 2)
  app.save_tabs()
  check("what the first one has is kept", [t["destination"] for t in kept(path)["tabs"]] == [None] * 3, kept(path))


@pytest.mark.parametrize("folder", ["not there", "empty"])
def test_the_home_is_not_there_yet(check, path, folder):
  """(its disk is mounted later) No file is seen then, as in a first start"""
  home, disk = path.parent, path.parent.with_name("disk")
  home.rmdir()
  if folder == "not there":
    home.symlink_to(disk) # (into nothing: nor can one be made in it)
  else:
    home.mkdir()
  app = Slurp()
  app.save_tabs()
  check("(its own, if one can be made)", path.exists() == (folder == "empty"), list(home.parent.iterdir()))
  if folder == "empty":
    home.rename(home.with_name("under it"))
    home.symlink_to(disk)
  disk.mkdir()
  path.write_text(GOOD)
  app.save_tabs()
  config.update_config(theme="dracula")
  check("the tabs stay, a setting is kept", (kept(path)["tabs"], kept(path)["active"], kept(path)["theme"]) == (TABS, 1, "dracula"), kept(path))


def test_the_home_is_mounted_later_each_day(check, path):
  """(over a folder that slurp can write in) What it finds in there the next time are no tabs, only that it was started"""
  home, disk, under = path.parent, path.parent.with_name("disk"), path.parent.with_name("under it")
  home.rename(under)
  disk.mkdir()
  (disk / path.name).write_text(GOOD)
  for day in (1, 2, 3):
    home.symlink_to(under)
    app = Slurp()
    home.unlink()
    home.symlink_to(disk)
    app.save_tabs()
    check(f"day {day}: the tabs stay", kept(path)["tabs"] == TABS, kept(path))
    home.unlink()


def test_broken_while_slurp_runs(check, path, caplog):
  path.write_text(GOOD)
  app = Slurp()
  path.write_text(BROKEN)
  app.save_tabs() # (as at its end, where nobody sees what it says)
  said = [m for m in caplog.messages if m.startswith(f"cannot read {path}: ")]
  check("(set aside)", len(said) == 1 and said[0].endswith("; it is kept beside it as config.json.unreadable, slurp goes on with new settings"), caplog.messages)
  caplog.clear()
  Slurp()
  check("said at the next start", caplog.messages.count(said[0]) == 1, caplog.messages)
  caplog.clear()
  Slurp()
  check("and not again", not caplog.messages and "unreadable" not in kept(path), (caplog.messages, kept(path)))


def test_seen_at_the_start(check, path, monkeypatch):
  """What slurp says as it starts is on the screen then (it was once a job list was loaded: not in a cluster's tab that is not connected yet)"""
  monkeypatch.setattr(collector, "messages", [])
  monkeypatch.setattr(log, "handlers", [collector])
  path.write_text(json.dumps({"tabs": TABS[1:], "unreadable": SAID}))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await pilot.pause(0.5)
      return [str(n.message) for n in app._notifications]
  said = asyncio.run(main())
  check("the file that the last run set aside", said.count(SAID) == 1, said)
