"""storageview (neutral, both frontends): Quota's rows and notes, the scratch window's rows, levels, status and the
question before a touch"""
import time
from datetime import datetime

from slurp import storageview as SV


def test_quota(check):
  info = {"time": datetime(2026, 12, 2, 9, 0, 0), "dirs": {"SCRATCH": "/scratch/me"}, "site": "site quota: see the table",
          "errors": [], "entries": [{"filesystem": "/scratch", "kind": "user", "name": "me", "kb": 52428800, "kb_soft": 83886080,
                                     "kb_hard": 104857600, "files": 600000, "files_soft": 0, "files_hard": 1000000, "over": False}]}
  row = SV.quota_rows(info)[0]
  check("a row: used, limits with the soft one, how full", row["space_used"] == "50.0 GiB" and row["space_limit"] == "100.0 GiB (soft 80.0 GiB)"
        and row["space"] == (0.5, "green") and row["files_used"] == "600,000" and row["files_limit"] == "1,000,000" and row["files"] == (0.6, "green"), row)
  check("levels: 75 % yellow, 90 % red, no limit", SV.usage(80, 100)[1] == "yellow" and SV.usage(95, 100)[1] == "red" and SV.usage(5, 0) is None
        and SV.usage_parts(None) == [("no limit", "dim")])
  notes = SV.quota_notes(info)
  check("notes: the directories, the site's output", "$SCRATCH = /scratch/me" in notes[0][0][0] and notes[2] == [("site quota: see the table", "")])
  check("title", SV.quota_title("lab", False, info) == "Quota on lab · as of 09:00:00" and SV.quota_title("lab", True, None) == "Quota on lab · loading …")


def result(now):
  files = [{"atime": now - d * SV.DAY, "mtime": now - d * SV.DAY, "size": 1000, "path": f"/s/{name}"}
           for name, d in (("old.dat", 90), ("near.dat", 27), ("keep/kept.dat", 80), ("new.dat", 2))]
  files.sort(key=lambda f: f["atime"])
  return {"files": files, "total": (4, 4000), "by": "atime", "directory": "/s", "time": datetime(2026, 12, 2, 9, 5), "error": "", "seconds": 3}


def test_scratch(check):
  now = time.time()
  r = result(now)
  rx, why = SV.exclude("/keep/")
  shown = SV.visible(r, rx)
  check("the exclude regex leaves files out", [r["files"][i]["path"] for i in shown] == ["/s/old.dat", "/s/near.dat", "/s/new.dat"] and why == "")
  check("…a bad one: said", SV.exclude("(")[0] is None and SV.exclude("(")[1].startswith("invalid exclude regex"))
  rows = SV.scratch_rows(r, shown, {0}, 30, now)
  check("rows: old red, near (the last fifth) yellow, the marked one", [x["level"] for x in rows] == ["red", "yellow", ""] and rows[0]["mark"] == "✓"
        and rows[0]["age"] == "90 d", rows)
  text, style = SV.status(r, shown, 30, now)
  check("status: counts, excluded, red", "4 files" in text and "1 of them excluded" in text and "1 not used for more than 30 days" in text
        and "1 close to it" in text and style == "bold red", text)
  check("days: a number, else 30", SV.days("12") == 12 and SV.days("x") == 30)
  title, message, button = SV.touch_question("touch-all", r, [], "/keep/")
  check("the question: all, except, the site's policy", "all 4 files of the user in /s except those matching /keep/" in message
        and "policy" in message and (title, button) == ("Touch files?", "Touch"))
  check("touch targets", SV.touch_targets("touch-selected", r, shown, {1, 2}) == ["/s/near.dat"] and SV.touch_targets("touch-all", r, shown, set()) == [])
  check("touched", SV.touched_text(None, "") == ("touched all files", "information") and SV.touched_text(3, "boom") == ("touched 3 files (errors: boom)", "warning"))
  check("the select hint: the terminal's keys, the web's controls", "Space" in SV.tip(SV.SELECT_FIRST) and "Space" not in SV.tip(SV.SELECT_FIRST, web=True))
