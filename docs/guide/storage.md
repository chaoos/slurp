# Quota and scratch

**Quota** (in the menu, or `Q`, a window that loads in the background; `Esc` closes it) lists your quotas, and those of your groups where they
use space or have a limit: `lfs quota` on each Lustre filesystem and on
`$SCRATCH`, `$HOME`, `$PROJECT`, `$STORE`, `$WORK`, `quota` on the others, and
where those directories are on GPFS, BeeGFS, ZFS or CephFS their own way
(`mmlsquota`, `beegfs-ctl --getquota`, `zfs get userquota@…`, the `ceph.quota.*`
attributes), each only if the program is there; with space and files (inodes),
used, limit and soft limit, and a bar coloured by how full it is. The site's own
quota commands, as its [site pack](checks.md) names them (`quota = [...]`, run in a
login shell; e.g. `jutil user dataquota`, `lumi-workspaces`, `showquota`), are
shown as they print it, and the output of `quota` when it is not the table. A
command that fails is named under it.

Always, under it, **Space of the filesystems**: `df` of the filesystems those
directories are on (size, used, free, how full). That is the whole filesystem,
shared with everyone, not your quota; on a machine where no quota is found (an
ordinary Linux server, the local tab) it is what Quota shows, with a note why.

Scratch filesystems are usually cleaned up automatically: files not used for
some time are deleted without asking. **Old files in scratch** (in the menu, or `X`) searches your files
in `$SCRATCH` in the background (one `find` on the cluster; it can be
aborted) and lists the 2000 with the oldest access (or modification) time;
those older than the given number of days (30) are red, those in its last fifth
yellow. An exclude regex leaves matching paths out of the list and of every
touch. **Touch selected**,
**Touch all listed** and **Touch all my files there** set their access time
to now (after a confirmation). Mind that many sites do not allow keeping files
in scratch this way; move what you need to keep elsewhere.

The search is the tab's one: the window and the [web UI](../remote/web-ui.md#old-files-in-scratch)'s pages that show
it share it (a second one shows the search that runs or ran; Abort stops it for all of them, said with who did it),
and a touch is written to slurp's log with who did it and said in every view. In the web UI Quota is a dialog and
Old files in scratch a subtab, both from the ☰ menu (Quota from the overview too).
