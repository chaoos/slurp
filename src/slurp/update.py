"""Is there a newer slurp? PyPI (slurp-ui) is asked at the start, at most once a day (the answer is kept in the cache
directory), in the background, with a short timeout: offline nothing happens. How to update depends on how slurp was
installed: pipx, uv tool, pip in a venv, or a git checkout (pip install -e). Off with "update_check": false in the
config, or SLURP_NO_UPDATE_CHECK=1 (the tests)."""

import json
import os
import re
import shlex
import sys
import time
import urllib.request

PACKAGE = "slurp-ui"
URL = f"https://pypi.org/pypi/{PACKAGE}/json"
CHECK_EVERY = 24 * 3600 # seconds between asking PyPI
CHANGELOG = "https://chaoos.github.io/slurp/changelog/"


def cache_file():
  return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "slurp", "latest-version.json")


def version_key(text):
  """A version as something to compare: 0.10.0 > 0.9.2; a pre-release (0.9.0rc1, 0.9.0b2) before its release"""
  m = re.match(r"(\d+(?:\.\d+)*)(.*)", text.strip())
  if not m:
    return ((), 0, text)
  numbers = tuple(int(n) for n in m.group(1).split("."))
  numbers += (0,) * (4 - len(numbers))
  rest = m.group(2).lstrip(".-")
  return (numbers, 0 if rest else 1, rest)


def newer(latest, current):
  return bool(latest) and version_key(latest) > version_key(current)


def enabled():
  if os.environ.get("SLURP_NO_UPDATE_CHECK"):
    return False
  from .config import load_config
  return load_config().get("update_check", True) is not False


def latest_version(timeout=5, now=None, force=False):
  """The newest version of slurp on PyPI (not a pre-release), or None (unknown: offline, …); asked at most once a day,
  force: now (Check for updates in the menu) (worker)"""
  now = now or time.time()
  path = cache_file()
  if not force:
    try:
      with open(path) as f:
        kept = json.load(f)
      if now - float(kept.get("checked", 0)) < CHECK_EVERY and kept.get("version"):
        return kept["version"]
    except (OSError, ValueError, TypeError):
      pass
  try:
    request = urllib.request.Request(URL, headers={"Accept": "application/json", "User-Agent": f"slurp/{current()}"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
      data = json.load(response)
  except Exception:
    return None
  releases = [v for v, files in (data.get("releases") or {}).items() if files and not re.search(r"[a-zA-Z]", v)]
  version = max(releases, key=version_key) if releases else (data.get("info") or {}).get("version")
  try:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
      json.dump({"checked": now, "version": version}, f)
  except OSError:
    pass
  return version


def current():
  from . import __version__
  return __version__


INSTALLED = ("site-packages", "dist-packages") # (where pip, pipx and uv tool put slurp: an installed copy, not a checkout)

def checkout(package=None):
  """The git checkout slurp runs from (pip install -e, or its src/ on the path), or None; package: slurp's directory
  (the one imported). A slurp in site-packages is installed (pip, pipx, uv tool), even in a venv inside a checkout or
  with a .git near it: updated with pip"""
  if package is None:
    import slurp
    package = os.path.dirname(os.path.abspath(slurp.__file__))
  if any(part in INSTALLED for part in package.replace(os.sep, "/").split("/")):
    return None
  here = os.path.dirname(package) # (src/)
  for candidate in (os.path.dirname(here), here):
    if os.path.isdir(os.path.join(candidate, ".git")) and os.path.exists(os.path.join(candidate, "pyproject.toml")):
      return candidate
  return None


def how_to_update(prefix=None, executable=None, repo=""):
  """(how slurp was installed, the command that updates it); repo: its git checkout ("": found out, None: none)"""
  prefix, executable = prefix or sys.prefix, executable or sys.executable
  repo = checkout() if repo == "" else repo
  if repo:
    return "a git checkout (pip install -e)", f"git -C {shlex.quote(repo)} pull && {shlex.quote(executable)} -m pip install -e {shlex.quote(repo + '[all]')}"
  path = prefix.replace(os.sep, "/")
  if "/pipx/venvs/" in path:
    return "pipx", f"pipx upgrade {PACKAGE}"
  if "/uv/tools/" in path:
    return "uv tool", f"uv tool upgrade {PACKAGE}"
  return "pip", f"{shlex.quote(executable)} -m pip install -U '{PACKAGE}[all]'"


# ---- what is said of a newer slurp (the TUI's UpdateScreen, ui/screens/dialogs.py, and its notices; the web UI's
# update dialog, web/update.py). web=True: as a page of the web UI says it (it runs on the machine slurp runs on, and
# a browser cannot quit slurp)
def title(version, now=None):
  return f"slurp {version} is available (this is {now or current()})"

def changed_parts():
  """What changed: the changelog (a link: a part "link <url>") and PyPI"""
  return [("What changed: ", ""), (CHANGELOG, f"link {CHANGELOG}"), (f" (and on PyPI: https://pypi.org/project/{PACKAGE}/)", "")]

def installed(how, web=False):
  return f"slurp is installed with {how}. To update it, run " + ("on the machine slurp runs on:" if web else "in a terminal:")

# (quit first: a slurp that runs on loads what it has not opened yet, such as a dialog, from the new files; that ended it)
RESTART = ("Before you run it, quit slurp (q; this ends slurp in the background too, with its shells, links and drives), and "
           "start it again after it. A slurp that runs on meanwhile takes parts of the new version, and can end with an error.")
RESTART_WEB = ("Before you run it, quit slurp in its terminal (this ends slurp in the background too, with its shells, links and "
               "drives, and this page), and start it again there after it. A slurp that runs on meanwhile takes parts of the new "
               "version, and can end with an error.")

def restart(web=False):
  return RESTART_WEB if web else RESTART

SKIP = "Skip this version"
SKIP_TIP = "no reminder until a newer one"
COPY = "Copy the command"
ASKING = "asking PyPI for the newest slurp …"
NO_ANSWER = "PyPI did not answer (offline? a proxy?): try again later"
CHECK_TITLE = "Check for updates"

def found_text(version, web=False):
  """Said once when a newer slurp is found"""
  return f"slurp {version} is available (this is {current()}): ⬆ in the " + ("header" if web else "title bar") + " says how to update"

def skipped_text(version, where=""):
  """Said after Skip this version (where: who did it, when not the view itself)"""
  return f"no reminder of slurp {version} (a newer one is said again)" + (f": skipped {where}" if where else "")

def newest_text(version):
  """Said when PyPI has no newer slurp"""
  now = current()
  return f"slurp {now} is the newest" + (f" (PyPI has {version})" if version != now else "")
