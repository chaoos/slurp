"""How to update slurp: a slurp installed with pip (in site-packages) is updated with pip, never with git pull, even
when a git checkout is near it (a venv inside the checkout, a .git and pyproject.toml beside site-packages); only a
checkout slurp runs from (pip install -e) gets git pull (update.checkout)"""
from slurp import update


def test_installed_is_not_a_checkout(check, tmp_path):
  for venv in (tmp_path / ".venv" / "lib" / "python3.12", tmp_path / "usr" / "lib" / "python3"):
    site = venv / ("site-packages" if ".venv" in str(venv) else "dist-packages")
    (site / "slurp").mkdir(parents=True)
    for repo in (venv, site): # (what was found before: a .git and pyproject.toml just above the package)
      (repo / ".git").mkdir(exist_ok=True)
      (repo / "pyproject.toml").write_text("")
    check(f"installed in {site.name}: not a checkout", update.checkout(str(site / "slurp")) is None)
  repo = tmp_path / "clone"
  (repo / "src" / "slurp").mkdir(parents=True)
  (repo / ".git").mkdir()
  (repo / "pyproject.toml").write_text("")
  check("a checkout (pip install -e, its src/): found", update.checkout(str(repo / "src" / "slurp")) == str(repo))


def test_the_command_of_a_pip_install(check, monkeypatch):
  monkeypatch.setattr(update, "checkout", lambda package=None: None)
  how, command = update.how_to_update(prefix="/home/u/venv", executable="/home/u/venv/bin/python")
  check("pip: pip install -U, no git", how == "pip" and command == "/home/u/venv/bin/python -m pip install -U 'slurp-ui[all]'"
        and "git" not in command, command)
