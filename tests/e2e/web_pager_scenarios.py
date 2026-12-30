"""The pager and the Markdown view of the web UI in a real browser (Playwright) through the session holder, against the
lab: what the simulated browser cannot see (tests/web/test_pager.py): the text drawn with the file's line numbers,
scrolling past the top of what is shown reads the part before, a followed log grows in the page, the match of a
search marked, a click on a path in the text opens it, a Markdown file rendered with its contents, a web address in it
opens in a new browser tab (slurp's page stays). Run in the logged-in app of a UI session (ui_scenarios.UISession), as
web_scenarios.py's."""
import asyncio
import os

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import PHONE, BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_scenarios import open_page, row, shows, to_contents, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"
N = 40000 # lines of the log (80 bytes each, 3.2 MB: more than a part of 1 MiB, the pager starts in the middle of it)
PART = 13107 # (the lines of a part)

# (the rows of the pager in sight: [the number in its gutter, the number written in the line])
IN_SIGHT = """() => { const box = [...document.querySelectorAll('.slurp-pager')].find(b => b.offsetParent !== null);
  const b = box.getBoundingClientRect();
  return [...box.querySelectorAll('[data-r]')].filter(r => { const x = r.getBoundingClientRect(); return x.bottom > b.top + 2 && x.top < b.bottom - 2; })
    .map(r => [Number(r.querySelector('.n')?.textContent), Number((r.querySelector('.t').textContent.match(/^line (\\d+)/) || [])[1])])
    .filter(([n, t]) => t); }"""
# (where a word of the pager's text is: the middle of it, to click)
WORD_AT = """(word) => { const box = [...document.querySelectorAll('.slurp-pager')].find(b => b.offsetParent !== null);
  for (const t of box.querySelectorAll('.t')) { const i = t.textContent.indexOf(word); if (i < 0) continue;
    const walk = document.createTreeWalker(t, NodeFilter.SHOW_TEXT); let n, at = i;
    while ((n = walk.nextNode()) && at > n.textContent.length) at -= n.textContent.length;
    const r = document.createRange(); r.setStart(n, at); r.setEnd(n, at + word.length); const x = r.getBoundingClientRect();
    return [x.left + x.width / 2, x.top + x.height / 2]; } return null; }"""


def a_log(path, n):
  with open(path, "w") as f:
    for i in range(1, n + 1):
      f.write(f"line {i:06d} " + ("needle: see notes.md " + "-" * 46 if i == 100 else "x" * 67) + "\n") # (80 bytes)


async def t_web_pager(app, pilot):
  """M2: the browser on the lab's tab, job 9001 (running) opened, its stderr (a log of 3.2 MB) in the pager: at its end,
  numbered as the file (counted on the cluster), followed; up past the top shown: the part before; Top; Search: the
  match far below, marked; a click on notes.md in that line: the Markdown view, rendered with its contents; its web
  address opens in a new browser tab"""
  failed_before = len(uis.CURRENT.failed)
  wd = os.path.join(uis.LAB, "jobs", "9001")
  err, notes = os.path.join(wd, "slurm-9001.err"), os.path.join(wd, "notes.md")
  saved = open(err).read() if os.path.exists(err) else None
  a_log(err, N)
  with open(notes, "w") as f:
    f.write("# Run notes\n\nWhat the run did.\n\n## Results\n\nSee [the site](https://example.org/results) and [the log](slurm-9001.err).\n")
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await to_job_list(app, pilot)
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the web UI runs", ok and app.webui.running and h.web_ui is not None)
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}")
    check("the browser opens the web UI on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    await browser.run(lambda: page.get_by_role("row").filter(has_text="run01").get_by_text("run01").first.click())
    check("job 9001 opened", await shows(browser, page, "9001  run01"))
    await browser.run(lambda: page.get_by_text("slurm-9001.err").filter(visible=True).first.click())
    first = N - PART + 1 # (the first whole line of the last MiB)
    ok = await shows(browser, page, f"showing lines {first:,}–{N:,}")
    sight = await browser.run(lambda: page.evaluate(IN_SIGHT))
    check("stderr (a log): at its end, the lines numbered as in the file (counted on the cluster), in a subtab", ok and sight
          and sight[-1] == [N, N] and all(n == t for n, t in sight), sight[-3:])
    check("…followed (the job runs)", await shows(browser, page, "following"))
    with open(err, "a") as f:
      f.write("".join(f"line {i:06d} grown\n" for i in range(N + 1, N + 31)))
    ok = await shows(browser, page, f"line {N + 30:06d} grown")
    sight = await browser.run(lambda: page.evaluate(IN_SIGHT))
    check("what is written to it comes, the view stays at the end", ok and sight and sight[-1] == [N + 30, N + 30], sight[-3:])
    pager = lambda: page.locator(".slurp-pager").filter(visible=True)
    await browser.run(lambda: pager().evaluate("b => b.scrollTop = 0"))
    ok = await shows(browser, page, f"showing lines {first - PART:,}–")
    sight = await browser.run(lambda: page.evaluate(IN_SIGHT))
    check("up past the top shown: the part before is read, the view stays on the same lines, numbered",
          ok and sight and sight[0][0] == first and all(n == t for n, t in sight), sight[:3])
    await browser.run(lambda: page.get_by_role("button", name="Top", exact=True).click())
    ok = await shows(browser, page, "line 000001 xxx")
    sight = await browser.run(lambda: page.evaluate(IN_SIGHT))
    check("Top: the file's start, from line 1", ok and sight and sight[0] == [1, 1], sight[:2])
    await browser.run(lambda: page.get_by_role("button", name="Bottom", exact=True).click())
    await shows(browser, page, f"line {N + 30:06d} grown")
    await browser.run(lambda: page.get_by_placeholder("search").fill("NEEDLE"))
    await browser.run(lambda: page.get_by_role("button", name="Previous", exact=True).click())
    ok = await shows(browser, page, "needle: see notes.md")
    mark = await browser.run(lambda: page.locator(".slurp-pager mark").filter(visible=True).first.inner_text())
    sight = await browser.run(lambda: page.evaluate(IN_SIGHT))
    check("Search, Previous from the end: the match far above, found in the file, shown and marked, numbered",
          ok and mark.lower() == "needle" and [100, 100] in sight, (mark, sight[:2]))
    at = await browser.run(lambda: page.evaluate(WORD_AT, "notes.md"))
    await browser.run(lambda: page.mouse.click(*at))
    ok = await shows(browser, page, "What the run did.")
    tab = await browser.run(lambda: page.get_by_role("tab", name="notes.md").count())
    check("a click on a path in it (relative to the job's directory): the Markdown view, rendered, in a subtab of its own",
          ok and tab == 1 and await shows(browser, page, "Run notes"))
    if PHONE: # (in the text's place; a tap on a heading goes back to the text)
      entry = lambda: page.locator(".slurp-two-list").get_by_text("Results", exact=True)
      await to_contents(browser, page)
      check("…its table of contents", await visible(browser, entry))
      await browser.run(lambda: entry().click())
    else:
      check("…its table of contents", await browser.run(lambda: page.get_by_text("Results", exact=True).filter(visible=True).count()) >= 2)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_markdown-{BROWSER}.png")))
    async def new_tab():
      async with ctx.expect_page(timeout=10000) as opened:
        await page.get_by_role("link", name="the site").click()
      other = await opened.value
      url = other.url
      await other.close()
      return url, page.url
    url, here = await browser.run(new_tab)
    check("a web address in it: a new browser tab; slurp's page stays", "example.org/results" in url and "token=" in here, (url, here))
    await browser.run(lambda: page.get_by_role("link", name="the log").click())
    ok = await browser.run(lambda: page.get_by_role("tab", name="slurm-9001.err").filter(visible=True).count())
    check("…a link to a path: opens it in slurp (its subtab, open already: shown)", ok == 1 and await shows(browser, page, "needle: see notes.md"))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_pager-{BROWSER}.png")))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_pager")
    browser.stop()
    await to_job_list(app, pilot)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    if saved is not None:
      with open(err, "w") as f:
        f.write(saved)
    if os.path.exists(notes):
      os.unlink(notes)
