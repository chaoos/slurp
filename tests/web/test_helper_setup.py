"""The slurp helper's setup in a browser (web/linkwindow.py: helper_setup, the TUI's HelperSetupScreen), in NiceGUI's
simulated browser: opened from a link's window, for Windows and Linux: the terminal's text with this slurp's host key,
Copy the setup command (to the clipboard; a browser that does not let the page: shown to copy by hand, it is no
secret), Download the setup (the bytes slurp made, as a download of the page's browser: always possible here)"""
import gc

import pytest

from endpointkit import button, click, dialogs, text_of, top
from test_link_window import KEEP, Browser, tip_of, window_of
from weblinkkit import notes, opened, until, with_tabs

pytest.importorskip("nicegui")

from slurp import linkview as LV  # noqa: E402


def test_the_helpers_setup(check, core):
  from nicegui import ui
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    link = core.link("shell", "daint")
    window, task = await window_of(user, core, view, link)
    click(button(window, "Set up the helper…"))
    await until(core, lambda: len(dialogs(user)) == 2)
    dialog = top(user)
    check("Set up the helper…: its dialog over the link's window, one that only shows (a click beside it closes it too)", dialog is not window
          and KEEP not in dialog.props and "persistent" not in dialog.props and text_of(dialog).startswith(LV.HELPER_SETUP_TITLE), dialog.props)
    tabs = [t.props.get("name") for t in dialog.descendants() if isinstance(t, ui.tab)]
    texts = [m.content for m in dialog.descendants() if isinstance(m, ui.markdown)]
    check("…for Windows and Linux, Windows first", tabs == ["Windows", "Linux"] and len(texts) == 2, tabs)
    check("…the terminal's texts, with the host key of this slurp's server", texts[0].startswith("One click on **Open on my computer** in a link window")
          and "It is for Windows 10 and 11." in texts[0] and "on your Linux computer (no root needed)" in texts[1]
          and all("{fingerprint}" not in t and "{alias}" not in t and "SHA256:" in t for t in texts), [t[:40] for t in texts])
    copies = [b for b in dialog.descendants() if isinstance(b, ui.button) and b.text == "⧉ Copy the setup command"]
    downloads = [b for b in dialog.descendants() if isinstance(b, ui.button) and b.text == "Download the setup"]
    check("…each with Copy the setup command and Download the setup; what they are for", len(copies) == 2 and len(downloads) == 2
          and [tip_of(dialog, b) for b in copies] == ["to paste into PowerShell", "to paste into a terminal"]
          and [tip_of(dialog, b) for b in downloads] == ["slurp-helper-setup.cmd: this browser downloads it", "slurp-helper-setup.sh: this browser downloads it"],
          [tip_of(dialog, b) for b in copies + downloads])
    check("…Download is offered (a browser can always take it)", all(b.enabled for b in downloads))
    for i, system in enumerate(("Windows", "Linux")):
      setup = await core.helper_setup(system)
      click(copies[i])
      await until(core, lambda: len(browser.copied) == i + 1)
      check(f"{system}: Copy the setup command: the app's command, to the clipboard, said", browser.copied[i:] == [setup["command"]]
            and notes(user)[-1] == f"copied {setup['copied']} (the browser's clipboard)", notes(user)[-1:])
      name, data = await core.helper_file(system)
      click(downloads[i])
      response = await user.download.next(timeout=3)
      check(f"{system}: Download the setup: the bytes slurp made, to this browser, under the file's name", response.status_code == 200 and response.content == data
            and len(data) > 1000 and f'filename="{name}"' in response.headers["content-disposition"] and name == setup["name"], (response.status_code, dict(response.headers)))
      await until(core, lambda: notes(user)[-1] == setup["downloading"], 2)
      check(f"{system}: …said, with what to do with it", notes(user)[-1] == setup["downloading"] and notes(user)[-1].startswith(f"Your browser downloads {name}: run it"), notes(user)[-1:])
    link.relay_state, link.relay_error = "broken", "no route" # (the window under it draws its commands anew: the button that opened this is gone)
    core.manager_links.events("relay", link, None, "no route")
    await until(core, lambda: button(window, "Set up the helper…") is None)
    gc.collect()
    await until(core, lambda: False, 0.3)
    check("the link's relay lost meanwhile (the window's helper box goes): the setup stays open", button(window, "Set up the helper…") is None and not dialog.is_deleted
          and dialog.value and top(user) is dialog)
    browser.clipboard = False # (a page not served over https)
    click(copies[1])
    await until(core, lambda: len(dialogs(user)) == 3)
    by_hand = top(user)
    area = next((e for e in by_hand.descendants() if isinstance(e, ui.textarea)), None)
    check("a browser that gives the page no clipboard: the command to copy by hand (it is no secret)", area is not None
          and area.value == (await core.helper_setup("Linux"))["command"] and len(browser.copied) == 2, by_hand and text_of(by_hand)[:80])
    click(button(by_hand, "Close"))
    await until(core, lambda: len(dialogs(user)) == 2)
    click(button(dialog, "Close"))
    await until(core, lambda: len(dialogs(user)) == 1)
    check("Close: back at the link's window", top(user) is window)
    check("nothing of the link's in all of this", browser.leaks(link.password) == [])
  simulate(core, scenario)
