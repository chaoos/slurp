"""Storage of the user on the cluster: quotas of the filesystems, and the oldest files in the scratch directory (which
the cluster may delete after some time without asking)"""

import re
from datetime import datetime

from .remote import conn, run, run_cmd, run_many
from .jobs import current_user

STORAGE_VARS = ("SCRATCH", "HOME", "PROJECT", "STORE", "WORK")

DRIVE_VARS = ("HOME", "SCRATCH", "PROJECT", "STORE", "WORK") # the folders a drive offers, in this order

def drive_dirs(home=""):
  """The folders a drive link offers (the Windows helper's list): [(name, path)] of $HOME, $SCRATCH, $PROJECT, $STORE
  and $WORK that are set on the cluster (also in a login shell, where clusters often set them)"""
  script = "for v in " + " ".join(DRIVE_VARS) + '; do eval "p=\\${$v:-}"; [ -n "$p" ] && printf "SLURP-DIR %s=%s\\n" "$v" "$p"; done; true'
  def parse(out):
    found = {}
    for line in (out or "").splitlines(): # (a login shell may print more: only the marked lines)
      key, _, value = line.removeprefix("SLURP-DIR ").partition("=")
      if line.startswith("SLURP-DIR ") and key in DRIVE_VARS and value.startswith("/") and "\n" not in value:
        found[key] = value.rstrip("/") or "/"
    return found
  found = parse(run(["sh", "-c", script], quiet=True))
  if "SCRATCH" not in found or "PROJECT" not in found:
    found = parse(run(["bash", "-lc", script], quiet=True, timeout=30)) | found
  if home:
    found["HOME"] = home
  return [(v, found[v]) for v in DRIVE_VARS if v in found]

def parse_quota_table(text):
  """Rows of lfs quota / quota -w -p output (the Filesystem table; sizes in kB):
  [{"filesystem", "kb", "kb_soft", "kb_hard", "files", "files_soft", "files_hard", "over"}]"""
  lines = text.splitlines()
  start = next((i for i, l in enumerate(lines) if l.split()[:1] == ["Filesystem"]), None)
  if start is None:
    return []
  tokens = " ".join(lines[start + 1:]).split()
  rows, i = [], 0
  number = re.compile(r"^\d+\*?$")
  while i < len(tokens):
    if number.match(tokens[i]): # a value without a filesystem before it
      i += 1
      continue
    fs, values = tokens[i], tokens[i + 1:i + 9]
    if len(values) < 8:
      break
    def num(v):
      v = v.rstrip("*")
      return int(v) if v.isdigit() else 0
    kb, kq, kl, _, files, fq, fl, _ = values
    if not number.match(kb) or not number.match(files):
      i += 1
      continue
    rows.append({"filesystem": fs, "kb": num(kb), "kb_soft": num(kq), "kb_hard": num(kl),
                 "files": num(files), "files_soft": num(fq), "files_hard": num(fl), "over": "*" in kb + files})
    i += 9
  return rows

QUOTA_TOOLS = ("lfs", "mmlsquota", "beegfs-ctl", "getfattr", "zfs") # (the filesystems' own quota programs, if there)
PACK_TIMEOUT = 120

def storage_probe():
  """What the quotas are asked by, in one round trip: {"dirs": {name: path} of the usual storage variables, "mounts":
  [(type, mount point)] of the machine, "tools": the programs of QUOTA_TOOLS there, "df": {name: (filesystem, kB size,
  kB used, kB free, mount point)} of the storage directories, "host": the machine's name}"""
  names = " ".join(STORAGE_VARS)
  script = (f'for v in {names}; do eval "p=\\${{$v:-}}"; [ -n "$p" ] && printf "DIR %s=%s\\n" "$v" "$p"; done; '
            "awk '{print \"MOUNT \" $3 \" \" $2}' /proc/mounts 2>/dev/null; "
            f"for t in {' '.join(QUOTA_TOOLS)}; do command -v \"$t\" >/dev/null 2>&1 && echo \"TOOL $t\"; done; "
            f'for v in {names}; do eval "p=\\${{$v:-}}"; [ -n "$p" ] && df -kP "$p" 2>/dev/null | tail -n +2 | sed "s|^|DF $v |"; done; '
            'printf "HOST %s\\n" "$(hostname -f 2>/dev/null || hostname 2>/dev/null)"; true')
  return parse_probe(run(["sh", "-c", script], quiet=True))

def parse_probe(out):
  found = {"dirs": {}, "mounts": [], "tools": set(), "df": {}, "host": ""}
  for line in (out or "").splitlines():
    key, _, rest = line.partition(" ")
    if key == "DIR":
      name, _, value = rest.partition("=")
      if name in STORAGE_VARS and value:
        found["dirs"][name] = value
    elif key == "MOUNT":
      kind, _, path = rest.partition(" ")
      if path:
        found["mounts"].append((kind, path.replace("\\040", " ")))
    elif key == "TOOL" and rest in QUOTA_TOOLS:
      found["tools"].add(rest)
    elif key == "DF":
      fields = rest.split(None, 6) # (name, filesystem, size, used, free, use%, mount point: may have spaces)
      if len(fields) == 7 and all(f.isdigit() for f in fields[2:5]):
        found["df"][fields[0]] = (fields[1], int(fields[2]), int(fields[3]), int(fields[4]), fields[6])
    elif key == "HOST":
      found["host"] = rest.strip()
  return found

def mount_of(path, mounts):
  """(type, mount point) of the mount a path is on (the longest that contains it), None: not known"""
  best = None
  for kind, point in mounts:
    if path == point or path.startswith(point.rstrip("/") + "/"):
      if best is None or len(point) > len(best[1]):
        best = (kind, point)
  return best

SIZE = {"b": 1, "byte": 1, "k": 1024, "kb": 1024, "kib": 1024, "m": 1024**2, "mb": 1024**2, "mib": 1024**2, "g": 1024**3,
        "gb": 1024**3, "gib": 1024**3, "t": 1024**4, "tb": 1024**4, "tib": 1024**4, "p": 1024**5, "pb": 1024**5, "pib": 1024**5}

def kb_of(text):
  """A size as beegfs-ctl prints it ("1.23 GiB", "512 Byte", "unlimited") -> kB (0: none, unlimited, not a size)"""
  m = re.match(r"^\s*([\d.]+)\s*([a-zA-Z]*)\s*$", text or "")
  if not m:
    return 0
  try:
    return int(float(m.group(1)) * SIZE.get(m.group(2).lower() or "b", 0) / 1024)
  except ValueError:
    return 0

def count_of(text):
  text = (text or "").strip()
  return int(text) if text.isdigit() else 0

def entry(fs, kb=0, kb_soft=0, kb_hard=0, files=0, files_soft=0, files_hard=0, over=None):
  return {"filesystem": fs, "kb": kb, "kb_soft": kb_soft, "kb_hard": kb_hard, "files": files, "files_soft": files_soft,
          "files_hard": files_hard, "over": bool((kb_hard and kb > kb_hard) or (files_hard and files > files_hard)) if over is None else over}

def parse_mmlsquota(text):
  """Rows of GPFS's mmlsquota --block-size K: "Filesystem [Fileset] type KB quota limit in_doubt grace | files quota
  limit in_doubt grace Remarks" (a filesystem without limits says "no limits")"""
  rows, fileset = [], False
  for line in text.splitlines():
    words = line.split()
    if words[:1] == ["Filesystem"]:
      fileset = len(words) > 1 and words[1] == "Fileset"
      continue
    left, bar, right = line.partition("|")
    if not bar:
      continue
    lw, rw = left.split(), right.split()
    head = 3 if fileset else 2
    if len(lw) < head + 3 or not lw[head].isdigit():
      continue
    name = lw[0] + (f" ({lw[1]})" if fileset and lw[1] not in ("root", "-") else "")
    rows.append(entry(name, int(lw[head]), count_of(lw[head + 1]), count_of(lw[head + 2]),
                      count_of(rw[0]) if rw else 0, count_of(rw[1]) if len(rw) > 1 else 0, count_of(rw[2]) if len(rw) > 2 else 0))
  return rows

def parse_beegfs(text, fs="beegfs"):
  """Rows of beegfs-ctl --getquota (a table per storage pool: "name | id || used | hard || used | hard")"""
  rows, pool = [], ""
  for line in text.splitlines():
    m = re.match(r"^\s*Quota information for storage pool (.+?)(?: \(ID: \d+\))?:", line)
    if m:
      pool = m.group(1)
      continue
    cells = [c.strip() for c in line.replace("||", "|").split("|")]
    if len(cells) != 6 or not cells[1].isdigit():
      continue
    rows.append(entry(fs + (f" ({pool})" if pool and pool != "Default" else ""), kb_of(cells[2]), 0, kb_of(cells[3]),
                      count_of(cells[4]), 0, count_of(cells[5])))
  return rows

def parse_zfs(text, dataset):
  """zfs get -Hp -o property,value userused@u,userquota@u,userobjused@u,userobjquota@u: the user's row (bytes)"""
  values = {}
  for line in text.splitlines():
    prop, _, value = line.partition("\t")
    values[prop.split("@")[0]] = count_of(value)
  if not values:
    return []
  return [entry(dataset, values.get("userused", 0) // 1024, 0, values.get("userquota", 0) // 1024,
                values.get("userobjused", 0), 0, values.get("userobjquota", 0))]

def parse_ceph(text, path):
  """The ceph.* attributes of a directory (name=value per line): its size and files, and its quota if set"""
  values = {}
  for line in text.splitlines():
    name, _, value = line.partition("=")
    values[name.strip()] = count_of(value)
  if "ceph.dir.rbytes" not in values:
    return []
  return [entry(path, values["ceph.dir.rbytes"] // 1024, 0, values.get("ceph.quota.max_bytes", 0) // 1024,
                values.get("ceph.dir.rfiles", 0), 0, values.get("ceph.quota.max_files", 0))]

CEPH_SCRIPT = ('for a in ceph.dir.rbytes ceph.dir.rfiles ceph.quota.max_bytes ceph.quota.max_files; do '
               'v=$(getfattr --only-values -n "$a" "$1" 2>/dev/null) && printf "%s=%s\\n" "$a" "$v"; done; true')

def pack_quota(names):
  """The quota commands of the site's pack (its "quota": a command or a list of them), [] if none"""
  from .. import sites
  try:
    pack = next((p for n in names if n for p in [sites.site_pack(n, "")] if p), {})
  except Exception:
    return []
  value = pack.get("quota") or []
  return [c for c in ([value] if isinstance(value, str) else value) if isinstance(c, str) and c.strip()]

def failed(cmd, r):
  why = (r.stderr or "").strip().splitlines()[-1:] or [f"exit {r.returncode}" if r.returncode else "no output"]
  return f"{cmd}: {'not found' if r.returncode == 127 else why[0][:200]}"

def quota_info():
  """Quotas of the user (and the user's groups) on the cluster's filesystems: lfs quota for every Lustre mount and
  storage directory, quota -w -p for the others, GPFS's mmlsquota, BeeGFS's beegfs-ctl, ZFS's user quota and a Ceph
  directory's quota where the storage directories are on them, the output of the site's own quota commands (its pack's
  "quota", and quota), and the space of the storage directories' filesystems (df)"""
  probe = storage_probe()
  dirs, mounts, tools = probe["dirs"], probe["mounts"], probe["tools"]
  lustre = [point for kind, point in mounts if kind == "lustre"]
  c = conn()
  user = current_user()
  groups = (c.groups if c else [g for g in run(["id", "-Gn"], quiet=True).split()])[:12]
  paths = list(dict.fromkeys([*lustre, *dirs.values()]))
  cmds = [["quota", "-w", "-p", "-u", user], ["quota"]]
  targets = [] # (how its output is read, kind, name, path) of each command after the first two
  def add(cmd, how, kind="user", name=user, path=""):
    cmds.append(cmd)
    targets.append((how, kind, name, path))
  if "lfs" in tools:
    for path in paths:
      add(["lfs", "quota", "-u", user, path], "lfs", path=path)
      for group in groups:
        add(["lfs", "quota", "-g", group, path], "lfs", "group", group, path)
  on = {name: mount_of(path, mounts) for name, path in dirs.items()}
  kinds = {m[0] for m in on.values() if m} | {kind for kind, _ in mounts if kind in ("gpfs", "beegfs")}
  if "mmlsquota" in tools and "gpfs" in kinds:
    add(["mmlsquota", "-u", user, "--block-size", "K"], "gpfs")
    for group in groups:
      add(["mmlsquota", "-g", group, "--block-size", "K"], "gpfs", "group", group)
  if "beegfs-ctl" in tools and "beegfs" in kinds:
    fs = next((point for kind, point in mounts if kind == "beegfs"), "beegfs")
    add(["beegfs-ctl", "--getquota", "--uid", user], "beegfs", path=fs)
    for group in groups:
      add(["beegfs-ctl", "--getquota", "--gid", group], "beegfs", "group", group, fs)
  for name, path in dirs.items():
    kind = (on.get(name) or ("", ""))[0]
    if kind == "ceph" and "getfattr" in tools:
      add(["sh", "-c", CEPH_SCRIPT, "sh", path], "ceph", "directory", f"${name}", path)
    elif kind == "zfs" and "zfs" in tools and name in probe["df"]:
      dataset = probe["df"][name][0]
      add(["zfs", "get", "-Hp", "-o", "property,value", ",".join(f"{p}@{user}" for p in ("userused", "userquota", "userobjused", "userobjquota")),
           dataset], "zfs", path=dataset)
  site_cmds = pack_quota([probe["host"], c.destination if c else ""])
  for cmd in site_cmds:
    add(["bash", "-lc", cmd], "site", path=cmd)
  res = run_many(cmds, timeout=PACK_TIMEOUT)
  entries, seen, outputs, errors = [], set(), [], []
  def keep(row, kind, name, path, source):
    limited = row["kb_soft"] or row["kb_hard"] or row["files_soft"] or row["files_hard"]
    if kind == "group" and not limited and not row["kb"]:
      return # groups without usage and without a limit there
    key = (kind, name, row["filesystem"])
    if key not in seen:
      seen.add(key)
      entries.append(dict(row, kind=kind, name=name, path=path or row["filesystem"], source=source))
  for (how, kind, name, path), r in zip(targets, res[2:]):
    if how == "site":
      text = (r.stdout or "").strip()
      if r.returncode in (0, 1) and text:
        outputs.append((path, text))
      else:
        errors.append(failed(path, r))
      continue
    if r.returncode not in ((0,) if how == "lfs" else (0, 1)):
      continue
    rows = {"lfs": lambda: parse_quota_table(r.stdout), "gpfs": lambda: parse_mmlsquota(r.stdout),
            "beegfs": lambda: parse_beegfs(r.stdout, path), "zfs": lambda: parse_zfs(r.stdout, path),
            "ceph": lambda: parse_ceph(r.stdout, path)}[how]()
    for row in rows:
      keep(row, kind, name, path, {"lfs": "lfs quota", "gpfs": "mmlsquota", "beegfs": "beegfs-ctl", "zfs": "zfs", "ceph": "ceph"}[how])
  if res[0].returncode in (0, 1): # quota exits 1 when over quota
    for row in parse_quota_table(res[0].stdout):
      keep(row, "user", user, row["filesystem"], "quota")
  site = res[1].stdout.strip() if res[1].returncode in (0, 1) else ""
  space, by_mount = [], {}
  for name, (fs, size, used, free, point) in probe["df"].items(): # (a filesystem once, with every directory on it)
    if point in by_mount:
      by_mount[point]["of"].append(f"${name}")
    else:
      by_mount[point] = {"filesystem": fs, "mount": point, "kb_size": size, "kb_used": used, "kb_free": free, "of": [f"${name}"]}
      space.append(by_mount[point])
  site = site if site and not parse_quota_table(site) else ""
  return {"time": datetime.now(), "user": user, "dirs": dirs, "entries": entries, "site": site, "outputs": outputs,
          "space": space, "errors": errors, "no_quota": not (entries or site or outputs)}

# ---------------------------------------------------------------------------
# old files in the scratch directory

OLD_FILES_LIMIT = 2000 # oldest files listed
STOP_CHILDREN = "trap 'pkill -TERM -P $$ 2>/dev/null; exit 143' TERM; " # (a script's start: its TERM ends its children)

def scratch_dir():
  """The scratch directory of the user on the cluster ($SCRATCH, also from a login shell)"""
  out = run(["sh", "-c", 'printf "%s" "${SCRATCH:-}"'], quiet=True).strip()
  if not out:
    out = run(["bash", "-lc", 'printf "%s" "${SCRATCH:-}"'], quiet=True, timeout=60).strip().splitlines()[-1:] or [""]
    out = out[0].strip()
  return out

def oldest_files(directory, by="atime", limit=OLD_FILES_LIMIT):
  """The user's files in directory with the oldest access (or modification) time, and the number and size of all of
  them: one find over the whole tree on the cluster (it can take minutes; the worker can be aborted)"""
  key = "%A@" if by == "atime" else "%T@"
  # (in the background, waited for: aborted, the shell's TERM stops the find and the rest of the pipe too, which
  # would run on until the find is through)
  script = (STOP_CHILDREN + 'find "$1" -xdev -type f -user "$(id -u)" -printf "' + key + ' %A@ %T@ %s %p\\n" 2>/dev/null '
            '| awk \'{n++; s += $4; print} END {printf "TOTAL %d %d\\n", n, s > "/dev/stderr"}\' '
            f'| sort -n -k1,1 | head -n {int(limit)} & wait $!')
  res = run_cmd(["sh", "-c", script, "sh", directory], timeout=3600)
  files = []
  for line in res.stdout.splitlines():
    parts = line.split(" ", 4)
    if len(parts) == 5:
      try:
        files.append({"atime": float(parts[1]), "mtime": float(parts[2]), "size": int(parts[3]), "path": parts[4]})
      except ValueError:
        pass
  m = re.search(r"TOTAL (\d+) (\d+)", res.stderr or "")
  total = (int(m.group(1)), int(m.group(2))) if m else (len(files), sum(f["size"] for f in files))
  return {"files": files, "total": total, "by": by, "directory": directory, "time": datetime.now(),
          "error": "" if res.returncode == 0 or files else (res.stderr or "").strip()[:300]}

def touch_files(paths, what="atime", directory=None, exclude=""):
  """Touch files (access time, or access and modification time): the listed ones, or every file of the user in
  directory, without those whose path matches exclude (an extended regex). -> (number touched, error)"""
  flag = ["-a"] if what == "atime" else []
  if directory is not None:
    keep = '| grep -zvE -e "$2" ' if exclude else ""
    script = (f'find "$1" -xdev -type f -user "$(id -u)" -print0 {keep}| xargs -0 -r touch {" ".join(flag)} -c -- ; echo DONE')
    res = run_cmd(["sh", "-c", script, "sh", directory, exclude], timeout=7200, retry=False)
    return (None if "DONE" in res.stdout else 0), (res.stderr or "").strip()[:300]
  done, errors = 0, []
  for i in range(0, len(paths), 500):
    chunk = paths[i:i + 500]
    res = run_cmd(["touch", *flag, "-c", "--", *chunk], timeout=600, retry=False)
    if res.returncode:
      errors.append((res.stderr or "").strip()[:200])
    done += len(chunk)
  return done, "; ".join(errors)
