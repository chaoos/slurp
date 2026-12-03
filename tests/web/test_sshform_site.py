"""From a site in the SSH form of the web UI (web/sshform.py, web/sitepick.py; NiceGUI's simulated browser): the
chooser of the site packs' clusters (its search with jülich, juelich and julich, the count line, how the chosen cluster
logs in and what it needs on the machine slurp runs on, Choose and Cancel), the fields a cluster fills in, the fields it
needs marked (yellow while empty, red after Add or Test, the hints, "Add anyway" and back), the jump host and the
command before the login that follow the user typed, Clear, a pack of the user's own, a cluster that is gone from the
packs. Against the app's own commands over the stand-in app; the packs are the real ones (built in, and one of the
test's in its XDG directory)."""
import os

import pytest

from endpointkit import button, by_testid, click, closed, dialogs, field, opened, seen, text_of, top, type_in
from nicekit import emit
from tabskit import came_through, said, ssh_home, until, with_tabs
from tabskit import opened as page
from test_sshform_page import fallback, full, labels, mark, options, result, start, tips

pytest.importorskip("nicegui")

from slurp import sshform as SF  # noqa: E402

DAINT = "cscs-alps/daint"
LAB = '''name = "Lab"
match = ["lab*"]
[login]
required = ["user", "jump"]
user_label = "your lab account"
pre_login = "labproxy -u {user}"
setup = "Once: ask the lab for an account; then labproxy runs in the login pane."
[[clusters]]
name = "lab1"
host = "lab1.example"
port = 2222
'''


def table_of(dialog):
  from nicegui import ui
  return next(e for e in dialog.descendants() if isinstance(e, ui.table))

def search_of(dialog):
  from nicegui import ui
  return next(e for e in dialog.descendants() if type(e) is ui.input)

def chosen(dialog):
  """The id of the row chosen in the chooser"""
  return [r["id"] for r in table_of(dialog).selected]

def info(dialog):
  return text_of(by_testid(dialog, "site-pick-info"))

async def info_of(core, dialog, site_id):
  """Wait for the chooser's box to say how that cluster logs in -> its text"""
  await until(core, lambda: by_testid(dialog, "site-pick-info").props.get("data-site") == site_id, 3)
  return info(dialog)

def which(monkeypatch, found):
  """The commands found on the machine slurp runs on, stood in for"""
  monkeypatch.setattr(SF.shutil, "which", lambda command: found.get(command))


def test_the_chooser_of_a_sites_cluster(check, core, monkeypatch, tmp_path):
  from nicegui import ui
  from test_pages import simulate
  from slurp.web import sshform
  ssh_home(tmp_path, monkeypatch)
  which(monkeypatch, {})
  with_tabs(core)
  total = len(SF.site_clusters())
  async def scenario(user, server):
    view = await page(user, server, core)
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    check("From a site: none chosen (said so), Choose… with how many there are; no Clear, no box yet", text_of(by_testid(form, "ssh-site")) == SF.NO_SITE
          and SF.SITE_LABEL in text_of(form) and tips(button(form, "Choose…")) == [SF.site_choose_tip(total)] and button(form, "Clear") is None
          and not by_testid(form, "ssh-site-info").visible, text_of(by_testid(form, "ssh-site")))
    click(button(form, "Choose…"))
    pick = await opened(user, core, 2)
    table = table_of(pick)
    check("the chooser: a dialog over the form, titled as the terminal's; it asks (its buttons and Esc close it)", pick is not form and form.value
          and text_of(pick).startswith(SF.SITE_TITLE) and pick.props.get("no-backdrop-dismiss") is True and "persistent" not in pick.props
          and labels(pick) == ["Cancel", "Choose"], labels(pick))
    check("its search says what it looks in, without the terminal's keys", search_of(pick).props["placeholder"] == "search: a cluster, a site, a host (e.g. daint, jülich, lumi, cineca)",
          search_of(pick).props["placeholder"])
    check("the columns: Cluster, Site, Host, Login, Pack", [c["label"] for c in table.columns] == ["Cluster", "Site", "Host", "Login", "Pack"], table.columns)
    sites = [r["site"] for r in table.rows]
    check("every cluster of the site packs, by site and name; the first one is chosen", len(table.rows) == total and sites == sorted(sites, key=str.lower)
          and chosen(pick) == [table.rows[0]["id"]] and button(pick, "Choose").enabled, (len(table.rows), chosen(pick)))
    check("the count line: how many, and where they come from", by_testid(pick, "site-pick-count").text
          == f"{total} of {total} clusters · from the site packs (built in, and yours in ~/.config/slurp/rules)", by_testid(pick, "site-pick-count").text)
    first = await info_of(core, pick, table.rows[0]["id"])
    check("how the chosen cluster logs in: asked of the app, said below the list", first.startswith(table.rows[0]["site"] + " (site pack "), first[:80])
    # ---- the search
    found = {}
    for word in ("jülich", "juelich", "julich", "JÜLICH"):
      type_in(search_of(pick), word)
      found[word] = [r["id"] for r in table.rows]
    check("jülich, juelich, julich: the same clusters (JSC's), whatever the case", found["jülich"] and all(i.startswith("juelich-") for i in found["jülich"])
          and len({tuple(v) for v in found.values()}) == 1, found)
    check("…the count says the match; the first match is chosen", by_testid(pick, "site-pick-count").text.startswith(f"{len(found['julich'])} of {total} clusters match julich · ")
          and chosen(pick) == found["julich"][:1], (by_testid(pick, "site-pick-count").text, chosen(pick)))
    type_in(search_of(pick), "cscs ela")
    check("each word must match: the cluster, its site, its host or its jump host", [r["cluster"] for r in table.rows] == ["Clariden", "Daint", "Eiger", "Santis"]
          and table.rows[1] == {"id": DAINT, "title": "Daint", "cluster": "Daint", "site": "CSCS Alps", "host": "daint.alps.cscs.ch", "login": "via ela.cscs.ch, cscs-key",
                                "pack": table.rows[1]["pack"]} and "(yours)" not in table.rows[1]["pack"], table.rows)
    emit(table, "rowClick", [{}, {"id": DAINT}, 0])
    text = await info_of(core, pick, DAINT)
    check("a click on a row chooses it (nothing is taken yet): its login below the list, in a page's words",
          chosen(pick) == [DAINT] and top(user) is pick and text.startswith("CSCS Alps (site pack ") and "built in): logs in through the jump host ela.cscs.ch with ~/.ssh/cscs-key; "
          "first cscs-key sign --headless on the machine slurp runs on, in the login's terminal (when a login without it fails). Fill in your CSCS username (User)." in text
          and "login pane" not in text, text)
    check("…what it needs on the machine slurp runs on: looked for there, not found: said with where to get it",
          "✖ cscs-key is not installed on the machine slurp runs on: https://docs.cscs.ch/access/ssh/" in text and "Once, before the first login:" in text, text)
    type_in(search_of(pick), "no such cluster")
    check("no match: said, nothing to choose", table.rows == [] and info(pick) == SF.NO_MATCH and not button(pick, "Choose").enabled
          and by_testid(pick, "site-pick-count").text.startswith(f"0 of {total} clusters match no such cluster"), (info(pick), by_testid(pick, "site-pick-count").text))
    click(button(pick, "Choose"))
    await until(core, lambda: False, 0.2)
    check("…Choose does nothing then", top(user) is pick)
    click(button(pick, "Cancel"))
    await closed(user, core, 1)
    check("Cancel: the form as it was", top(user) is form and text_of(by_testid(form, "ssh-site")) == SF.NO_SITE and field(form, "Host").value == "" and full(form).value is False)
    # ---- Choose
    which(monkeypatch, {"cscs-key": "/usr/bin/cscs-key"})
    click(button(form, "Choose…"))
    pick = await opened(user, core, 2)
    type_in(search_of(pick), "daint")
    check("a search with one match: it is chosen", chosen(pick) == [DAINT])
    click(button(pick, "Choose"))
    await closed(user, core, 1)
    await until(core, lambda: field(form, "Host").value, 3)
    values = {e.props.get("label"): e.value for e in form.descendants() if type(e) is ui.input}
    check("Choose: the cluster's login fills in the form (the full settings, open now; the command before the login with its checkbox); the user is yours to fill in",
          values == {"Name": "daint", "SSH destination": "", "Host": "daint.alps.cscs.ch", "User": "", "Port": "", "Jump hosts": "ela.cscs.ch",
                     "Identity files": "~/.ssh/cscs-key", "Run before login": "cscs-key sign --headless"} and fallback(form).value is True and full(form).value is True
          and options(form).value == "", values)
    box = by_testid(form, "ssh-site-info")
    check("…From a site says which; its box: the login, what was found on the machine slurp runs on; Clear is there", text_of(by_testid(form, "ssh-site")) == "Daint · CSCS Alps"
          and box.visible and "✔ cscs-key: /usr/bin/cscs-key" in text_of(box) and "in the login's terminal" in text_of(box) and "login pane" not in text_of(box)
          and seen(button(form, "Clear"), form) and tips(button(form, "Clear")) == [SF.SITE_CLEAR_TIP], text_of(box))
    check("…the user's field says whose", field(form, "your CSCS username") is field(form, "User"), field(form, "User").props)
    click(button(form, "Choose…"))
    pick = await opened(user, core, 2)
    check("Choose… again: the cluster chosen before is the one chosen", chosen(pick) == [DAINT], chosen(pick))
    click(button(pick, "Cancel"))
    await closed(user, core, 1)
    click(button(form, "Cancel"))
    await task
  simulate(core, scenario)


def test_what_a_site_needs(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  from slurp.web import sshform
  home = ssh_home(tmp_path, monkeypatch)
  which(monkeypatch, {})
  with_tabs(core)
  async def choose(site_id):
    return site_id
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "w1")
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    type_in(field(form, "User"), "early") # (typed before a site is chosen: it stays, and the site's jump host has it)
    monkeypatch.setattr(sshform, "choose_site", lambda view, clusters, chosen=None: choose(DAINT))
    click(button(form, "Choose…"))
    await until(core, lambda: mark(form, "Identity files")[0], 3)
    check("a user typed before the site was chosen stays; the jump host has it", field(form, "User").value == "early" and field(form, "Jump hosts").value == "early@ela.cscs.ch")
    type_in(field(form, "Name"), "daint2") # (the site's name is another tab's here)
    check("the site's identity file is not on the machine slurp runs on: red at once, with what is wrong", mark(form, "Identity files") == (
      "missing", "↑ ~/.ssh/cscs-key does not exist on the machine slurp runs on"), mark(form, "Identity files"))
    type_in(field(form, "User"), "me")
    await until(core, lambda: field(form, "Jump hosts").value == "me@ela.cscs.ch", 3)
    check("the user typed: the site's jump host follows it (also one typed before the site was chosen)", field(form, "Jump hosts").value == "me@ela.cscs.ch", field(form, "Jump hosts").value)
    type_in(field(form, "User"), "")
    await until(core, lambda: mark(form, "User")[0] and field(form, "Jump hosts").value == "ela.cscs.ch", 3)
    check("the user emptied: a field the site needs, yellow while empty (no hint yet); the jump host without a user",
          mark(form, "User") == ("required", "") and "var(--s-warn)" in field(form, "User").style["outline"] and field(form, "Jump hosts").value == "ela.cscs.ch", mark(form, "User"))
    check("…the fields it does not need are not marked", all(mark(form, label) == ("", "") for label in ("Host", "Port", "Jump hosts", "Run before login")))
    (home / ".ssh" / "cscs-key").write_text("PRIVATE KEY CONTENT (never shown)\n")
    type_in(field(form, "Identity files"), "")
    await until(core, lambda: mark(form, "Identity files")[0] == "required", 3)
    check("the identity files emptied (the site logs in with a key only): yellow", mark(form, "Identity files") == ("required", ""), mark(form, "Identity files"))
    # ---- Add with fields the site needs
    click(button(form, "Add"))
    await until(core, lambda: result(form), 3)
    check("Add without them: they turn red, each with what to fill in below it", mark(form, "User") == ("missing", "↑ fill in your CSCS username: CSCS Alps needs it")
          and mark(form, "Identity files") == ("missing", "↑ fill in the private key whose public half you registered at CSCS Alps (Browse… finds it): it logs in with a key only")
          and "var(--s-err)" in field(form, "User").style["outline"], (mark(form, "User"), mark(form, "Identity files")))
    check("…said in the form, nothing added; the buttons say \"… anyway\"", result(form) == "Add: fill in the user; fill in the identity files (marked red). Add anyway: press it again"
          and labels(form)[-3:] == ["Test anyway", "Cancel", "Add anyway"] and len(core.rows) == 3 and top(user) is form, (result(form), labels(form)))
    type_in(field(form, "Identity files"), "~/.ssh/cscs-key")
    await until(core, lambda: not mark(form, "Identity files")[0], 3)
    check("one of them filled in: its mark goes; the other stays red, the buttons stay", mark(form, "Identity files") == ("", "") and mark(form, "User")[0] == "missing"
          and labels(form)[-1] == "Add anyway", (mark(form, "User"), labels(form)))
    type_in(field(form, "User"), "m")
    type_in(field(form, "User"), "me")
    await until(core, lambda: labels(form)[-1] == "Add" and field(form, "Jump hosts").value == "me@ela.cscs.ch", 3)
    check("all filled in: no marks, the buttons as they were; the jump host followed the typing to its end", mark(form, "User") == ("", "") and labels(form)[-3:] == ["Test", "Cancel", "Add"]
          and field(form, "Jump hosts").value == "me@ela.cscs.ch", (labels(form), field(form, "Jump hosts").value))
    type_in(field(form, "User"), "")
    await until(core, lambda: mark(form, "User")[0], 3)
    check("emptied again: yellow, red only after the next Add or Test", mark(form, "User") == ("required", ""), mark(form, "User"))
    click(button(form, "Test"))
    await until(core, lambda: result(form), 3)
    check("Test without it: red, said as Test's, \"Test anyway\"", mark(form, "User")[0] == "missing" and result(form) == "Test: fill in the user (marked red). Test anyway: press it again"
          and labels(form)[-3:] == ["Test anyway", "Cancel", "Add anyway"], (result(form), labels(form)))
    # ---- a jump host changed by hand does not follow
    type_in(field(form, "User"), "me")
    await until(core, lambda: field(form, "Jump hosts").value == "me@ela.cscs.ch", 3)
    type_in(field(form, "Jump hosts"), "other@gateway.example")
    type_in(field(form, "User"), "you")
    await until(core, lambda: False, 0.5)
    check("a jump host changed by hand stays as typed when the user changes", field(form, "Jump hosts").value == "other@gateway.example", field(form, "Jump hosts").value)
    type_in(field(form, "Jump hosts"), "you@ela.cscs.ch")
    type_in(field(form, "User"), "me")
    await until(core, lambda: field(form, "Jump hosts").value == "me@ela.cscs.ch", 3)
    # ---- Clear
    type_in(field(form, "User"), "")
    await until(core, lambda: mark(form, "User")[0], 3)
    click(button(form, "Clear"))
    await until(core, lambda: not mark(form, "User")[0], 3)
    check("Clear: no site (said so), its box and Clear gone; the fields stay as filled in; nothing is needed any more", text_of(by_testid(form, "ssh-site")) == SF.NO_SITE
          and not by_testid(form, "ssh-site-info").visible and button(form, "Clear") is None and field(form, "Host").value == "daint.alps.cscs.ch"
          and mark(form, "User") == ("", ""), (text_of(by_testid(form, "ssh-site")), mark(form, "User")))
    type_in(field(form, "User"), "x")
    await until(core, lambda: False, 0.4)
    check("…the jump host follows no user any more", field(form, "Jump hosts").value == "ela.cscs.ch", field(form, "Jump hosts").value)
    # ---- Add of a site's cluster
    click(button(form, "Choose…"))
    await until(core, lambda: text_of(by_testid(form, "ssh-site")) != SF.NO_SITE, 3)
    type_in(field(form, "User"), "me")
    await until(core, lambda: field(form, "Jump hosts").value == "me@ela.cscs.ch", 3)
    click(button(form, "Add"))
    await until(core, lambda: result(form), 3)
    check("the name the site fills in is another tab's: said, the form stays", result(form) == "a tab is called daint already" and top(user) is form, result(form))
    type_in(field(form, "Name"), "daint2")
    await until(core, lambda: False, 0.4)
    click(button(form, "Add"))
    uid = await task
    cluster = core.clusters[uid]
    check("Add: the tab with the site's settings", cluster.ssh == {"name": "daint2", "host": "daint.alps.cscs.ch", "user": "me", "jump": "me@ela.cscs.ch", "identities": ["~/.ssh/cscs-key"]}
          and cluster.pre_login == "cscs-key sign --headless" and cluster.pre_login_fallback is True and cluster.name == "daint2", (cluster.ssh, cluster.name))
    check("…every view sees its command before the login, and who added it", "added from a browser (through web link w1): ssh me@daint.alps.cscs.ch through me@ela.cscs.ch with ~/.ssh/cscs-key; "
          "Run before login: cscs-key sign --headless (only when the login fails without it)" in said(core)[-1], said(core)[-1])
  simulate(core, scenario)


def test_a_pack_of_your_own_and_a_cluster_that_is_gone(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  from slurp.web import sshform
  ssh_home(tmp_path, monkeypatch)
  which(monkeypatch, {})
  rules = os.path.join(os.environ["XDG_CONFIG_HOME"], "slurp", "rules")
  os.makedirs(rules)
  with open(os.path.join(rules, "lab.toml"), "w") as f:
    f.write(LAB)
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    click(button(form, "Choose…"))
    pick = await opened(user, core, 2)
    type_in(search_of(pick), "lab1")
    table = table_of(pick)
    check("a cluster of your own pack: in the list, said to be yours", [(r["id"], r["cluster"], r["site"], r["host"], r["login"], r["pack"]) for r in table.rows]
          == [("lab/lab1", "lab1", "Lab", "lab1.example", "direct, labproxy", "- (yours)")], table.rows)
    text = await info_of(core, pick, "lab/lab1")
    check("…its box warns of what it fills in (its command runs on the machine slurp runs on), and says a pack's own text in a page's words too",
          "From your own pack: check what it fills in (its command is run on the machine slurp runs on)." in text and "yours): logs in directly; first labproxy -u {user} on the "
          "machine slurp runs on, in the login's terminal (before every login). Fill in your lab account (User)." in text
          and "then labproxy runs in the login's terminal." in text, text)
    click(button(pick, "Choose"))
    await closed(user, core, 1)
    await until(core, lambda: mark(form, "User")[0], 3)
    check("chosen: its port, its command before the login (every login: the checkbox off); the fields it needs are yellow", field(form, "Port").value == "2222"
          and field(form, "Run before login").value == "labproxy -u {user}" and fallback(form).value is False and mark(form, "User") == ("required", "")
          and mark(form, "Jump hosts") == ("required", "") and field(form, "your lab account") is field(form, "User"), mark(form, "Jump hosts"))
    type_in(field(form, "User"), "a b")
    await until(core, lambda: "a b" in field(form, "Run before login").value, 3)
    check("its command before the login wants the user: it follows the user typed (quoted: one word of the shell)", field(form, "Run before login").value == "labproxy -u 'a b'",
          field(form, "Run before login").value)
    type_in(field(form, "User"), "me")
    await until(core, lambda: field(form, "Run before login").value == "labproxy -u me" and not mark(form, "User")[0], 3)
    click(button(form, "Add"))
    await until(core, lambda: result(form), 3)
    check("Add without the jump host it needs: said with its own words", result(form) == "Add: fill in the jump host (marked red). Add anyway: click it again"
          and mark(form, "Jump hosts") == ("missing", "↑ fill in the jump host: Lab needs it"), (result(form), mark(form, "Jump hosts")))
    # ---- the pack goes while the form is open
    os.remove(os.path.join(rules, "lab.toml"))
    click(button(form, "Choose…"))
    pick = await opened(user, core, 2)
    type_in(search_of(pick), "lab1")
    text = await info_of(core, pick, "lab/lab1")
    check("a cluster that is not in the packs any more (its pack was removed meanwhile): said in the chooser's box", text == "that cluster is not in the site packs (any more)", text)
    click(button(pick, "Choose"))
    await closed(user, core, 1)
    await until(core, lambda: "site packs" in result(form), 3)
    check("…chosen all the same: said in the form, which stays as it was", result(form) == "that cluster is not in the site packs (any more)" and field(form, "Port").value == "2222"
          and text_of(by_testid(form, "ssh-site")) == "lab1 · Lab", result(form))
    click(button(form, "Cancel"))
    await task
    # ---- no packs
    monkeypatch.setattr(SF, "site_clusters", lambda: [])
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    check("no cluster in the site packs (or they cannot be read): the form opens without From a site", by_testid(form, "ssh-site") is None and labels(form) == ["Browse…", "Test", "Cancel", "Add"]
          and dialogs(user) == [form], labels(form))
    click(button(form, "Cancel"))
    await task
  simulate(core, scenario)
