"""Helpers of the tabs' web tests (test_tabs_foundation.py, and those of the SSH form, + and ✕, the connection
window): the fake core's tabs (Local 10, daint 11 connected, jureca 12 not), the page's view, the page as one that
came through a web link, waiting while the fake app goes on (core.pump(): fake_tabs.py), a home of the machine slurp
runs on with an ~/.ssh of its own."""
from weblinkkit import came_through, notes, opened, until, view_of, with_tabs  # noqa: F401


def ssh_home(tmp_path, monkeypatch, config="", keys=("id_ed25519",)):
  """A home for the test with ~/.ssh: its config (text) and key files (each with its .pub half) -> the home"""
  home = tmp_path / "home"
  ssh = home / ".ssh"
  ssh.mkdir(parents=True)
  (ssh / "config").write_text(config)
  for name in keys:
    (ssh / name).write_text("PRIVATE KEY CONTENT (never shown)\n")
    (ssh / f"{name}.pub").write_text("ssh-ed25519 AAAA public\n")
  monkeypatch.setenv("HOME", str(home))
  return home

def values(**fields):
  """A form's values (sshform.empty_values) with those fields"""
  from slurp import sshform
  return {**sshform.empty_values(), **fields}

def said(core):
  """What every view was told of a tab: the messages"""
  return [message for _name, message, *_ in core.xfer.said]

def tab_buttons(user, text):
  """The buttons of the header's tabs with that text (+, ✕)"""
  from nicegui import ui
  header = next(e for e in user.client.elements.values() if isinstance(e, ui.header))
  return sorted((e for e in header.descendants() if isinstance(e, ui.button) and e.text == text), key=lambda e: e.id)
