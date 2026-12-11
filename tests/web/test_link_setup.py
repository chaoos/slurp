"""The setup of a link in the web UI (web/linksetup.py; NiceGUI's simulated browser), for a shell and a drive (a web
link: test_link_setup_web.py): what the terminal's setup has (the relay choices and the rows of each, the box that says
what the relay means and what is wrong with it, typing a choice into the custom field, Logins, Expires after, a
password or a key, a drive read only), what it refuses said in the dialog, which stays open with what was typed, Create
link (once, also clicked twice) and then the link's window (part C's, stood in for). Against the app's own commands over
a real ShareManager whose links start nothing (fake_links.py)."""
import asyncio

import pytest

from endpointkit import button, by_testid, click, closed, dialogs, field, opened, seen, text_of, top, type_in
from weblinkkit import came_through, notes, until, with_tabs
from weblinkkit import opened as page

pytest.importorskip("nicegui")
pytest.importorskip("asyncssh")

from slurp import linkview as LV  # noqa: E402

KEEP = "no-backdrop-dismiss"
where_opened = [] # the page each window was opened in (the windows fixture's stand-in)


@pytest.fixture
def windows(monkeypatch):
  """The links whose window was opened after Create link (part C's open_link, stood in for)"""
  from slurp.web import linkwindow
  seen_ids = []
  async def open_link(view, link_id):
    from nicegui import ui
    where_opened.append(ui.context.client) # (the page it would build its dialog in)
    seen_ids.append(link_id)
  monkeypatch.setattr(linkwindow, "open_link", open_link)
  return seen_ids

def start(view, kind, uid=None, **what):
  """open_setup as a click's handler runs it: a task in the page -> it (its result: the link's id, or None)"""
  from nicegui import background_tasks
  from slurp.web import linksetup
  return background_tasks.create(linksetup.open_setup(view, kind, uid, **what), name="a link's setup", context=view.client)

def marked(box, marker):
  return next(e for e in box.descendants() if marker in e._markers)

def relays(dialog):
  return marked(dialog, "link-relay")

def warning(dialog):
  """(the text of the box, the classes of its texts, whether its border says a third party's relay)"""
  box = by_testid(dialog, "link-setup-warning")
  labels = list(box.default_slot.children)
  return "".join(l.text for l in labels), [" ".join(l.classes) for l in labels], box.props.get("data-public") == "yes"

def result(dialog):
  return by_testid(dialog, "link-setup-result").text

def fields_shown(dialog):
  """The labels of the fields and choices that are shown, in their order"""
  from nicegui import ui
  return [e.props.get("label") for e in dialog.descendants() if isinstance(e, (ui.input, ui.select, ui.textarea, ui.switch)) and seen(e, dialog)]

def tooltip(box, element):
  """The tooltip of an element in box ("": none)"""
  from nicegui import ui
  return next((t.text for t in box.descendants() if isinstance(t, ui.tooltip) and t.props.get("target") == f"#{element.html_id}"), "")

def a_public_key():
  import asyncssh
  return asyncssh.generate_private_key("ssh-ed25519").export_public_key().decode().strip()


def test_a_shells_setup(check, core, windows):
  from test_pages import simulate
  from slurp.config import load_config
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    from nicegui import ui
    view = await page(user, server, core)
    came_through(user, server, "weblink1")
    view.panels[11].open_shell() # (Shell on the cluster)
    where = await opened(user, core)
    own = button(where, "From your own terminal…")
    check("Shell on the cluster asks where: In slurp, or From your own terminal…, with the terminal's words",
          own is not None and own.enabled and button(where, "In slurp") is not None and LV.SHELL_CHOICE in text_of(where), text_of(where))
    click(own)
    await until(core, lambda: top(user) is not None and top(user) is not where and "Shell from your own terminal" in text_of(top(user)), 3)
    dialog = top(user)
    check("From your own terminal…: the setup of a link to the tab's shell, a dialog that asks (a click beside it does not close it)",
          dialog is not None and dialog.props.get(KEEP) is True and "persistent" not in dialog.props
          and text_of(dialog).startswith("Shell from your own terminal: shell on user@daint"), dialog and text_of(dialog)[:80])
    choice = relays(dialog)
    check("the relays of a shell, as the terminal's (no Cloudflare: web links only), ssh-j.com chosen",
          list(choice.options) == ["direct", "tailscale", "sshj", "serveo", "pinggy", "sshreach", "custom"] and choice.value == "sshj"
          and choice.options["direct"] == "direct: no relay: your machine reaches the machine slurp runs on", choice.options)
    words, classes, public = warning(dialog)
    check("ssh-j.com: no field of its own; Logins once (a shell), 1 hour, a password",
          fields_shown(dialog) == ["Logins", "Expires after"] and field(dialog, "Logins").value == 1 and field(dialog, "Expires after").value == 3600
          and field(dialog, "Logins").options == {1: "once", 0: "any number until it expires"}
          and list(field(dialog, "Expires after").options.values()) == ["15 minutes", "1 hour", "8 hours", "until slurp quits"]
          and marked(dialog, "link-auth").value == "password", (fields_shown(dialog), field(dialog, "Expires after").options))
    check("…the box says what a public relay means, its border a third party's", public and words.startswith("ssh-j.com: a PUBLIC relay run by a third party")
          and "gets a shell as you on the cluster" in words and classes == ["text-amber-9"], (words[:80], classes, public))
    # ---- direct: host and port
    choice.value = "direct"
    host, port = field(dialog, "Host"), field(dialog, "Port")
    words, classes, public = warning(dialog)
    check("direct: Host (the name of the machine slurp runs on, as the placeholder too) and Port; the box says what direct needs",
          fields_shown(dialog) == ["Host", "Port", "Logins", "Expires after"] and host.value and host.props.get("placeholder") == host.value
          and port.props.get("placeholder") == "a free one" and not public and words.startswith(f"Direct, no relay: your machine connects to {host.value} port (a free one) itself")
          and "the machine slurp runs on" in words, (fields_shown(dialog), words[:120], public))
    check("…a field's tooltip says whose machine", "the machine slurp runs on" in tooltip(dialog, host), tooltip(dialog, host))
    type_in(port, "abc")
    words, classes, public = warning(dialog)
    check("a port that is none: the box says what the choice is (dim) and what is wrong (red)", not public and words.endswith("\nthe port abc is not a number")
          and classes == ["text-grey-6", "text-red-8"], (words[-60:], classes))
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog) != "", 1)
    check("…Create link: refused in the dialog, which stays open with what was typed; no link", result(dialog) == "the port abc is not a number"
          and top(user) is dialog and port.value == "abc" and not core.manager_links.links and windows == [], result(dialog))
    type_in(port, "2222")
    check("…typed anew: what was refused is no longer said", result(dialog) == "", result(dialog))
    type_in(host, "")
    check("an empty Host: the name of the machine slurp runs on", warning(dialog)[0].startswith(f"Direct, no relay: your machine connects to {host.props['placeholder']} port 2222"),
          warning(dialog)[0][:90])
    # ---- custom, and typing a choice into its field
    choice.value = "custom"
    custom = field(dialog, "Relay host")
    words, classes, public = warning(dialog)
    check("custom: its field; empty: what it is, and that the relay is missing", fields_shown(dialog) == ["Relay host", "Logins", "Expires after"]
          and words.startswith("Relay (user@host): a plain OpenSSH jump host") and words.endswith("\n" + LV.NO_RELAY) and classes[-1] == "text-red-8", (words, classes))
    type_in(custom, "me@relay.example.org")
    words, classes, public = warning(dialog)
    check("an own relay: no third party (no yellow border), dim", choice.value == "custom" and not public and words.startswith("Relay me@relay.example.org:")
          and classes == ["text-grey-6"], (words[:60], classes, public))
    type_in(custom, "direct://box.example.org:2022")
    check("typing direct://host:port into it picks direct, with its host and port", choice.value == "direct" and host.value == "box.example.org" and port.value == "2022"
          and fields_shown(dialog)[:2] == ["Host", "Port"], (choice.value, host.value, port.value))
    choice.value = "custom"
    type_in(custom, "serveo.net")
    check("…serveo.net: that choice, its box", choice.value == "serveo" and warning(dialog)[0].startswith("serveo.net: a PUBLIC relay") and warning(dialog)[2], choice.value)
    choice.value = "custom"
    check("…chosen again with a choice's name in the field: said", warning(dialog)[0].endswith("serveo.net: that is one of the choices above, pick it there"), warning(dialog)[0][-80:])
    type_in(custom, "cloudflare")
    check("…a choice this kind of link does not have is not picked", choice.value == "custom", choice.value)
    # ---- sshreach.me
    choice.value = "sshreach"
    reach = field(dialog, "sshreach.me")
    check("sshreach.me: its field; empty: what it is and what is missing", fields_shown(dialog)[0] == "sshreach.me" and warning(dialog)[0].startswith("sshreach.me: a service run by a third party")
          and warning(dialog)[1][-1] == "text-red-8" and not warning(dialog)[2], warning(dialog))
    type_in(reach, "u1@fw1.sshreach.me:10248")
    check("…given: a third party's", warning(dialog)[2] and warning(dialog)[1] == ["text-amber-9"], warning(dialog)[1:])
    # ---- a key
    auth = marked(dialog, "link-auth")
    auth.value = "key"
    key = next(e for e in dialog.descendants() if isinstance(e, ui.textarea))
    check("Login with my public key: the field for it", seen(key, dialog) and fields_shown(dialog)[-1] == "Your public key", fields_shown(dialog))
    type_in(key, "not a key")
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog) == LV.KEY_REFUSAL, 1)
    check("a key that is none: refused in the dialog, which stays open; no link", result(dialog) == LV.KEY_REFUSAL and top(user) is dialog and key.value == "not a key"
          and not core.manager_links.links, result(dialog))
    public_key = a_public_key()
    type_in(key, public_key)
    field(dialog, "Logins").value = 0
    field(dialog, "Expires after").value = 900
    # ---- what the app refuses
    daint.connection.ready = False
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog) == "daint: log in first", 2)
    check("the tab is not logged in any more: the app's refusal in the dialog, what was typed stays", result(dialog) == "daint: log in first" and top(user) is dialog
          and key.value == public_key and reach.value == "u1@fw1.sshreach.me:10248" and button(dialog, "Create link").enabled and not core.manager_links.links, result(dialog))
    daint.connection.ready = True
    create = core.manager_links.create
    def broken(link, by=None):
      raise OSError("no port left")
    core.manager_links.create = broken
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog).startswith("cannot create"), 2)
    check("the link cannot be started: said, as the terminal says it", result(dialog) == "cannot create the link: no port left" and top(user) is dialog, result(dialog))
    core.manager_links.create = create
    # ---- Create link, clicked twice
    asked, gate, real = [], asyncio.Event(), core.link_create
    async def slow(*args, **kw):
      asked.append((args, kw))
      await gate.wait()
      return await real(*args, **kw)
    core.link_create = slow
    click(button(dialog, "Create link"))
    await until(core, lambda: bool(asked), 2)
    click(button(dialog, "Create link"))
    await until(core, lambda: len(asked) > 1, 0.3)
    check("Create link: its button is disabled while the app makes the link, a second click asks nothing", len(asked) == 1 and not button(dialog, "Create link").enabled
          and result(dialog) == "creating the link…" and top(user) is dialog, (len(asked), result(dialog)))
    gate.set()
    await until(core, lambda: bool(windows), 3)
    links = core.manager_links.links
    link = links[0] if links else None
    check("…one link, as set up: the tab's shell, the relay, any number of logins, 15 minutes, the key",
          len(links) == 1 and link.kind == "shell" and link.tab == "daint" and link.title == "shell on user@daint" and link.relay == "sshreach://u1@fw1.sshreach.me:10248"
          and link.uses is None and link.expiry == 900 and link.auth == "key" and link.public_key == public_key and link.argv() == ["argv", "daint"],
          link and (link.kind, link.tab, link.title, link.relay, link.uses, link.expiry, link.auth))
    check("…sent with the web link the page came through, the tab the page shows and never a command", asked[0][0][:2] == (11, "shell") and asked[0][1] == {"by": "weblink1", "job": None, "node": None}
          and sorted(asked[0][0][2]) == ["by_key", "chosen", "custom", "download", "expiry", "fqdn", "host", "key", "port", "read_only", "sshreach",
                                         "tailscale", "uses"], asked[0])
    await closed(user, core)
    check("…the setup closes and the link's window opens (part C's, with its id)", windows == [link.id] and dialogs(user) == [], (windows, dialogs(user)))
    await until(core, lambda: any("made from a browser" in m for m in notes(user)), 2)
    check("…said to every view by the app, with the link it was made through (not once more by the dialog)",
          [m for m in notes(user) if "made" in m] == [f"link {link.id} (shell on user@daint) made from a browser (through web link weblink1): until " + LV.end_text(link.expires)], notes(user))
    check("…the relay is slurp's setting: the terminal's next setup starts with it", load_config().get("link_relay") == "sshreach://u1@fw1.sshreach.me:10248"
          and load_config().get("link_sshreach") == "u1@fw1.sshreach.me:10248", load_config())
    # ---- the next setup starts with it; Cancel
    task = start(view, "shell", 11)
    dialog = await opened(user, core)
    check("the next setup starts with the relay used last", relays(dialog).value == "sshreach" and field(dialog, "sshreach.me").value == "u1@fw1.sshreach.me:10248"
          and field(dialog, "Logins").value == 1, relays(dialog).value)
    click(button(dialog, "Cancel"))
    check("Cancel: no link, no window", await task is None and len(core.manager_links.links) == 1 and windows == [link.id] and dialogs(user) == [])
    task = start(view, "shell", 11)
    dialog = await opened(user, core)
    dialog.close() # (Esc)
    check("Esc: the same", await task is None and len(core.manager_links.links) == 1 and dialogs(user) == [])
    # ---- closed while the app makes the link
    gate.clear()
    del asked[:]
    task = start(view, "shell", 11)
    dialog = await opened(user, core)
    click(button(dialog, "Create link"))
    await until(core, lambda: bool(asked), 2)
    click(button(dialog, "Cancel"))
    check("Cancel while the app makes the link: the setup closes without one", await task is None and dialogs(user) == [] and len(core.manager_links.links) == 1)
    gate.set()
    await until(core, lambda: len(windows) == 2, 3)
    check("…the link the app made all the same is not lost from sight: its window opens, in the page", len(core.manager_links.links) == 2
          and windows == [link.id, core.manager_links.links[1].id] and where_opened[-1] is user.client, (windows, where_opened))
    core.link_create = real
    # ---- no setup at all
    check("a tab that is not logged in: said, no dialog (as the terminal: log in first)", await start(view, "shell", 12) is None and dialogs(user) == []
          and "jureca: log in first" in notes(user), notes(user))
    check("a tab that is closed: said", await start(view, "shell", 99) is None and "its tab is closed" in notes(user), notes(user))
  simulate(core, scenario)


def test_a_node_shells_setup(check, core, windows):
  from test_pages import simulate
  from test_shells import a_job
  local, daint, jureca = with_tabs(core)
  job = a_job()
  daint.jobs = {job.jid: job}
  async def scenario(user, server):
    view = await page(user, server, core)
    task = start(view, "shell", 11, job="9001", node="nid002")
    dialog = await opened(user, core)
    check("a shell on a node of a running job: its setup names the node and the job", text_of(dialog).startswith("Shell from your own terminal: shell on nid002 · job 9001"),
          text_of(dialog)[:80])
    relays(dialog).value = "direct"
    job.rec["State"] = "COMPLETED"
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog) == "the job is not running", 2)
    check("the job ended meanwhile: refused in the dialog", result(dialog) == "the job is not running" and top(user) is dialog and not core.manager_links.links, result(dialog))
    job.rec["State"] = "RUNNING"
    click(button(dialog, "Create link"))
    made = await task
    link = core.manager_links.links[0] if core.manager_links.links else None
    check("Create link: a link to the step on that node (the command is made in the app, from the tab, the job and the node)",
          link is not None and made == link.id and windows == [link.id] and link.title == "shell on nid002 · job 9001" and link.uses == 1
          and link.argv() == ["argv", "daint", "srun", "--jobid=9001", "--overlap", "--pty", "--nodes=1", "--ntasks=1", "-w", "nid002", "--job-name=slurp", "bash", "-l"],
          link and (link.title, link.argv()))
    check("a job that is not running, a node that is no name: no setup, said",
          await start(view, "shell", 11, job="9002", node="nid002") is None and await start(view, "shell", 11, job="9001", node="nid002; rm -rf") is None
          and "the job is not running" in notes(user) and "the nodes of the job are not known yet, try again in a moment" in notes(user) and dialogs(user) == [], notes(user))
  simulate(core, scenario)


def test_a_drives_setup(check, core, windows):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    from nicegui import ui
    view = await page(user, server, core)
    task = start(view, "drive", 11)
    dialog = await opened(user, core)
    words = text_of(dialog)
    switch = next(e for e in dialog.descendants() if isinstance(e, ui.switch))
    check("the setup of a drive: the tab and where it starts, the terminal's words", words.startswith("Drive for your own machine: daint /users/me")
          and "Your files on the cluster as a drive (SFTP)" in words and "It starts in /users/me." in words, words[:200])
    check("…Read only (possible: the cluster's sftp-server was found), any number of logins (a drive), no Cloudflare",
          switch.enabled and switch.value is False and field(dialog, "Logins").value == 0 and "cloudflare" not in relays(dialog).options
          and "gets your files (read and write, unless read only) as you on the cluster" in warning(dialog)[0], (switch.enabled, field(dialog, "Logins").value))
    switch.value = True
    click(button(dialog, "Create link"))
    made = await task
    link = core.manager_links.links[0] if core.manager_links.links else None
    check("Create link, read only: a drive link of the tab, with the read-only server, its folders and where it is from",
          link is not None and made == link.id and windows == [link.id] and link.kind == "drive" and link.read_only and link.path == "/users/me" and link.uses is None
          and link.argv() == ["sftp", "daint", "/usr/lib/ssh/sftp-server", "/users/me", "-R"] and link.dirs == [("HOME", "/users/me"), ("SCRATCH", "/scratch/me")]
          and link.origin == "me@daint", link and (link.kind, link.read_only, link.argv(), link.dirs, link.origin))
    core.sftp_server = ""
    task = start(view, "drive", 11)
    dialog = await opened(user, core)
    switch = next(e for e in dialog.descendants() if isinstance(e, ui.switch))
    check("no sftp-server found on the cluster: Read only cannot be chosen, and says why",
          not switch.enabled and tooltip(dialog, switch) == LV.NO_READ_ONLY and f"Read only: {LV.NO_READ_ONLY}" in text_of(dialog), text_of(dialog)[:300])
    click(button(dialog, "Create link"))
    made = await task
    check("…Create link: read and write", made is not None and core.manager_links.links[-1].read_only is False
          and core.manager_links.links[-1].argv() == ["sftp", "daint", "", "/users/me"], made)
    check("the local tab without an sftp-server: no setup, said", await start(view, "drive", 10) is None and LV.NO_SFTP in notes(user) and dialogs(user) == [], notes(user))
    async def lost(cluster):
      raise OSError("connection lost")
    core.probe_tab = lost
    check("the cluster does not answer the lookup: said", await start(view, "drive", 11) is None and "daint: connection lost" in notes(user), notes(user))
    check("a tab that is not logged in: said", await start(view, "drive", 12) is None and "jureca: log in first" in notes(user), notes(user))
  simulate(core, scenario)


def test_no_link_without_asyncssh(check, core, windows, monkeypatch):
  from test_pages import simulate
  from slurp.links import share
  with_tabs(core)
  why = "needs the Python package asyncssh (pip install asyncssh)"
  async def scenario(user, server):
    view = await page(user, server, core)
    monkeypatch.setattr(share, "asyncssh", None)
    await until(core, lambda: core.links()["can_link"] != "", 2)
    view.panels[11].open_shell()
    where = await opened(user, core)
    own = button(where, "From your own terminal…")
    check("without asyncssh on the machine slurp runs on: From your own terminal… cannot be clicked, and the dialog says why",
          own is not None and not own.enabled and tooltip(where, own) == why
          and f"(Own terminal: {why})" in text_of(where) and button(where, "In slurp").enabled, text_of(where))
    click(button(where, "Cancel"))
    await closed(user, core)
    check("…a setup asked for all the same (the drive's window): refused by the app, said",
          await start(view, "drive", 11) is None and f"From your own terminal: {why}" in notes(user) and dialogs(user) == [] and windows == [], notes(user))
  simulate(core, scenario)
