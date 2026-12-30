"""A config.json that cannot be read, as after a comma too many typed by hand: the first change of slurp (it notes its start in it) put a file
with nothing but that in its place, so the tabs and all settings were gone within a second. It is kept beside the new one"""
import builtins
import errno
import json
import os

import pytest

from slurp import config

TABS = [{"destination": None}, {"destination": "daint"}]
BROKEN = json.dumps({"tabs": TABS, "theme": "nord"}, indent=2).replace('"nord"', '"nord",')


@pytest.fixture
def folder(tmp_path, monkeypatch):
  monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
  (tmp_path / "slurp").mkdir()
  return tmp_path / "slurp"


def names(folder):
  return sorted(p.name for p in folder.iterdir())


def test_a_comma_too_many(check, folder, caplog):
  path = folder / "config.json"
  path.write_text(BROKEN)
  check("(no settings, said)", config.load_config() == {} and caplog.messages[-1].startswith(f"cannot read {path}: "), caplog.messages)
  config.update_config(session={"pid": 1, "clean": False}) # (as the app at its start)
  kept = folder / "config.json.unreadable"
  check("the file is kept beside the new one", names(folder) == ["config.json", "config.json.unreadable"] and kept.read_text() == BROKEN, names(folder))
  check("said, with its name", caplog.messages[-1].endswith("; it is kept beside it as config.json.unreadable, slurp goes on with new settings"), caplog.messages)
  first = {"session": {"pid": 1, "clean": False}, "unreadable": caplog.messages[-1]} # (the latter for the next start)
  said = len(caplog.messages)
  config.update_config(theme="dracula")
  check("the settings are kept from now on", config.load_config() == first | {"theme": "dracula"} and len(caplog.messages) == said,
        (config.load_config(), caplog.messages[said:]))
  path.write_text("[]")
  config.update_config(theme="nord")
  check("another one that is no settings: neither takes the place of the first", names(folder)[1:] == ["config.json.unreadable", "config.json.unreadable-2"]
        and kept.read_text() == BROKEN and (folder / "config.json.unreadable-2").read_text() == "[]" and config.load_config() == {"theme": "nord", "unreadable": caplog.messages[-1]}, names(folder))
  path.write_text(BROKEN.replace('"nord",', '"nord"'))
  config.update_config(theme="dracula")
  check("(repaired: it is used)", config.load_config() == {"tabs": TABS, "theme": "dracula"}, config.load_config())


def test_an_empty_file(check, folder, caplog):
  """(as an editor leaves it on a full disk) No other: it is said why the tabs are gone"""
  (folder / "config.json").write_text("")
  config.update_config(theme="nord")
  check("a new one, said", names(folder) == ["config.json", "config.json.unreadable"] and config.load_config() == {"theme": "nord", "unreadable": caplog.messages[-1]}
        and caplog.messages[-1].startswith(f"cannot read {folder / 'config.json'}: Expecting value"), (names(folder), caplog.messages))


def test_a_disk_that_gives_no_answer(check, folder, caplog, monkeypatch):
  """(a home on a network's disk) The file may be all right: it stays, and nothing is written"""
  path = folder / "config.json"
  path.write_text(BROKEN.replace('"nord",', '"nord"'))
  def fails(name, *args, **how):
    if str(name) == str(path):
      raise OSError(errno.ESTALE, os.strerror(errno.ESTALE), str(name))
    return builtins.open(name, *args, **how)
  with monkeypatch.context() as m:
    m.setattr(config, "open", fails, raising=False)
    config.update_config(theme="dracula")
  check("said", caplog.messages == [f"cannot write {path}: [Errno {errno.ESTALE}] {os.strerror(errno.ESTALE)}: '{path}'"], caplog.messages)
  check("it is as it was", names(folder) == ["config.json"] and config.load_config() == {"tabs": TABS, "theme": "nord"}, (names(folder), path.read_text()))
