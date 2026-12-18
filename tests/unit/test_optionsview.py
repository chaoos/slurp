"""optionsview: what Options shows of the config, what it checks and says, what Save writes (only what was changed in
the dialog: decision L2.3 of M5), the kinds of the fields (decision R2: slurp's work, the terminal's look)"""
from slurp import optionsview as OV
from slurp.config import load_config, update_config


def test_values_shown():
  v = OV.values_of({}, ["nord", "textual-dark"], "textual-dark")
  check = {"theme": "textual-dark", "theme_web": "", "icons": "", "web_theme": "", "start_page": "", "terminal_scrollback": "10000", "web_shell_minutes": "5",
           "progress_tail_kib": "64", "progress_tail_lines": "600", "progress_pace_points": "6", "copy": "", "copy_web": "",
           "link_relay": "ssh-j.com", "checks_muted": []}
  assert v == check
  v = OV.values_of({"theme": "nord", "theme_web": "gone", "icons": "symbols", "start_page": "jobs", "terminal_scrollback": 0,
                    "web_shell_minutes": 0, "progress_tail_kib": "x", "checks_muted": ["S07", "R07", "R07"], "link_relay": "direct"},
                   ["nord"], "textual-dark")
  assert (v["theme"], v["theme_web"], v["icons"], v["start_page"], v["terminal_scrollback"], v["web_shell_minutes"], v["progress_tail_kib"],
          v["checks_muted"], v["link_relay"]) == ("nord", "", "symbols", "jobs", "0", "0", "64", ["R07", "S07"], "direct")


def test_kinds():
  assert set(OV.LOOK) == {"theme", "theme_web", "icons", "copy", "copy_web"}
  assert set(OV.WORK) | set(OV.LOOK) == set(OV.values_of({}))
  assert not set(OV.WORK) & set(OV.LOOK)
  assert OV.look_changed({"theme": "x", "link_relay": None}) == ["theme"]
  assert OV.look_text("icons", "symbols") == "Unicode symbols (uneven in most fonts)" and OV.look_text("theme_web", "") == "as in the terminal"


def test_validate():
  shown = OV.values_of({}, ["nord"], "nord")
  changes, errors, warnings = OV.validate(shown)
  assert not errors and not warnings and changes["web_shell_minutes"] is None and changes["progress_tail_kib"] is None
  assert changes["theme"] == "nord" and changes["link_relay"] == "ssh-j.com" and changes["checks_muted"] == []
  changes, errors, _ = OV.validate({**shown, "terminal_scrollback": "x", "web_shell_minutes": "99999", "progress_tail_lines": "5"})
  assert changes == {} and errors == ["the scrollback is a number of lines", "Browser shells: 0 to 1440 minutes", "Of it, the last: 20 to 200000 lines"]
  changes, errors, warnings = OV.validate({**shown, "progress_tail_kib": "4096", "terminal_scrollback": "", "link_relay": "  "})
  assert not errors and changes["progress_tail_kib"] == 4096 and changes["terminal_scrollback"] == 0 and changes["link_relay"] is None
  assert warnings == [("End of a file read: 4096 KiB is a lot: the job list and the job window get slower (above 1024 noticeably, with "
                       "many running jobs and over SSH)", "bold yellow")]
  assert OV.progress_warning({**shown, "progress_tail_kib": "1", "progress_pace_points": "60"}) == [
    ("End of a file read: 4 to 65536 KiB", "bold red"), ("\n", ""), ("Current pace over: over 60 values the current pace follows changes slowly", "yellow")]


def test_only_what_was_changed():
  """L2.3: against what the dialog showed, only what differs is written"""
  shown = OV.values_of({"web_shell_minutes": 0}, ["nord"], "nord")
  changes, errors, _ = OV.validate({**shown, "web_shell_minutes": "5", "link_relay": "serveo.net", "checks_muted": ["R07"]}, shown)
  assert not errors and changes == {"web_shell_minutes": None, "link_relay": "serveo.net", "checks_muted": ["R07"]}
  assert OV.validate(dict(shown), shown)[0] == {}
  # (a value as typed differently but the same: not a change)
  assert OV.validate({**shown, "progress_tail_kib": "064", "link_relay": " ssh-j.com "}, shown)[0] == {}


def test_save_on_the_config_as_it_is_now():
  update_config(checks_muted=["R07", "R08"], drive_mounts={"a": {"path": "/x"}}, progress_files={"1": "f"}, theme="nord")
  shown = OV.values_of(load_config(), ["nord"], "nord")
  # (meanwhile elsewhere)
  update_config(checks_muted=["R07", "R08", "S07"], drive_mounts={"a": {"path": "/x"}, "b": {"path": "/y"}}, link_relay="direct")
  changes, _, _ = OV.validate({**shown, "checks_muted": ["R07", "C01"], "terminal_scrollback": "20"}, shown)
  keys = OV.save(changes, {"drive:a", "progress_files"}, shown)
  cfg = load_config()
  assert keys == ["checks_muted", "drive_mounts", "progress_files", "terminal_scrollback"]
  assert cfg["checks_muted"] == ["C01", "R07", "S07"] and cfg["drive_mounts"] == {"b": {"path": "/y"}} and cfg["progress_files"] == {}
  assert cfg["link_relay"] == "direct" and cfg["theme"] == "nord" and cfg["terminal_scrollback"] == 20
  OV.mute("R07", False)
  OV.mute("X01")
  assert load_config()["checks_muted"] == ["C01", "S07", "X01"]


def test_remembered_and_texts():
  entries, tabs = OV.remembered({"drive_mounts": {"lab": {"path": "/tmp/x", "read_only": True}}, "progress_files": {"1": "a"},
                                 "tabs": [{"destination": "daint"}, {"destination": ""}]})
  assert [(e["id"], e["label"], e["text"], e["button"]) for e in entries] == [
    ("drive:lab", "Drive of lab", "/tmp/x  (read only)", "Forget"), ("progress_files", "Progress files chosen for jobs", "1 remembered", "Forget all"),
    ("array_progress_patterns", "Progress patterns of arrays", "0 remembered", None)]
  assert tabs == ("Tabs at the next start", "daint, Local")
  assert OV.saved_text(["web_shell_minutes", "drive_mounts"], "w1") == (
    "options saved from a browser (through web link w1): Browser shells: kept after their page goes (minutes), What slurp remembers")
  assert OV.saved_text(["checks_muted"]) == "options saved in slurp's terminal: Muted rules"
  assert OV.label("theme_web") == "Theme in a browser" and OV.label("theme_web", web=True) != OV.label("theme_web")
  assert OV.note("icons", web=True) != OV.note("icons") and OV.note("terminal_scrollback", web=True) == OV.note("terminal_scrollback")
