# Development

## Working on slurp

Install the checkout in editable mode, so changes to `src/` take effect without installing again:

```bash
git clone https://github.com/chaoos/slurp.git
cd slurp
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[all,dev,docs]"   # dev: pytest, ruff, pre-commit; docs: this site
pre-commit install                            # the lint and file checks before each commit
```

`python3 slurp` from the top of the checkout, as in older versions, no longer works: the code is in `src/slurp/`, and
slurp runs as an installed package.

## Layout

```
src/slurp/            the package (installed with pip; `slurp` is slurp.cli:main)
  cli.py launch.py      the command line, how slurp starts itself again
  config.py state.py    settings kept between runs; logging and the data of the tabs (ClusterState; the app's ViewState)
  headless.py           the core without a frontend: tabs, job lists as data, transfers, changes pushed to subscribers
  cluster/              Slurm here or over SSH: the connection, jobs, their files, storage, categories; workers.py:
                        how work on threads reaches a frontend (Scheduler)
  transfer/             transfers between tabs, endpoints (rclone, Globus) and their runs
  checks/               the checks of batch scripts: engine, rules, fixes, guides
  sites/                the site packs (packs/*.toml): what slurp knows about a site that Slurm does not tell
  links/                shells, drives and web views on your own machine, the session holder, sshfs;
                        windows/ and linux/: the slurp helper
  resources/            the logo, the icons and their font (every frontend, the session holder)
  ui/                   the Textual app, its widgets and terminals; screens/: the windows
  web/                  the web UI (NiceGUI): its server in the app process, its pages; no Textual, nothing of ui/
  scripts/              shell scripts slurp runs on the nodes of a job
tests/                pytest: unit/ (no app), ui/ (Textual windows), web/ (the web UI, no browser), e2e/ (slurp against
                        lab/: a fake Slurm behind a local sshd; the web UI in a real browser too)
docs/                 this site (mkdocs.yml: its pages and settings) and its images
tools/                maintenance scripts: the logo files, the screenshots of the docs
```

## Tests

```bash
python -m pytest tests/unit tests/ui tests/web   # minutes: nothing needed beyond pip
python -m playwright install chromium            # once: the browser of the web UI's e2e tests (firefox, webkit too)
python -m pytest tests/e2e                       # slurp against a fake Slurm over SSH (about an hour)
python -m pytest                                 # all of them
pre-commit run --all-files                       # the lint (ruff) and file checks
```

- `tests/unit/`: no app, no cluster. `tests/ui/`: windows of the Textual app, no cluster.
- `tests/web/`: the web UI without a browser: its pages in NiceGUI's simulated browser (`User`: no JavaScript), and
  the session holder in front of the real web UI (what gets in and what does not, with requests as a browser makes
  them). `slurp.web` imports no Textual and nothing of `ui/` (`test_imports.py`).
- `tests/e2e/` (Python 3.12+): slurp against the lab (`tests/e2e/lab/`), its own `sshd` on a free port of 127.0.0.1
  with a fake Slurm and fresh keys, in pytest's temporary directory. It needs OpenSSH (`ssh`, `sshd`, `ssh-keygen`) and
  `sshfs` (Debian/Ubuntu: `apt install openssh-server sshfs`); without `sshd` these tests are skipped. They never touch
  your `~/.ssh` or slurp's settings.
    - The UI tests (`test_ui_*.py`, the scenarios in `ui_scenarios.py`) run in a logged-in app per module.
    - Logs and screenshots go to `<basetemp>/lab0/out/` (`--basetemp=DIR` sets the place).
    - One test: `python -m pytest tests/e2e/test_ui_arrays.py -k collapse`.
    - The web UI against the lab in NiceGUI's simulated browser (`test_web_smoke.py`: the four smoke scenarios, through
      `slurp/headless.py`, no holder, no browser).
    - Parts of the web UI's page in a real browser, each on a page of its own, without the lab: the tabs moved with the
      mouse (`test_web_tabmove.py`), the terminals under a finger (`test_web_termkeys.py`, `termkeys_page.py`).
    - The web UI in a real browser (the other `test_web_*.py`; their scenarios in `web_scenarios.py`,
      `web_login_scenarios.py`, `web_cancel_scenarios.py` and `web_shells_scenarios.py`; the holder and the browser in
      `browserkit.py`; `test_web_real.py`: W in slurp's own processes, the holder a process of its own and the app in
      its terminal; `test_web_phone.py`: a phone goes through every view, also in an ordinary run: what fits its screen,
      upright and sideways, what a finger reaches; `test_web_phones.py`: *Open on a phone*, from slurp's terminal to a
      phone's browser, with a stand-in for `tailscale serve`, `phonekit.py`): Playwright, Chromium by default; others
      with `--browser firefox --browser webkit` (installed with `python -m playwright install firefox webkit`).
      `SLURP_HEADED=1` shows the browser (slowly). `SLURP_PHONE=1` runs these scenarios in a phone's browser: a touch
      screen of 390x844 (in WebKit 393x659), each click a tap. It skips what only a mouse does and the files with phones
      or pages of their own (`NOT_ON_A_PHONE` in `conftest.py`). A failed test keeps the browser's trace in the output
      (`python -m playwright show-trace <file>.zip`: each step, the page, the network, the console).
    - The web UI's dialogs in a real browser, without the lab (`test_web_dialogs.py`: at a phone's sizes and wide, over
      the fake core of `tests/web/`, served by `dialogs_page.py`): that they fit, that their buttons are in reach.
    - The web UI's tables in a real browser, without the lab (`test_web_tables.py`: at a phone's size and wide, over the
      fake core of `tests/web/`, served by `tables_page.py`): a row's lines on a phone, what a tap reaches, 3000 jobs
      under a finger, rows that change while the page is in the background.
    - The web UI's views in a real browser, without the lab (`test_web_views.py`: at a phone's size and wide, over the
      fake core of `tests/web/`, served by `views_page.py`): what is in sight, what scrolls, what a tap reaches.
- The tests use the installed slurp and stop if it is not this checkout's (another checkout or worktree: install that
  one, or `PYTHONPATH=src`). See `tests/conftest.py` and `tests/e2e/conftest.py`.

## Without a frontend

`cluster/`, `transfer/`, `links/` and `checks/` import no Textual, nor anything of `ui/`. Work on threads reaches a
frontend through a `Scheduler` (`cluster/workers.py`): the app's is `ui/workers.py`, `ThreadScheduler` is the one of
no frontend. `slurp/headless.py` is the core as data, for tests and a second frontend:

```bash
python -m slurp.headless --jobs user@cluster   # the job list as JSON (--cached: the one kept by the last load)
```

`tests/e2e/test_headless.py` runs it against the lab with Textual blocked.

## Continuous integration

GitHub Actions runs on every push to `main` and every pull request:

- **tests** (`.github/workflows/tests.yml`): the lint, the unit, ui and web tests on Python 3.11 to 3.13, the e2e
  tests on 3.12, with the web UI's browser tests in Chromium, and in a job beside it these again at a phone's size
  (`SLURP_PHONE=1`). Their logs, screenshots and the traces of failed browser tests are kept as artifacts for 14 days.
  By hand (*Actions* → *tests* → *Run workflow*, or
  `gh workflow run tests.yml -f browsers="chromium firefox webkit"`) also in Firefox and WebKit.
- **docs** (`.github/workflows/docs.yml`): builds this site with `mkdocs build --strict`, where a broken link, a
  missing anchor or a page left out of the navigation fails the build; from `main` it is published to GitHub Pages.
- **release** (`.github/workflows/release.yml`): on a tag `v<version>`, see below.

## Releases

slurp is on PyPI as [`slurp-ui`](https://pypi.org/project/slurp-ui/) (the name `slurp` is taken there; the command and
the module are `slurp`). A release:

1. Set `__version__` in `src/slurp/__init__.py` (one number for slurp and its Windows helper).
2. In `CHANGELOG.md`, turn **Unreleased** into `## <version> (beta), <date>` and start a new empty **Unreleased**.
3. Commit, tag and push: `git tag v<version> && git push origin main v<version>`.

The tag runs the release workflow: it checks that the tag is the version, builds the package (`python -m build`),
checks it (`twine check --strict`), installs it with `[all]` in an empty venv and runs it, runs all the tests (the
web UI's browser tests in Chromium, Firefox and WebKit: about two and a half hours), and only when they pass publishes
it to PyPI and makes a GitHub release with the same files and the version's part of the changelog. PyPI takes it through
trusted publishing, without a token. Set up once:

- on pypi.org: *Your projects* → *Publishing* → *Add a pending publisher*: project `slurp-ui`, owner `chaoos`,
  repository `slurp`, workflow `release.yml`, environment `pypi`
- in the repository: *Settings* → *Environments* → *New environment* `pypi` (optionally with required reviewers, so
  that a release waits for a click)

To try a build locally: `python -m pip install build twine && python -m build && twine check --strict dist/*`.

### The web UI on a real phone

The tests drive a phone's size and touch screen, not its keyboard, its bars, nor its app window. Before a release with
changes to the web UI, by hand, on an iPhone (Safari) and on an Android phone (Chrome):

1. A tap into a field does not zoom the page. A dialog's buttons stay above the keyboard, and the field above the
   buttons, also with the phone held sideways. Nothing at the bottom edge lies under the iPhone's home indicator (the
   line at the bottom of its screen), nor in the window that an icon on the home screen opens.
2. A tap on a tab's name never closes the tab; its ✕ does. Several subtabs are closed by taps at one place.
3. Names, commands and paths stay as typed: no capital at the start, `--` and quotes are not changed.
4. A shell: the key bar does not close the keyboard; Ctrl, then a letter; `ls` and Tab with no space before it;
   backspace after Enter, after ^C and after a key of the bar, also held; vim (Esc, arrows, `:q`); `less` and the
   scrollback by finger. On Android `q` alone leaves `less`; a word and a space, then backspace into the word and other
   letters: the shell has what one sees; so it does after a word that is slid, dictated or corrected by the keyboard,
   and after a smiley and a backspace; two taps on a word of the screen, then backspace: one character goes; a word and
   a space, then Ctrl and `w`: one word goes, no letter more; in Firefox `ls a b`: each letter is there once. On the
   iPhone: Tab of the bar, then a word slid or dictated: it comes. **Copy** a path that is longer than the screen is
   wide: it is one line.
5. The prompt stays above the keyboard, also after the phone was turned, and what slurp says is in view then (**Paste**
   with a picture on the clipboard). Going to a shell's subtab does not open the keyboard; a tap into it does.
6. Paste into a shell, over HTTPS and over Tailscale's plain address. A passphrase in a tab's login. Copy a link's
   password and a job's ids. A Globus folder of a transfer opens its page.
7. Lock the phone for a minute, then for three; go to another app and back; go from the Wi-Fi to the mobile network:
   the same page each time, with its subtabs and its shell. Lock it for ten minutes: slurp loads anew by itself, still
   signed in.
8. Scroll the job list fast, in both directions; open one of a job's files and go back by the subtabs (the phone's own back
   leaves slurp). Read a long file upwards; select some of its text, scroll, copy it; search in it for a word that stands
   far right in a long line: **Next** brings it into sight; swipe on from there, and in a table that is wider than the screen:
   where the lines are too short to be seen so far right, they are back where they start once the text rests. (On the iPhone
   a finger that goes up or down takes the text to the side too: is that a nuisance in a log with long lines?) Follow a log
   and turn the phone: its last line stays in sight.
   Download a file.
9. Pull a view down: the job list, a log at its top and at the buttons over it, a script at its buttons while you edit it,
   Health. The arrow comes out under the header, for Health from the upper edge of its window, and the view loads again;
   the page itself does not (its other subtabs are still there), neither in the browser nor in the window of an icon on
   the home screen. A finger that scrolls back to the top reloads nothing, nor does one that moves the end of a selection
   down (hold a word of a job's view, then drag the lower handle), one on a page that is zoomed in, or one in the text of
   a script that you edit. After the keyboard was there (type in the filter field, close it) a pull still works (with
   iOS 26.0 perhaps only the second one).
10. With VoiceOver (iPhone) or TalkBack (Android): a row of the job list is read with its name and its state, a button
    with what it does. With the phone's own text size set larger: nothing is cut off or covered. On a tablet with a
    keyboard, if there is one: it types into a shell, and the key bar stays under it.

With **Open on a phone…** (it changes this machine's `tailscale serve`; it needs `sudo tailscale set --operator=$USER`
once, and HTTPS certificates switched on in the tailnet's admin console):

1. The camera reads the QR code from the screen and from the terminal, with a light and with a dark theme, also in a
   terminal of 80x24, where the code has less white around it. The number lets the phone in. (On the iPhone the Camera
   app, not the Code Scanner of the Control Centre: its window forgets the phone when it is closed.)
2. Quit slurp and start it; then restart the computer, and start slurp there: the phone opens slurp without a number
   each time. So does a tap on slurp's address in a message or a mail.
3. Lock the phone for three minutes: the same page, with its shell, as over a web link.
4. Add to Home Screen: the icon opens slurp in a window of its own; the iPhone's asks for a number once before that,
   Android's does not. A download there, and a link that opens a new tab: does one get back to slurp?
5. Tailscale off on the phone: *slurp is not reachable*. On again: slurp comes by itself.
6. **Remove** the phone: *Session ended.* on it at once. A web link and other `tailscale serve` services still work.

## This site

The pages are Markdown in `docs/`, the navigation and theme (Material for MkDocs) in `mkdocs.yml`. The changelog page
includes `CHANGELOG.md` from the top of the repository, so it is written in one place.

```bash
mkdocs serve            # http://127.0.0.1:8000, rebuilt on every save
mkdocs build --strict   # as the CI builds it, into site/
```

The screenshots are slurp against the lab of the tests (a fake Slurm cluster with sample jobs and files):
`python tools/make_screenshots.py` makes them again after a change of the UI (it needs what the e2e tests need).

## Logo

The *prompt meter*: a shell prompt whose cursor became a load meter. It is drawn on the terminal grid (a pixel is one
column wide and half a row high), so the TUI shows it exactly with block characters: `❯▂▄█` in the header (in the
theme's colours), five rows of `▀▄█` in the help windows and on the lock screen of a view. `src/slurp/resources/logo.py` holds
the pixel map and makes every other form from it: the favicon and the start screen of the web view, the icons of the
slurp helper, and the files in `docs/images/` (`logo.svg`, `logo-plain.svg`, `logo-wordmark.svg`, `logo-256.png`,
`logo.ico`; `python tools/make_logo_files.py` writes them again).
