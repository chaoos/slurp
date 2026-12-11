"""The transfer wizard in the web UI (NiceGUI's simulated browser; this machine to this machine, a real check): the
terminal's wizard step by step (tests/ui/test_transfers_ui.py: test_wizard_and_tab): the five steps and what makes
each complete, Next with what is missing, the sources with what they hold, what goes where, the options, the check's
steps and the routes as they come, where it runs, the flow, the summary, Add (once), then Edit… with every step a
click away and Save; Cancel stops the check"""
import pytest

from transferkit import shown, to_transfers, until
from wizardkit import click, enter, files, opened, tabs, text_of, tip

pytest.importorskip("nicegui")


def test_a_new_transfer_step_by_step(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  monkeypatch.setenv("HOME", str(tmp_path))
  src, dst = files(tmp_path)
  tabs(core)
  async def scenario(user, server):
    from nicegui import ui
    from slurp import transferwizard as TW
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    answers = []
    w = await opened(user, core, answers)
    check("New transfer: the wizard, a dialog that closes only by its buttons or Esc", w is not None and w.dialog.value
          and w.dialog.props.get("no-backdrop-dismiss") is True and "Transfer data" in [e.text for e in w.dialog.descendants() if isinstance(e, ui.label)])
    check("the endpoints are in the snapshot while it is open (they follow the app)", core.transfers()["endpoints"] is not None
          and any(v[1] for v in core.transfer_viewers.values()), core.transfer_viewers)
    check("five steps", [b.button.text for b in w.goto] == ["1 Source", "2 Destination", "3 Options", "4 Route", "5 Summary"])
    check("a new transfer: the steps ahead cannot be jumped to, each says what comes first", not w.goto[0].button.props.get("outline")
          and all(not w.goto[i].button.enabled for i in range(1, 5)) and tip(w.goto[1]) == "first: add what to copy" and tip(w.goto[0]) == "", [tip(b) for b in w.goto])
    check("step 1: only its panel; Next waits for a source, its tooltip says so though it is disabled (a wrapper has it)",
          [box.visible for box in w.panels] == [True, False, False, False, False] and not w.next.button.enabled and tip(w.next) == "add what to copy"
          and w.next.tip.parent_slot.parent is w.next.wrap, tip(w.next))
    check("…Cancel and Next; no Back, Add or Save yet", w.next.wrap.visible and not w.back.visible and not w.add.wrap.visible and not w.save.wrap.visible)
    check("the source: an endpoint to choose, this machine first; the tabs with what each is", w.src_id == "local" and w.src_row["select"].value == "local"
          and list(w.src_row["select"].options.values()) == ["Local  (slurp's machine)", "daint  (ssh (cluster tab))", "jureca  (ssh (cluster tab): needs login)"],
          w.src_row["select"].options)
    check("…its state: connected, no Connect", text_of(w.src_row["state"]) == "● slurp's machine: connected (slurp's machine)" and not w.src_row["connect"].visible
          and not w.src_row["login"].visible, text_of(w.src_row["state"]))
    check("the destination starts on another endpoint", w.dst_id == "tab:daint", w.dst_id)
    check("no sources yet", text_of(w.src_paths) == "nothing yet: Browse… or type a path", text_of(w.src_paths))
    enter(w.src_path, "~/run42")
    ok = await until(core, lambda: w.paths == [str(src)])
    check("a path typed (~: your home), Enter: added, the field empty again; Next goes on", ok and w.src_path.value == "" and w.next.button.enabled and tip(w.next) == "", w.paths)
    ok = await until(core, lambda: "files" in text_of(w.src_paths), 15)
    check("…and what it holds: its size, files, folders", ok and f"{src}488.3 KiB · 2 files · 2 folders" == text_of(w.src_paths), text_of(w.src_paths))
    enter(w.src_path, str(src / "b.txt"))
    await until(core, lambda: "in all" in text_of(w.src_paths) and "counting" not in text_of(w.src_paths), 15)
    check("two sources: each, and in all", "5 Bytes · 1 file" in text_of(w.src_paths) and "in all488.3 KiB · 3 files · 2 folders" in text_of(w.src_paths), text_of(w.src_paths))
    check("…counted by the app on THAT end, each path once", [c[1:] for c in core.calls if c[0] == "wizard_count"] == [("local", [str(src)]), ("local", [str(src / "b.txt")])],
          [c for c in core.calls if c[0] == "wizard_count"])
    click(w.src_remove)
    check("Remove the last", w.paths == [str(src)] and "in all" not in text_of(w.src_paths))
    click(w.next)
    check("step 2: the destination; Back is there; Next waits for its end (daint is connected: for the folder)", w.step == 1 and w.panels[1].visible and not w.panels[0].visible
          and w.back.visible and not w.next.button.enabled and tip(w.next) == "the destination folder", tip(w.next))
    w.dst_row["select"].value = "local"
    await until(core, lambda: w.dst_id == "local", 2)
    w.dst_path.value = str(dst)
    ok = await until(core, lambda: w.dest_path == str(dst))
    check("the destination typed: what goes where; Next goes on", ok and w.dst_preview.text == f"What goes where:\n  run42  →  Local:{dst}/run42" and w.next.button.enabled,
          w.dst_preview.text)
    ok = await until(core, lambda: [b.text for b in w.dst_places.default_slot.children] != [])
    check("its places as buttons (its home at least); a click puts the folder into the field", ok and w.dst_places.default_slot.children[0].text == "Home")
    click(w.dst_places.default_slot.children[0])
    await until(core, lambda: w.dest_path == str(tmp_path))
    check("…there", w.dst_path.value == str(tmp_path) and w.dest_path == str(tmp_path), w.dest_path)
    w.dst_path.value = "~/dst"
    await until(core, lambda: w.dest_path == str(dst))
    check("the field keeps what was typed, the folder is where it means", w.dst_path.value == "~/dst" and w.dest_path == str(dst), w.dest_path)
    check("the steps: 1 can be gone back to, 3 is a click away, 4 and 5 not yet", [b.button.enabled for b in w.goto] == [True, True, True, True, False]
          and tip(w.goto[0]) == "go to this step" and tip(w.goto[4]).startswith("first: choose a route"), [tip(b) for b in w.goto])
    click(w.next)
    check("step 3: the options, as rsync has them (checksums, compression, a speed limit; no files at a time, no verify)", w.step == 2 and shown(w.checksum)
          and shown(w.compress) and shown(w.bwlimit) and not shown(w.transfers) and not shown(w.verify))
    check("…compression said to count only on the relay", "only on the relay" in text_of(w.compress_row), text_of(w.compress_row))
    w.bwlimit.value = "fast"
    check("a speed limit that is not a number: Next waits, and says so", not w.next.button.enabled and "speed limit" in tip(w.next), tip(w.next))
    w.bwlimit.value = ""
    w.checksum.value = True
    check("checksums: what each run then reads", w.checksum_note.visible and w.checksum_note.text.startswith("Each run reads all 0 Bytes on both sides"), w.checksum_note.text)
    w.checksum.value = False
    click(w.next)
    check("step 4: the route; the check starts", w.step == 3 and w.checking is not None and shown(w.check_spinner)
          and text_of(w.check_steps).strip() == "… starting the check …", text_of(w.check_steps))
    check("…every route is being checked", list(w.route.options.values())[0] == "… same filesystem: checking …" and w.route.value is None
          and not w.next.button.enabled and tip(w.next) == TW.NO_ROUTE, w.route.options)
    ok = await until(core, lambda: w.plan.get("done"), 40)
    check("the check, until it is done", ok and w.checking is None and not shown(w.check_spinner), w.plan)
    steps = text_of(w.check_steps)
    check("its steps as they came: rsync on both sides, the sources and the destination, what remains", "✓ rsync 3" in steps and "1 source" in steps
          and ("488.3 KiB in 2 files to copy" in steps or "500.0 KiB in 2 files" in steps), steps)
    label = w.route.options
    check("the routes as choices, with what the check found: the same filesystem passed, recommended",
          label["same-fs"].startswith("✓ same filesystem") and "(recommended)" in label["same-fs"] and label["relay"].startswith("✓ relay")
          and list(label) == ["same-fs", "direct-push", "direct-pull", "relay"], label)
    check("the recommended route chosen: Next", w.route.value == "same-fs" and w.next.button.enabled)
    check("a route that failed says why", label["direct-push"].startswith("✗ direct (source pushes): "), label["direct-push"])
    w.route.value = "direct-push"
    check("…and can be chosen all the same: Next (Run now checks first)", w.route.value == "direct-push" and w.next.button.enabled and shown(w.login_box), tip(w.next))
    w.route.value = "same-fs"
    check("where it runs: detached on the login node (this machine has no transfer partition)", w.runs_on.value == "detached"
          and list(w.runs_on.options) == ["detached"] and not shown(w.login_box) and not shown(w.job_box), w.runs_on.options)
    w.plan["routes"]["same-fs"]["runs_on"] = ["detached", "job"] # (as where the site has a transfer partition)
    w.route_changed()
    check("…a transfer job offered, where there is one; the one chosen stays", list(w.runs_on.options) == ["detached", "job"] and w.runs_on.value == "detached", w.runs_on.options)
    w.route.value = "relay"
    check("another route: its own choices (in slurp)", w.runs_on.value == "slurp" and list(w.runs_on.options.values())[0].startswith("in slurp ("), w.runs_on.options)
    check("…a sentence about it", w.route_note.text == "One end is the machine slurp runs on: this is a direct copy over slurp's SSH session.", w.route_note.text)
    w.route.value = "same-fs"
    check("the route back: a transfer job is the choice where there is one; it can still be changed", w.runs_on.value == "job" and shown(w.job_box))
    w.runs_on.value = "detached"
    check("…then no job's fields", w.runs_on.value == "detached" and not shown(w.job_box))
    flow = w.flow.content
    check("how the data flows: the two ends as boxes, the same filesystem on the arrow, rsync on the login node; the bandwidth measured, the estimate below",
          flow.count("Local") == 2 and "same filesystem" in flow and "(on the login node)" in flow and "/s" in flow
          and w.flow.estimate.text.startswith("⏱ about") and "in 2 files" in w.flow.estimate.text, (flow, w.flow.estimate.text))
    w.checksum.value = True
    check("checksums: the estimate says so", "with checksums" in w.flow.estimate.text, w.flow.estimate.text)
    w.checksum.value = False
    click(w.goto[2])
    check("a click on a step: there (the options, with the route's estimate)", w.step == 2 and w.options_flow.text.startswith("⏱ about"), w.options_flow.text)
    click(w.goto[4])
    summary = text_of(w.summary) + text_of(w.summary_tail)
    check("step 5: the summary: everything chosen, what happens if slurp closes", w.step == 4 and f"FromLocal  {src}" in summary and f"ToLocal  {dst}" in summary
          and "Routesame filesystem, detached on the cluster" in summary and "If slurp closes: It runs on Local" in summary and "Nothing is deleted" in summary
          and "did not pass" not in summary, summary)
    check("a name; the flow again", w.name.value == "run42 Local → Local" and "same filesystem" in w.summary_flow.content)
    check("the last buttons: Cancel, Back, Add (no Next, no Save)", w.add.wrap.visible and w.add.button.enabled and tip(w.add) == TW.ADD_TIP and w.back.visible
          and not w.next.wrap.visible and not w.save.wrap.visible)
    w.name.value = "my run"
    click(w.add)
    click(w.add) # (a second click while the first is on its way)
    ok = await until(core, lambda: answers)
    ts = core.manager.transfers
    check("Add: added once, not started; the wizard closes with its id (the caller opens its subtab)", ok and len(ts) == 1 and answers == [ts[0].id] and w.dialog.is_deleted
          and (ts[0].name, ts[0].state, ts[0].runs, ts[0].route, ts[0].runs_on) == ("my run", "new", [], "same-fs", "detached")
          and ts[0].source == {"endpoint": "local", "name": "Local", "paths": [str(src)], "tab": {"destination": None, "name": "Local"}}
          and ts[0].dest["path"] == str(dst) and ts[0].plan.get("done") and ts[0].log[-1][1] == "set up", (answers, ts and vars(ts[0])))
    await until(core, lambda: core.transfers()["endpoints"] is None, 2)
    check("…and the endpoints are no longer asked for", core.transfers()["endpoints"] is None and w.closed, core.transfer_viewers)
    # Edit… of it
    t = ts[0]
    w = await opened(user, core, answers, editing=t.id)
    labels = [e.text for e in w.dialog.descendants() if isinstance(e, ui.label)]
    check("Edit…: the same wizard on it: Cancel and Save, no Back, Next or Add; every step a click away", "Edit the transfer" in labels and w.save.wrap.visible
          and not w.back.visible and not w.next.wrap.visible and not w.add.wrap.visible and all(b.button.enabled for b in w.goto), labels)
    check("…as it is: its ends and paths, its route and where it runs (its check is not run again), Save at once", w.paths == [str(src)] and w.dst_path.value == str(dst)
          and w.route.value == "same-fs" and w.runs_on.value == "detached" and w.checking is None and w.save.button.enabled and tip(w.save) == TW.SAVE_TIP, tip(w.save))
    click(w.goto[4])
    check("…its name on the summary", w.step == 4 and w.name.value == "my run")
    w.name.value = "my run, renamed"
    click(w.goto[2])
    w.bwlimit.value = "x"
    check("something missing: Save waits and says which step", not w.save.button.enabled and tip(w.save) == "first: 3 Options: the speed limit: a number of MB/s (or empty)", tip(w.save))
    w.bwlimit.value = "12"
    click(w.goto[3])
    check("the route step of a transfer that was checked: what its check found, no new check", w.checking is None and "✓ rsync 3" in text_of(w.check_steps)
          and not any(c for c in core.calls if c[0] == "transfer_check"))
    click(w.save)
    ok = await until(core, lambda: len(answers) == 2)
    check("Save: its settings changed in place (its id, its state stay), nothing starts", ok and answers[-1] == t.id and len(core.manager.transfers) == 1
          and (t.name, t.options, t.state) == ("my run, renamed", {"bwlimit": "12"}, "new") and t.log[-1][1] == "settings changed", (t.name, t.options, t.log))
    # Cancel stops a check under way
    w = await opened(user, core, answers)
    enter(w.src_path, str(src))
    await until(core, lambda: w.paths)
    w.dst_row["select"].value = "local"
    w.dst_path.value = str(dst / "other")
    await until(core, lambda: w.dest_path)
    click(w.next); click(w.next); click(w.next)
    ok = await until(core, lambda: w.checking is not None and w.checking["stop"] is not None)
    stop = w.checking["stop"]
    check("a check under way", ok and w.step == 3 and not stop.is_set())
    emit_cancel = next(b for b in w.dialog.descendants() if isinstance(b, ui.button) and b.text == "Cancel")
    click(emit_cancel)
    ok = await until(core, lambda: len(answers) == 3)
    check("Cancel: nothing added, its check stopped", ok and answers[-1] is None and stop.is_set() and len(core.manager.transfers) == 1 and w.closed)
    await until(core, lambda: not core.manager.checking, 20)
    check("…what the check still says is dropped (the dialog is gone)", w.dialog.is_deleted)
    assert panel is not None
  simulate(core, scenario)
