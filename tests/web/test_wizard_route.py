"""The route step of the transfer wizard in the web UI (NiceGUI's simulated browser): a transfer job with its accounts,
sbatch --test-only and the node check (refused: said, Next goes on: Run now checks again), its fields as Slurm takes
them; how a direct route logs in (by itself, the temporary key, your login now: Log in now…, then checked again);
Save looks again (a transfer that runs by now, one deleted meanwhile: said, the wizard stays), a name that is none"""
import pytest

from transferkit import shown, to_transfers, until
from wizardkit import at_route, button, click, files, opened, tabs, text_of, tip

pytest.importorskip("nicegui")


def test_a_transfer_job_its_accounts_and_its_tests(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  from slurp import transferwizard as TW
  from slurp.transfer.manager import Manager
  monkeypatch.setenv("HOME", str(tmp_path))
  src, dst = files(tmp_path)
  local, daint, jureca = tabs(core)
  tests, probes, answers = [], [], {}
  def test_job(manager, t, route, done):
    tests.append((route, dict(t.options)))
    done((True, "Job 1 to start at 2026-11-18T14:00:00 in partition xfer") if t.options.get("account") == "g1" else
         (False, "error: Batch job submission failed: Invalid account or account/partition combination specified"))
  def probe_node(manager, t, route, partition, account, done):
    probes.append((route, partition, account))
    answers[(partition, account)] = done
  monkeypatch.setattr(Manager, "test_job", test_job)
  monkeypatch.setattr(Manager, "probe_node", probe_node)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    local.accounts = ["g1", "g2"]
    w = await at_route(user, core, src, dst)
    w.plan["routes"]["same-fs"]["runs_on"] = ["detached", "job"] # (as where the site has a transfer partition)
    w.route_changed()
    w.partition.value = "xfer"
    w.runs_on.value = "job"
    check("as a transfer job: its partition, time limit (a day), account; the next job submitted when the time ends", shown(w.job_box) and w.time.value == "24:00:00"
          and w.resubmit.value is True and w.resubmit.text == TW.RESUBMIT_LABEL)
    check("your accounts there: a list to choose from (no field to type)", w.account_list.visible and w.account_list.enabled and not w.account.visible
          and w.account_list.options == ["g1", "g2"], w.account_list.options)
    check("no account: Next asks for one", not w.next.button.enabled and tip(w.next) == "the account of the job (one of yours on Local)", tip(w.next))
    w.account_list.value = "g2"
    ok = await until(core, lambda: tests and tests[-1][1].get("account") == "g2" and "sbatch" in w.job_test.text, 4)
    check("an account picked: in the field; a moment later the job's script is tested (sbatch --test-only), as the route would submit it", ok and w.account.value == "g2"
          and tests[-1] == ("same-fs", {"partition": "xfer", "time": "24:00:00", "account": "g2", "resubmit": True}), tests)
    check("refused: Slurm's error, in red; Next goes on (a warning: Run now submits and says it again)", w.job_test.text.startswith("✗ sbatch --test-only: error: Batch job")
          and "Invalid account" in w.job_test.text and "text-red-8" in w.job_test.classes and w.next.button.enabled and not shown(w.job_test_spinner), w.job_test.text)
    w.account_list.value = "g1"
    ok = await until(core, lambda: w.job_test.text.startswith("✓"), 4)
    check("another account: tested again, accepted: when and where", ok and "to start at" in w.job_test.text and "text-green-8" in w.job_test.classes
          and w.next.button.enabled, w.job_test.text)
    before = len(tests)
    w.account_list.value = "g2"
    await until(core, lambda: w.job_test.text.startswith("✗"), 4)
    check("one tested before: its result again, not asked again", len(tests) == before, tests)
    w.partition.value = "xfer; rm -rf ~"
    check("a partition that is no word Slurm takes: Next waits and says so; nothing is asked of the cluster with it", not w.next.button.enabled
          and tip(w.next) == TW.PARTITION_WHY, tip(w.next))
    await until(core, lambda: False, 1.3)
    check("…no test, no node check with it", len(tests) == before and probes == [], (tests, probes))
    w.partition.value = "xfer"
    w.time.value = "two days"
    check("a time limit that is none", not w.next.button.enabled and tip(w.next) == TW.TIME_WHY, tip(w.next))
    w.time.value = " "
    check("no time limit", tip(w.next) == "the time limit of the job", tip(w.next))
    w.time.value = "24:00:00"
    check("as it was: Next", w.next.button.enabled)
    click(w.next)
    summary = text_of(w.summary)
    check("the summary: the job, its partition and time, then the next one; the estimate with the queue", w.step == 4
          and "Routesame filesystem, as a transfer job (xfer, 24:00:00, then the next one)" in summary and "(plus the time it waits in the queue)" in summary
          and "It runs as a Slurm job on Local" in text_of(w.summary_tail), summary)
    click(w.back)
    # a direct route as a job: the login checked from a node of the partition
    w.plan["routes"]["direct-push"] = {"ok": True, "login": "own", "rate": 2 ** 20, "estimate": [8, 16], "runs_on": ["detached", "job"]}
    w.show_plan()
    w.route.value = "direct-push"
    w.runs_on.value = "job"
    ok = await until(core, lambda: probes == [("direct-push", "xfer", "g2")], 3)
    check("a direct route that passed, as a transfer job: its login is checked from a node of the partition (srun)", ok and shown(w.node_check_spinner)
          and w.node_check.text == "checking the login from a node of xfer (srun) …", (probes, w.node_check.text))
    answers[("xfer", "g2")]((False, "nid001 cannot log in to Local: Permission denied (publickey)"))
    ok = await until(core, lambda: w.node_check.text.startswith("✗"), 3)
    check("refused there: said, in red; Next goes on (Run now checks again)", ok and "Permission denied" in w.node_check.text and "text-red-8" in w.node_check.classes
          and not shown(w.node_check_spinner) and w.next.button.enabled, w.node_check.text)
    w.account_list.value = "g1"
    await until(core, lambda: ("direct-push", "xfer", "g1") in probes, 4)
    answers[("xfer", "g1")]((None, "no node of xfer was free within a minute: the login is not checked there"))
    ok = await until(core, lambda: w.node_check.text.startswith("ⓘ"), 3)
    check("no node free: it could not check there, said", ok and "not checked there" in w.node_check.text and w.next.button.enabled, w.node_check.text)
    w.partition.value = ""
    await until(core, lambda: w.node_check.text.startswith("ⓘ no partition"), 3)
    check("no partition: not checked on a node of it", w.node_check.text == "ⓘ no partition: the login is not checked on a node of it", w.node_check.text)
    local.accounts = []
    w.facts.clear()
    w.account.value = ""
    await w.facts_of("local")
    w.route_changed()
    check("no accounts known there: a field to type one, none needed", w.account.visible and not w.account_list.visible and w.next.button.enabled)
  simulate(core, scenario)


def test_how_a_direct_route_logs_in(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  from slurp.web import transfer_login
  monkeypatch.setenv("HOME", str(tmp_path))
  src, dst = files(tmp_path)
  tabs(core)
  logins, checks = [], []
  async def log_in(view, transfer):
    logins.append(transfer)
    return True
  monkeypatch.setattr(transfer_login, "log_in", log_in)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    w = await at_route(user, core, src, dst)
    real = core.transfer_check
    async def transfer_check(draft, report, done):
      checks.append((draft.route, dict(draft.options)))
      return await real(draft, report, done)
    monkeypatch.setattr(core, "transfer_check", transfer_check, raising=False)
    check("no login choice for a route that is not direct", w.route.value == "same-fs" and not shown(w.login_box))
    w.plan["routes"]["direct-push"] = {"ok": False, "why": "Permission denied (publickey,keyboard-interactive)", "keyable": True, "askable": True,
                                       "rrsync": True, "runs_on": ["detached", "job"]}
    w.show_plan()
    check("a route that logs in only with the key or your login: said on its choice", w.route.options["direct-push"] ==
          "! direct (source pushes): logs in only with the temporary key or your login (below) · Permission denied (publickey,keyboard-interactive)", w.route.options)
    w.route.value = "direct-push"
    labels = w.login.options
    check("a direct route: how it logs in, with the names; by itself did not work (why)", shown(w.login_box) and list(labels) == ["own", "key", "you"]
          and labels["own"] == "Local logs in to Local by itself (its own keys or settings)  ✗ Permission denied (publickey,keyboard-interactive)"
          and labels["key"].startswith("with a temporary key: slurp makes it on Local") and labels["you"].startswith("with your login now: you answer what Local asks"), labels)
    check("the key is the choice: what it means, kept to the destination's folder with rrsync", w.login.value == "key" and shown(w.key_warning)
          and w.key_warning.text.startswith("⚠ slurp makes a key pair on Local") and f"the key may only write to {dst}" in w.key_warning.text
          and not shown(w.login_row), w.key_warning.text)
    check("…on the flow: pushed with the key", "push · key" in w.flow.content and shown(w.flow.login), (w.flow.content, text_of(w.flow.login)))
    check("…as a transfer job where there is one; a sentence about the route", list(w.runs_on.options) == ["detached", "job"]
          and w.route_note.text == "rsync runs on Local and logs in to the other cluster (with a temporary key).", w.route_note.text)
    w.login.value = "you"
    check("your login now: what it means; not as a transfer job; Log in now…, not open yet", w.key_warning.text.startswith("You answer what Local asks in a terminal on Local")
          and list(w.runs_on.options) == ["detached"] and shown(w.login_row) and w.login_state.text.startswith("not open yet: Log in now")
          and "text-amber-9" in w.login_state.classes, (w.runs_on.options, w.login_state.text))
    click(w.goto[4])
    summary = text_of(w.summary)
    check("the summary says who logs in and how", "LoginLocal logs in with your login now" in summary, summary)
    click(w.goto[3])
    before = len(checks)
    click(button(w.dialog, "Log in now…"))
    ok = await until(core, lambda: len(checks) > before and w.plan.get("done"), 40)
    check("Log in now…: your login for the wizard's draft (its id, its route, your login), then the route is checked again (through it)", ok and len(logins) == 1
          and (logins[0].id, logins[0].route, logins[0].options) == (w.tid, "direct-push", {"login": "you"}) and checks[-1] == ("direct-push", {"login": "you"}), (logins, checks))
    w.plan["routes"]["direct-push"] = {"ok": True, "login": "you", "rate": 2 ** 20, "estimate": [8, 16]}
    w.show_plan()
    check("the check logged in through it: open", w.login_state.text == "✓ open (the check logged in through it)" and "text-green-8" in w.login_state.classes
          and w.login.value == "you", w.login_state.text)
    w.login.value = "own"
    check("by itself: no warning", not shown(w.key_warning) and not shown(w.login_row) and w.key_warning.text == "")
  simulate(core, scenario)


def test_save_looks_again_and_a_name_that_is_none(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  from slurp.transfer import manager as MG
  monkeypatch.setenv("HOME", str(tmp_path))
  src, dst = files(tmp_path)
  local, daint, jureca = tabs(core)
  done = {"done": True, "steps": {}, "routes": {"same-fs": {"ok": True}}, "recommended": "same-fs"}
  t = core.transfer("mine", local, local, paths=[str(src)], path=str(dst), route="same-fs", runs_on="detached", plan=done)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    answers = []
    w = await opened(user, core, answers, editing=t.id)
    check("Edit…: Save at once", w.save.button.enabled and w.route.value == "same-fs")
    w.checksum.value = True
    t.state = "running" # (another view started it meanwhile)
    core.manager.changed(t)
    click(w.save)
    await user.should_see(MG.RUNNING)
    check("it runs by now: not saved, said (the terminal's words); the wizard stays as it is", answers == [] and w.dialog.value and not w.dialog.is_deleted
          and t.options == {} and w.checksum.value is True, (answers, t.options))
    t.state = "paused"
    core.manager.changed(t)
    w.name.value = "x" * 201
    click(w.save)
    await user.should_see("the name of the transfer: a line of text")
    check("a name that is none (too long): said before it is sent, the wizard stays", answers == [] and w.dialog.value and t.name == "mine")
    w.name.value = "mine, changed"
    core.manager.delete_transfer(t.id)
    click(w.save)
    await user.should_see(MG.GONE)
    check("it was deleted meanwhile: not put back, said; the wizard stays", answers == [] and w.dialog.value and core.manager.get(t.id) is None)
    click(button(w.dialog, "Cancel"))
    await until(core, lambda: answers == [None])
    check("Cancel", answers == [None])
    missing = []
    from slurp.web.transferwizard import open_wizard
    from transferkit import view_of
    from nicegui import background_tasks
    async def ask():
      missing.append(await open_wizard(view_of(user), editing=t.id))
    background_tasks.create(ask(), name="wizard", context=view_of(user).client)
    await until(core, lambda: missing)
    await user.should_see("this transfer was deleted")
    check("Edit… of one that is gone: said, no wizard", missing == [None])
  simulate(core, scenario)
