# Install and start

slurp needs Python 3.11 or newer. Run it on a login node (or another host with Slurm), or on your own machine with an
SSH connection to one: the cluster then needs nothing but Slurm, a POSIX shell and the usual Linux tools (no Python,
no copy of slurp).

## Install

slurp is on PyPI as [`slurp-ui`](https://pypi.org/project/slurp-ui/) (the command is `slurp`). In an environment of
its own, with [pipx](https://pipx.pypa.io/):

```bash
pipx install "slurp-ui[all]"
```

Or into a virtual environment:

```bash
python3 -m venv ~/.venvs/slurp
~/.venvs/slurp/bin/python -m pip install "slurp-ui[all]"   # or "slurp-ui" without the optional features
~/.venvs/slurp/bin/slurp
```

The newest code, not released yet, from a clone:

```bash
git clone https://github.com/chaoos/slurp.git
cd slurp
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[all]"
```

`[all]` includes the optional features:

| Extra | What it adds | Package |
|---|---|---|
| `links` | [shells and drives on your own machine](remote/links.md), [remote web access](remote/web-access.md) | asyncssh |
| `hdf5` | the [HDF5 view](guide/files.md) | h5py |
| `web` | [the web UI and the terminal page](remote/web-access.md) (with `links`), [`--serve` and Textual Web](remote/browser.md) | nicegui, textual-serve, textual-web |
| `transfers` | [S3 buckets, SMB shares, WebDAV folders](guide/transfers.md#s3-smb-and-webdav) and [Globus collections](guide/transfers.md#globus) as endpoints of transfers, secrets in the system keyring (S3, SMB and WebDAV also need [rclone](https://rclone.org/install/)) | keyring, globus-sdk |

Without `h5py` the HDF5 view shows `h5dump -H` when `h5dump` is installed. System commands such as `ssh`, `squeue`,
`sacct`, `scontrol`, `srun` and `sbatch` are installed separately and must be there locally or on the SSH host.

## Start

```bash
slurp                              # or: python -m slurp; + in the app adds a tab for a cluster
slurp check job.sh                 # check batch scripts without the app
slurp --help                       # all options
```

`slurp` runs in the background, like tmux: running it again (in another terminal, or after an SSH connection
dropped) attaches to the slurp that runs already (see [One slurp, several views](remote/web-access.md)). `--new`
starts a separate one, `--no-holder` runs it directly in the terminal. `--log FILE` logs Slurm commands and debug
events (only you can read the file; slurp warns if it cannot make it so: a file of another user). slurp needs no configuration file: tabs, jobs and files are chosen in the app, and the
[settings](guide/settings.md) it keeps are made there too.

## The icon font

slurp shows small icons in front of tabs, buttons, menu items, job states and files. A terminal draws them from
slurp's icon font (8 KB, every icon one cell wide); install it once on the machine of the terminal you look
through, which is your own computer, also when slurp runs on a cluster over SSH:

```bash
slurp --install-font               # Linux, macOS: into your fonts; Windows: opens the font to install
```

Then quit the terminal completely (all its windows) and start it again: GNOME Terminal and Konsole keep one process
for all their windows, so a new window alone keeps the fonts they had (some icons then show, newer ones are boxes).
Your terminal's font stays: the terminal takes only the icons from slurp's font. A newer slurp that finds an older
copy installed on its machine updates it at the start and says so (restart the terminal then); a copy on another
machine (your own, with slurp on a cluster) is updated by `slurp --install-font` there.
Without slurp installed on that machine, download
[slurp-icons.ttf](https://github.com/chaoos/slurp/raw/main/src/slurp/resources/fonts/slurp-icons.ttf) and install it like any
font. A terminal with a [Nerd Font](https://www.nerdfonts.com/) shows the icons too, and a browser has them already.
Without the font the icons are boxes; **Options** → **Icons** switches them off (see [Settings](guide/settings.md#icons)).

## Later: running and updating

pipx puts `slurp` on your PATH; from a virtual environment, activate it first or run its `bin/slurp`. To update:
`pipx upgrade slurp-ui`, or `python -m pip install -U "slurp-ui[all]"` in the environment. To update a clone:
`git pull`, then `python -m pip install ".[all]"` again (not needed for an editable install, `-e`, see
[Development](development.md)).

**Quit the slurp that runs before you update** (`q`; closing its terminal does not end it), and start it again
afterwards. One that runs on takes what it has not opened yet, a dialog for example, from the new files, and can end
with an error, with its shells, links and drives. A new slurp that finds one with another version number running says
so before it attaches. A clone that is updated between two releases keeps its number: then nothing is said, and you are
in the old one.

slurp tells you itself when there is a newer version: at the start it asks PyPI (at most once a day, in the
background; offline nothing happens), says so, and the title bar shows **⬆ slurp <version>** until it quits. A click
shows what changed, how slurp is installed (pipx, uv tool, pip, or a git checkout) and the command
that updates it, to copy; quit slurp before you run it. **Skip this version** stops the reminder until a newer
one; `"update_check": false` in the config stops the check. **☰ Menu → Check for updates** asks PyPI right away
(also with the check at the start off): a newer version shows how to update, as above (a skipped one too); otherwise
it says that this is the newest, or that PyPI did not answer. The [web UI](remote/web-ui.md#updates) has the same
**⬆** in its header and **Check for updates** in its ☰ menu; slurp is quit in its terminal, not in a browser.

When using tmux, enable the mouse (`set -g mouse on`) to click and scroll in slurp.
