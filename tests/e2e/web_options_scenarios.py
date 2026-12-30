"""Options in the web UI, in a real browser (Playwright) through the session holder, against the lab: ☰ Menu → Options
in the page that came through a web link: the dialog with the config's values, the terminal's look shown as the
terminal's (no field for it), the progress warning as typed; the browser shells' minutes and a muted rule (found with
the list's filter) saved: written into slurp's config.json, said in slurp's terminal with who did it, shown again when
the dialog opens again; Esc closes it. The config is put back afterwards. Run in the logged-in app of a UI session
(ui_scenarios.UISession), as web_connwindow_scenarios.py's."""
import asyncio
import json
import os

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from slurp.config import config_path, load_config
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"
KEYS = ("web_shell_minutes", "checks_muted", "progress_tail_kib") # (what the scenario may write: put back after)


async def t_web_options(app, pilot):
  """M5 stage 2's Options, as far as a browser's own part goes (the rest: tests/web/test_options_page.py,
  test_options_together.py with NiceGUI's simulated browser)"""
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  before = dict(load_config())
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await to_job_list(app, pilot)
    first = await web_link(app, pilot, holder) # (the web link the browser comes through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", first is not None and first.web_token, first and first.relay_error)
    if first is None:
      return
    base = f"http://127.0.0.1:{holder.holder.web[1]}"
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"{base}/?token={first.web_token}")
    check("the browser opens the web UI with its token, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    dialog = lambda: page.get_by_test_id("options-dialog").filter(visible=True)
    field = lambda key: dialog().locator(f'input[data-testid="options-{key}"], [data-testid="options-{key}"] input').first # (Quasar puts it on the input)
    async def opens():
      await browser.run(lambda: page.get_by_test_id("menu").click())
      await browser.run(lambda: page.get_by_test_id("menu-options").click())
      return await visible(browser, dialog)

    check("☰ Menu → Options: the dialog", await opens())
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_options-opened-{BROWSER}.png")))
    minutes = str(before.get("web_shell_minutes", 5))
    check("…with the config's values", await browser.run(lambda: field("web_shell_minutes").input_value()) == minutes
          and await browser.run(lambda: field("link_relay").input_value()) == (before.get("link_relay") or "ssh-j.com"))
    look = await browser.run(lambda: dialog().get_by_test_id("options-look-theme").inner_text())
    check("the terminal's theme: shown as the terminal's, no field for it", "(the terminal's: set in slurp's terminal)" in look
          and await browser.run(lambda: dialog().get_by_test_id("options-look-theme").locator("input").count()) == 0, look)
    await browser.run(lambda: field("progress_tail_kib").fill("4096"))
    check("the progress warning as typed", await visible(browser, lambda: dialog().get_by_test_id("options-progress-warning").get_by_text("4096 KiB is a lot")))
    await browser.run(lambda: field("progress_tail_kib").fill(str(before.get("progress_tail_kib", 64))))
    check("…typed back: it goes", await absent(browser, lambda: dialog().get_by_test_id("options-progress-warning").filter(visible=True)))
    await browser.run(lambda: field("web_shell_minutes").fill("12"))
    await browser.run(lambda: field("filter").fill("R07"))
    rule = lambda: dialog().get_by_test_id("options-rule-R07")
    rules = lambda: dialog().get_by_test_id("options-rules").locator(".q-checkbox").filter(visible=True)
    only = await absent(browser, lambda: rules().nth(1)) and await visible(browser, rule) # (slurp filters them)
    check("the muted rules' filter: only R07 shown", only, await browser.run(lambda: rules().count()))
    muted = "R07" in (before.get("checks_muted") or [])
    await browser.run(lambda: rule().click())
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_options-{BROWSER}.png")))
    await browser.run(lambda: dialog().get_by_test_id("options-save").click())
    check("Save: the dialog closes, the page says so", await absent(browser, dialog) and await shows(browser, page, "options saved"))
    ok = await until(pilot, lambda: load_config().get("web_shell_minutes") == 12, 10)
    c = load_config()
    check("…written into slurp's config: the minutes, R07 muted (or reported again)", ok and ("R07" in (c.get("checks_muted") or [])) != muted
          and c.get("progress_tail_kib", 64) == before.get("progress_tail_kib", 64), {k: c.get(k) for k in KEYS})
    said = f"options saved from a browser (through web link {first.id}): Muted rules, Browser shells: kept after their page goes (minutes)"
    ok = await until(pilot, lambda: any(said in m for _, m in uis.notes(app)), 10)
    check("…said in slurp's terminal, with who did it", ok, uis.notes(app)[-3:])
    check("opened again: what was saved", await opens() and await browser.run(lambda: field("web_shell_minutes").input_value()) == "12"
          and await browser.run(lambda: rule().get_attribute("aria-checked")) == ("false" if muted else "true"))
    await browser.run(lambda: page.keyboard.press("Escape"))
    check("Esc closes it", await absent(browser, dialog))
  finally:
    cfg = load_config()
    for k in KEYS:
      if k in before:
        cfg[k] = before[k]
      else:
        cfg.pop(k, None)
    with open(config_path(), "w") as f:
      f.write(json.dumps(cfg))
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_options")
    browser.stop()
    for l in list(app.link_manager.links):
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
