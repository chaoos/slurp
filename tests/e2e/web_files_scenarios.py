"""Files and directories in the web UI, in a real browser (Playwright) through the session holder, against the lab:
Open a directory… of the lab's tab, its listing (the JavaScript of its table), a directory entered and Back, Download
of a file (the browser saves it: its name, its bytes). Run in the logged-in app of a UI session
(ui_scenarios.UISession), as web_scenarios.py's."""
import asyncio
import os
import shutil
import tempfile

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_scenarios import open_page, row, shows, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"
DATA = bytes(range(256)) * 12000 + b"the end" # (3 MB: several parts of a download)


async def t_web_files(app, pilot):
  """M2: Open a directory… of the lab's tab (a path typed: in its home), the listing of the lab's directory in a subtab,
  a directory clicked entered there and Back; Download of a file: the browser saves it, whole, under its name"""
  home = app.cluster.connection.home
  d = tempfile.mkdtemp(dir=home, prefix="wf-") # (the lab's home is the user's own: a folder of the test's, new, its
  name = os.path.basename(d)                    # name its own; only it is removed after)
  os.makedirs(os.path.join(d, "sub"))
  with open(os.path.join(d, "result ü.bin"), "wb") as f:
    f.write(DATA)
  with open(os.path.join(d, "sub", "deep.out"), "w") as f:
    f.write("deep\n")
  failed_before = len(uis.CURRENT.failed)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the web UI runs", ok and app.webui.running and h.web_ui is not None, (ok, app.webui.running))
    ctx = await browser.context(accept_downloads=True)
    page, status = await open_page(browser, ctx, f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}") # (the web view's token)
    check("the browser opens the web UI on the lab's tab (logged in)", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    await browser.run(lambda: page.get_by_role("button", name="Open a directory…").filter(visible=True).click())
    dialog = lambda: page.get_by_role("dialog")
    check("Open a directory…: asks, the lab's places (home first)", await visible(browser, lambda: dialog().get_by_text("Open a directory on lab"))
          and await visible(browser, lambda: dialog().get_by_text(home, exact=True)))
    await browser.run(lambda: dialog().get_by_placeholder("or a path", exact=False).fill(name))
    await browser.run(lambda: dialog().get_by_role("button", name="Open", exact=True).click())
    entry = lambda name: page.get_by_role("row").filter(has_text=name).filter(visible=True)
    check("a relative path: in the lab's home, listed in a subtab of its own", await visible(browser, lambda: entry("result ü.bin"))
          and await visible(browser, lambda: page.get_by_role("tab", name=name)))
    check("…its status line: n of m entries", await shows(browser, page, "2 of 2 entries"))
    await browser.run(lambda: entry("sub/").first.click())
    check("a directory clicked: entered in the same subtab", await visible(browser, lambda: entry("deep.out")))
    await browser.run(lambda: page.get_by_role("button", name="← Back").filter(visible=True).click())
    check("Back: where it was", await visible(browser, lambda: entry("result ü.bin")))
    async def download():
      async with page.expect_download(timeout=30000) as info:
        await entry("result ü.bin").get_by_role("button", name="Download").click()
      saved = await info.value
      path = await saved.path()
      return saved.suggested_filename, open(path, "rb").read() if path else b"", await saved.failure()
    name, data, failure = await browser.run(download)
    # (WebKit makes the space an underscore itself: the header has it, filename*=UTF-8''result%20%C3%BC.bin, and
    # Chromium and Firefox keep it; the ü shows that it took that name, not the plain one, "result _.bin")
    expected_name = "result_ü.bin" if BROWSER == "webkit" else "result ü.bin"
    check("Download: the browser saves the file of the lab, whole, under its name (not ASCII), through the holder",
          name == expected_name and data == DATA and failure is None, (name, len(data), failure))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_files-{BROWSER}.png")))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_files")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    shutil.rmtree(d, ignore_errors=True)
