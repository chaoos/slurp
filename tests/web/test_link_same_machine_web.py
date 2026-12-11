"""A web link on the same machine in a browser (web/linksetup.py, web/linkwindow.py), in NiceGUI's simulated browser
against the app's own commands over a ShareManager whose links start nothing (fake_links.py): the choice "same
machine" first among a web link's relays, no logins nor password, its intro and what it means, Create link makes it;
its window shows the address at localhost (its token as dots) with Open beside Copy: Open hands the real address to a
new tab of this browser (the token in no element and no notification), a browser that blocks it: said."""
import json
import re

import pytest

from endpointkit import button, by_testid, click, closed, field, opened, text_of, top
from test_link_setup import fields_shown, relays, warning, windows  # noqa: F401 (windows: a fixture)
from test_link_window import TOKEN, Browser, commands_of, window_of
from weblinkkit import control_of, notes, until, with_tabs
from weblinkkit import opened as page

pytest.importorskip("nicegui")

from slurp import linkview as LV  # noqa: E402

TAB = re.compile(r".*window\.open\(.*", re.S)


def test_the_setup_of_a_web_link_on_the_same_machine(check, core, windows):  # noqa: F811
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    await page(user, server, core)
    click(control_of(user).web)
    dialog = await opened(user, core)
    check("same machine: the first of a web link's relays", list(relays(dialog).options)[:2] == ["local", "direct"], list(relays(dialog).options))
    relays(dialog).value = "local"
    text, _classes, public = warning(dialog)
    intro = by_testid(dialog, "link-setup-intro").text
    check("…no Logins and no Login with (the address is the key), only Expires after", fields_shown(dialog) == ["Expires after"], fields_shown(dialog))
    check("…what it means and its intro, in a page's words", text.startswith("Same machine: the browser runs on the machine slurp runs on") and not public
          and intro.startswith("This slurp in a browser on this very machine") and "Open opens it in this browser" in intro and "this terminal" not in intro, (text[:80], intro))
    field(dialog, "Expires after").value = 900
    click(button(dialog, "Create link"))
    await until(core, lambda: bool(windows), 3)
    links = core.manager_links.links
    link = links[0] if links else None
    check("Create link: the web link on localhost, with a token of its own, 15 minutes", len(links) == 1 and link.relay == "local"
          and link.expiry == 900 and link.uses is None and link.auth == "token" and link.url() == f"http://localhost:8001/?token=token-of-{link.id}",
          link and (link.relay, link.url()))
    await closed(user, core)
  simulate(core, scenario)


def test_open_in_its_window(check, core):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    browser = Browser(user)
    tabs, answer = [], [True]
    def open_tab(match):
      tabs.append(json.loads(re.search(r"window\.open\((.*), \"_blank\"\)", match.group(0), re.S).group(1)))
      return answer[0]
    user.javascript_rules[TAB] = open_tab
    link = core.link("web", "daint", relay="local")
    dialog, _task = await window_of(user, core, view, link)
    commands = commands_of(dialog)
    check("its window: the address at localhost, its token as dots; the terminal page too", commands["link-command-0"][1] == f"http://localhost:8001/?token={LV.MASK}"
          and commands["link-command-1"][1] == f"http://localhost:8001/terminal?token={LV.MASK}" and "Address" in text_of(dialog), commands)
    opens = [by_testid(dialog, f"link-open-{i}") for i in (0, 1)]
    check("…Open beside each, no helper box", all(b is not None for b in opens) and by_testid(dialog, "link-helper") is None)
    click(opens[0])
    await until(core, lambda: tabs)
    check("Open: the real address to a new tab of this browser; in no element, no notification", tabs == [f"http://localhost:8001/?token={TOKEN}"]
          and not any(TOKEN in n for n in notes(user)) and not any(TOKEN in json.dumps(e._to_dict(), default=str) for e in user.client.elements.values()), tabs)
    answer[0] = False
    click(opens[1])
    await until(core, lambda: len(tabs) == 2 and any("did not open a tab" in n for n in notes(user)))
    check("…a browser that blocks it: said, with what to do", tabs[1] == f"http://localhost:8001/terminal?token={TOKEN}"
          and any(n.startswith("This browser did not open a tab (a blocker of popups, perhaps)") for n in notes(user)), notes(user)[-1:])
    check("(the page's other secrets as ever: none)", browser.copied == [])
    click(button(top(user), "Close"))
  simulate(core, scenario)
