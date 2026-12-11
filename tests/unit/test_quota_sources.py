"""Quota's sources (cluster/storage.py): the site's own commands (its pack's "quota"), and the common ways where the
storage directories are (lfs quota, quota, GPFS's mmlsquota, BeeGFS's beegfs-ctl, ZFS's user quota, a Ceph directory's
quota), and always the space of their filesystems (df). A plain Linux machine without any of them: no quota found, the
space. What they print, on a cluster of the test's own making (the probe and the commands answered as given)."""
import subprocess
import types

from slurp import storageview as SV
from slurp.cluster import storage


MMLSQUOTA = """\
                         Block Limits                                    |     File Limits
Filesystem type             KB      quota      limit   in_doubt    grace |    files   quota    limit in_doubt    grace  Remarks
gpfs0      USR         5242880   10485760   12582912          0     none |    12000  100000   120000        0     none
gpfs1      USR        no limits
"""

MMLSQUOTA_FILESETS = """\
                                    Block Limits                                    |     File Limits
Filesystem Fileset    type             KB      quota      limit   in_doubt    grace |    files   quota    limit in_doubt    grace  Remarks
work       proj42     GRP          1048576          0    2097152          0     none |      100       0        0        0     none
"""

BEEGFS = """\
Quota information for storage pool Default (ID: 1):

      user/group     ||           size          ||    chunk files
     name     |  id  ||    used    |    hard    ||  used   |  hard
--------------|------||------------|------------||---------|---------
            me| 1000 ||    2.00 GiB|   10.00 GiB||     1234|unlimited
"""


def test_parsers(check):
  rows = storage.parse_mmlsquota(MMLSQUOTA)
  check("mmlsquota (kB): used, soft and hard limits of space and files; a filesystem without limits left out",
        rows == [storage.entry("gpfs0", 5242880, 10485760, 12582912, 12000, 100000, 120000)], rows)
  rows = storage.parse_mmlsquota(MMLSQUOTA_FILESETS)
  check("…with filesets: the fileset with its filesystem", [(r["filesystem"], r["kb"], r["kb_hard"]) for r in rows] == [("work (proj42)", 1048576, 2097152)], rows)
  rows = storage.parse_beegfs(BEEGFS, "/beegfs")
  check("beegfs-ctl: sizes with their units, unlimited: no limit", rows == [storage.entry("/beegfs", 2 * 1024**2, 0, 10 * 1024**2, 1234, 0, 0)], rows)
  rows = storage.parse_zfs("userused@me\t1073741824\nuserquota@me\t2147483648\nuserobjused@me\t50\nuserobjquota@me\t0\n", "tank/home")
  check("zfs get (bytes): the user's use and quota", rows == [storage.entry("tank/home", 1024**2, 0, 2 * 1024**2, 50, 0, 0)], rows)
  check("…nothing printed: no row", storage.parse_zfs("", "tank/home") == [])
  rows = storage.parse_ceph("ceph.dir.rbytes=4096\nceph.dir.rfiles=3\nceph.quota.max_bytes=1048576\n", "/cephfs/me")
  check("ceph: the directory's size and files, its quota", rows == [storage.entry("/cephfs/me", 4, 0, 1024, 3, 0, 0)], rows)
  check("over a hard limit: over", storage.entry("x", 11, 0, 10)["over"] and not storage.entry("x", 9, 0, 10)["over"])
  probe = storage.parse_probe("DIR HOME=/home/me\nDIR BOGUS=/x\nMOUNT ext4 /\nMOUNT nfs /home\nMOUNT fuse /a\\040b\nTOOL lfs\nTOOL rm\n"
                              "DF HOME server:/export/home 1000 400 600 40% /home\nDF SCRATCH x y\nHOST login1.example.org\n")
  check("the probe: the storage directories, the mounts, the tools, df of each directory, the machine",
        probe == {"dirs": {"HOME": "/home/me"}, "mounts": [("ext4", "/"), ("nfs", "/home"), ("fuse", "/a b")], "tools": {"lfs"},
                  "df": {"HOME": ("server:/export/home", 1000, 400, 600, "/home")}, "host": "login1.example.org"}, probe)
  check("a path's mount: the longest that contains it", storage.mount_of("/home/me", probe["mounts"]) == ("nfs", "/home")
        and storage.mount_of("/homes", probe["mounts"]) == ("ext4", "/"))


def done(stdout="", returncode=0, stderr=""):
  return subprocess.CompletedProcess([], returncode, stdout, stderr)

def cluster(monkeypatch, probe, answers, pack=None):
  """A cluster that answers the probe and each command by its first words (answers: {words: CompletedProcess}); the
  commands run are kept"""
  ran = []
  monkeypatch.setattr(storage, "run", lambda cmd, timeout=60, quiet=False: probe if cmd[:2] == ["sh", "-c"] else "")
  def run_many(cmds, timeout=60):
    ran.extend(cmds)
    out = []
    for cmd in cmds:
      key = next((k for k in answers if tuple(cmd[:len(k)]) == k), None)
      out.append(answers[key] if key else done("", 127, "not found"))
    return out
  monkeypatch.setattr(storage, "run_many", run_many)
  monkeypatch.setattr(storage, "conn", lambda: types.SimpleNamespace(groups=["proj"], destination="me@login.example.org"))
  monkeypatch.setattr(storage, "current_user", lambda: "me")
  from slurp import sites
  monkeypatch.setattr(sites, "site_pack", lambda tab, destination: pack if pack and tab in ("login1.example.org",) else {})
  return ran


def test_a_plain_linux_machine(check, monkeypatch):
  probe = "DIR HOME=/home/me\nMOUNT ext4 /\nDF HOME /dev/sda1 1000000 250000 750000 25% /\nHOST box\n"
  ran = cluster(monkeypatch, probe, {})
  info = storage.quota_info()
  check("no quota programs: only quota and quota asked (as before), nothing of the others", [c[0] for c in ran] == ["quota", "quota"], ran)
  check("no quota found, said so (not an error); the space of the filesystem", info["no_quota"] and info["entries"] == [] and info["errors"] == []
        and info["space"] == [{"filesystem": "/dev/sda1", "mount": "/", "kb_size": 1000000, "kb_used": 250000, "kb_free": 750000, "of": ["$HOME"]}], info)
  notes = SV.quota_notes(info)
  check("…the note says why there is none, and that the space is below", [(SV.NO_QUOTA, "yellow")] in notes, notes)
  rows = SV.space_rows(info)
  check("the space's row: the mount and its device, of which directory, size, used, free, how full", rows == [{"filesystem": "/ (/dev/sda1)", "of": "$HOME",
        "size": "976.6 MiB", "used": "244.1 MiB", "free": "732.4 MiB", "space": (0.25, "green"), "kb": (250000, 1000000)}], rows)


def test_quota_of_a_linux_machine_with_quota(check, monkeypatch):
  probe = "DIR HOME=/home/me\nMOUNT nfs /home\nDF HOME srv:/home 2000000 1000000 1000000 50% /home\nHOST box\n"
  table = ("Disk quotas for user me (uid 1000):\n     Filesystem  blocks   quota   limit   grace   files   quota   limit   grace\n"
           "      srv:/home  500000  900000 1000000       0    1000       0       0       0\n")
  cluster(monkeypatch, probe, {("quota", "-w"): done(table), ("quota",): done(table)})
  info = storage.quota_info()
  check("quota's table: a row; the space too (always)", [(e["filesystem"], e["kb"], e["kb_hard"], e["source"]) for e in info["entries"]] == [("srv:/home", 500000, 1000000, "quota")]
        and not info["no_quota"] and info["site"] == "" and len(info["space"]) == 1, info)


def test_the_site_and_the_filesystems(check, monkeypatch):
  probe = ("DIR HOME=/home/me\nDIR SCRATCH=/gpfs/scratch/me\nDIR WORK=/beegfs/me\nDIR PROJECT=/tank/proj\nDIR STORE=/ceph/me\n"
           "MOUNT nfs /home\nMOUNT gpfs /gpfs\nMOUNT beegfs /beegfs\nMOUNT zfs /tank/proj\nMOUNT ceph /ceph\n"
           "TOOL mmlsquota\nTOOL beegfs-ctl\nTOOL zfs\nTOOL getfattr\n"
           "DF HOME srv:/home 100 10 90 10% /home\nDF SCRATCH gpfs0 1000 500 500 50% /gpfs\nDF WORK beegfs_nodev 100 1 99 1% /beegfs\n"
           "DF PROJECT tank/proj 100 1 99 1% /tank/proj\nDF STORE ceph 100 1 99 1% /ceph\nHOST login1.example.org\n")
  pack = {"name": "Example", "quota": ["site-quota --me", "gone-tool"]}
  ran = cluster(monkeypatch, probe, {
    ("mmlsquota", "-u"): done(MMLSQUOTA), ("mmlsquota", "-g"): done(MMLSQUOTA_FILESETS), ("beegfs-ctl", "--getquota", "--uid"): done(BEEGFS),
    ("beegfs-ctl", "--getquota", "--gid"): done(""), ("zfs",): done("userused@me\t1048576\nuserquota@me\t0\n"),
    ("sh", "-c", storage.CEPH_SCRIPT): done("ceph.dir.rbytes=2048\nceph.dir.rfiles=2\n"),
    ("bash", "-lc", "site-quota --me"): done("Your project: 1 TB of 2 TB\n"), ("bash", "-lc", "gone-tool"): done("", 127, "bash: gone-tool: command not found")}, pack)
  info = storage.quota_info()
  got = [(e["source"], e["kind"], e["name"], e["filesystem"]) for e in info["entries"]]
  check("the filesystems' own programs where the directories are: GPFS (user, groups), BeeGFS, ZFS, Ceph", got == [
    ("mmlsquota", "user", "me", "gpfs0"), ("mmlsquota", "group", "proj", "work (proj42)"), ("beegfs-ctl", "user", "me", "/beegfs"),
    ("zfs", "user", "me", "tank/proj"), ("ceph", "directory", "$STORE", "/ceph/me")], got)
  check("no lfs where there is none", not any(c[0] == "lfs" for c in ran), ran)
  check("the site's commands of its pack (matched by the machine's name), in a login shell: the output as printed; one that fails: said",
        info["outputs"] == [("site-quota --me", "Your project: 1 TB of 2 TB")] and info["errors"] == ["gone-tool: not found"], (info["outputs"], info["errors"]))
  notes = SV.quota_notes(info)
  at = notes.index([(SV.output_title("site-quota --me"), "bold")])
  check("…shown under its title, as code (the next note)", SV.is_output_title(notes[at]) and notes[at + 1] == [("Your project: 1 TB of 2 TB", "")], notes)
  check("the space: each filesystem once", [s["mount"] for s in info["space"]] == ["/home", "/gpfs", "/beegfs", "/tank/proj", "/ceph"], info["space"])


def test_a_pack_command_as_text(check, monkeypatch):
  probe = "HOST login1.example.org\n"
  ran = cluster(monkeypatch, probe, {("bash", "-lc", "myquota"): done("ok\n")}, {"quota": "myquota"})
  info = storage.quota_info()
  check("a pack's quota given as one command", info["outputs"] == [("myquota", "ok")] and ["bash", "-lc", "myquota"] in ran, info)
