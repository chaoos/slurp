"""M5 stage 3 in the web UI, in a real browser (Playwright) through the session holder, against the lab: ☰ Menu → New job
script: the dialog with the lab's partitions, the job's name typed (the file follows it), the file typed, Create: the
script and logs/ on the lab, the script in the browser's script view → Test (sbatch --test-only on the lab) → Submit
(sbatch on the lab); ☰ Menu → Interactive job: the lab's partitions, the time typed writes the command, Submit: sbatch
--wrap='sleep infinity' on the lab in the login directory, once, said in the browser, and the lab's job list loaded
again (the tab the browser acted on). The fake Slurm's records (sbatch_calls) and the lab's files are checked, not only
the page; a screenshot of each main state goes to the lab's out directory. Run in the logged-in app of a UI session
(ui_scenarios.UISession), as web_stage2_flow_scenarios.py's."""
import asyncio
import os
import shutil
import time

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"


def calls():
  """The fake Slurm's record of sbatch: one line each"""
  path = os.path.join(uis.LAB, "sbatch_calls")
  return open(path).read().splitlines() if os.path.exists(path) else []


async def t_web_newjob(app, pilot):
  """The job wizard as a user of the web UI goes through it (simulated: tests/web/test_newscript_page.py,
  test_interactive_job_page.py)"""
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  lab = app.cluster
  where = os.path.join(uis.LAB, "jobs", f"webnew{int(time.time())}") # (a directory of its own: Create makes logs/ in it)
  os.makedirs(where)
  name = "webwiz"
  path = os.path.join(where, f"{name}.sh")
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_newjob_{state}-{BROWSER}.png"), animations="disabled"))
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    page, status = await open_page(browser, await browser.context(), f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}")
    check("the browser opens the web UI, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    form = lambda: page.get_by_test_id("newscript").filter(visible=True)
    field = lambda box, key: box().locator(f'input[data-testid="{key}"], [data-testid="{key}"] input').first
    async def choose(action):
      await browser.run(lambda: page.get_by_test_id("menu").click())
      await browser.run(lambda: page.get_by_test_id(f"menu-{action}").click())

    # ---- ☰ Menu → New job script → Create
    await choose("new_script")
    check("☰ Menu → New job script: the dialog", await visible(browser, form) and await shows(browser, page, "New job script"))
    check("…the lab's partitions asked: the default's numbers under the fields", await visible(browser, lambda: form().get_by_test_id("newscript-note")
          .get_by_text("normal:", exact=False)))
    await browser.run(lambda: field(form, "newscript-name").fill(name))
    followed = await browser.run(lambda: field(form, "newscript-path").input_value())
    check("the job's name typed: the file follows it (in the lab's home)", followed == os.path.join(app.ssh.home, f"{name}.sh"), followed)
    nodes = await browser.run(lambda: field(form, "newscript-nodes").input_value())
    await browser.run(lambda: field(form, "newscript-nodes").fill("2.5"))
    async def kept():
      from playwright.async_api import expect
      try:
        await expect(field(form, "newscript-nodes")).to_have_value(nodes, timeout=5000)
        return True
      except AssertionError:
        return False
    check("a number that is none typed: refused, the field keeps what it had (as the terminal's)", await browser.run(kept),
          await browser.run(lambda: field(form, "newscript-nodes").input_value()))
    await browser.run(lambda: field(form, "newscript-path").fill(path))
    check("…the preview has it", await visible(browser, lambda: form().get_by_test_id("newscript-preview").get_by_text(f"--chdir={where}", exact=False)))
    await shot(page, "form")
    n0 = len(calls())
    await browser.run(lambda: form().get_by_test_id("newscript-create").click())
    def written(): # (the file is there empty before it is filled; logs/ comes after it, a command of its own)
      try:
        return f"#SBATCH --job-name={name}" in open(path).read() and os.path.isdir(os.path.join(where, "logs"))
      except OSError:
        return False
    check("Create: the script written on the lab, logs/ next to it", await until(pilot, written, 15),
          (os.path.exists(path), os.path.isdir(os.path.join(where, "logs"))))
    check("…the dialog closed, the script in the browser's script view, in its subtab", await absent(browser, form)
          and await visible(browser, lambda: page.get_by_role("tab", name=f"{name}.sh")) and await shows(browser, page, path))
    await shot(page, "script")
    await browser.run(lambda: page.get_by_role("button", name="Test", exact=False).filter(visible=True).first.click())
    check("Test: sbatch --test-only on the lab, when it would start", await shows(browser, page, "Slurm accepts it; it would start at 2026-11-14 18:00:00"))
    await browser.run(lambda: page.get_by_role("button", name="Submit…", exact=False).filter(visible=True).first.click())
    dialog = lambda: page.get_by_role("dialog")
    check("Submit… asks", await visible(browser, lambda: dialog().get_by_text(f"Submit {name}.sh")))
    await browser.run(lambda: dialog().get_by_role("button", name="Submit", exact=True).click())
    check("Submitted: said in the browser", await shows(browser, page, "submitted job 9100"))
    ok = await until(pilot, lambda: len(calls()) > n0, 10)
    last = calls()[-1] if ok else ""
    check("…sbatch of the new script reached the lab's Slurm, in its directory", ok and path in last and f"cwd={where}" in last, last)

    # ---- ☰ Menu → Interactive job → Submit
    ij = lambda: page.get_by_test_id("interactive-job").filter(visible=True)
    await choose("interactive_job")
    check("☰ Menu → Interactive job: the dialog for the lab's tab", await visible(browser, ij) and await shows(browser, page, "Interactive job on lab"))
    await browser.run(lambda: ij().get_by_test_id("interactive-partition").click())
    check("…the partitions sinfo lists on the lab", await visible(browser, lambda: page.get_by_role("option", name="debug")))
    await browser.run(lambda: page.get_by_role("option", name="debug").click())
    await browser.run(lambda: field(ij, "interactive-time").fill("00:30:00"))
    check("the fields write the command", await visible(browser, lambda: ij().get_by_test_id("interactive-command").get_by_text("--time=00:30:00", exact=False))
          and await visible(browser, lambda: ij().get_by_test_id("interactive-command").get_by_text("--partition=debug", exact=False)))
    await shot(page, "interactive")
    await until(pilot, lambda: lab.loader is None, 20) # (the load after the script's Submit ended: it is not taken for this one's)
    n0, loaded = len(calls()), lab.updated
    await browser.run(lambda: ij().get_by_test_id("interactive-submit").dblclick())
    check("Submit: the dialog closes, said in the browser", await absent(browser, ij) and await shows(browser, page, "submitted interactive job 9100"))
    ok = await until(pilot, lambda: len(calls()) > n0, 10)
    await until(pilot, lambda: False, 1) # (a second sbatch would have come by now)
    new = calls()[n0:]
    check("…sbatch once for a double click, on the lab, in the login directory, with the fields' options", ok and len(new) == 1
          and "'--wrap=sleep infinity'" in new[0] and "'--time=00:30:00'" in new[0] and "'--partition=debug'" in new[0]
          and f"cwd={app.ssh.home}" in new[0], new)
    ok = await until(pilot, lambda: lab.updated != loaded and lab.loader is None, 20)
    check("…the lab's job list loaded again (the tab the browser acted on)", ok, (loaded, lab.updated))
    await shot(page, "submitted")
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_newjob")
    browser.stop()
    for l in list(app.link_manager.links):
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    await to_job_list(app, pilot)
    shutil.rmtree(where, ignore_errors=True)
