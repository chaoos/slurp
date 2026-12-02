"""clusterinfo (neutral, both frontends): Health's sections as rows of parts, the same the terminal's grid shows, its
title and its health; the old names stay importable from the terminal's module"""
import collections
import types
from datetime import datetime

from slurp import clusterinfo as CI


def info(**kw):
  i = {"facts": None, "errors": [], "time": datetime(2026, 12, 2, 10, 11, 12), "failed": False, "slurm": "23.11.4", "nodes": 20,
       "states": collections.Counter({"allocated": 8, "mixed": 5, "idle": 5, "down": 1, "drained": 1}),
       "flags": collections.Counter({"not responding": 1}),
       "partitions": [{"name": "normal*", "avail": "up", "alloc": "8", "idle": "5", "other": "2", "total": "15", "limit": "1-00:00:00"},
                      {"name": "debug", "avail": "down", "alloc": "0", "idle": "0", "other": "5", "total": "5", "limit": "30:00"}],
       "reasons": [{"reason": "bad gpu", "state": "drained", "count": "1", "nodes": "n07", "since": "2026-12-01T10:00:00"}],
       "jobs": collections.Counter({"RUNNING": 5, "PENDING": 3}), "job_nodes": collections.Counter({"RUNNING": 10, "PENDING": 4}),
       "pending_reasons": collections.Counter({"Priority": 3}), "reservations": []}
  i.update(kw)
  return i

def plain(parts):
  return "".join(t for t, _ in parts)

def rows_text(sections):
  out = []
  for s in sections:
    out.append(f"# {s['title']}")
    for row in s["rows"]:
      out.append(f"{plain(row[1])} | {plain(row[2])}" if row[0] == "row" else " ".join(c for c, _ in row[1]) + " / "
                 + " ; ".join(" ".join(plain(c) for c in cells) for cells in row[2]))
  return "\n".join(out)


def test_the_sections(check):
  sections = CI.info_sections(info())
  text = rows_text(sections)
  check("the terminal's sections in its order: Health, Occupancy, Partitions (no reservations, no facts: no topology)",
        [s["title"] for s in sections] == ["Health", "Occupancy", "Partitions"], [s["title"] for s in sections])
  check("health: the states and flags with their colours, the reasons", "down | 1 node" in text and "not responding | 1 node" in text
        and "drained | 1 node (n07): bad gpu  since 2026-12-01 10:00:00" in text, text)
  health = sections[0]["rows"]
  check("…down red, drained yellow", ("row", [("down", "")], [("1 node", "red")]) in health and ("row", [("drained", "")], [("1 node", "yellow")]) in health)
  check("occupancy", "Nodes | 20 in total" in text and "in use | 13 (65%): 8 allocated, 5 partly (mixed)" in text and "free | 5 idle" in text
        and "Jobs | 5 running on 10 nodes, 3 pending asking for 4 nodes" in text and "pending because | Priority 3" in text, text)
  table = sections[2]["rows"][0]
  check("partitions: a table, numbers right, a partition not up in red", table[0] == "table" and ("allocated", "right") in table[1]
        and table[2][1][1] == [("down", "red")], table)
  only = CI.info_sections(info(), ("occupancy",))
  check("only the sections asked for", [s["title"] for s in only] == ["Occupancy"])
  failing = CI.info_sections(info(errors=["sinfo -h -R: boom"]))
  check("the errors: red rows of the last section", failing[-1]["rows"][-1] == ("row", [("error", "red")], [("sinfo -h -R: boom", "")]))
  check("…none asked: a section without a title", CI.info_sections(info(errors=["x"]), ())[0]["title"] == "")


def test_topology_and_the_guides(check):
  p = types.SimpleNamespace(name="normal", default=True, cpus=128, sockets=2, cores=64, threads=1, gpus=0, mem_mb=256000, exclusive=False)
  facts = types.SimpleNamespace(partitions={"normal": p}, site={"numa_domains": 8})
  sections = CI.info_sections(info(facts=facts))
  check("the node topology from the facts", sections[-1]["title"] == "Node topology" and "128" in rows_text(sections[-1:]), rows_text(sections))
  check("…its pointer to the guides: the terminal's key, the web's menu", plain(sections[-1]["rows"][-1][2]) == "NUMA placement: the guides (F1)"
        and plain(CI.info_sections(info(facts=facts), web=True)[-1]["rows"][-1][2]) == "NUMA placement: the guides (Guides in the ☰ menu)")


def test_title_and_health(check):
  up = [dict(p, avail="up") for p in info()["partitions"]]
  check("the title after the name: health, as of", plain(CI.title_parts(info(partitions=up), False)) == " · ● degraded: 3 of 20 nodes not usable · as of 10:11:12",
        CI.title_parts(info(partitions=up), False))
  check("…loading", plain(CI.title_parts(None, True)) == " · loading …")
  check("health parts coloured by level", CI.health_parts(info(partitions=up)) == [("● degraded: 3 of 20 nodes not usable", "bold yellow")])
  check("failed: said in red", CI.failed_parts(info(failed=True, errors=["e1", "e2"])) == [("Could not query the cluster:\ne1\ne2", "red")])


def test_the_terminal_keeps_its_names(check):
  from slurp.ui.screens import clusterinfo as T
  check("cluster_info, cluster_health, HEALTH_STYLES, nodes_text, info_grid from the terminal's module",
        T.cluster_info is CI.cluster_info and T.cluster_health is CI.cluster_health and T.nodes_text(2) == "2 nodes" and callable(T.info_grid))
  from rich.console import Console
  c = Console(width=200, record=True, file=open("/dev/null", "w"))
  c.print(T.info_grid(info()))
  text = c.export_text()
  check("the terminal's grid shows the sections", "Health" in text and "13 (65%)" in text and "normal*" in text and "Priority 3" in text, text)
