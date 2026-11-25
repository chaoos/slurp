"""The web UI's page in NiceGUI's simulated browser (no JavaScript): what it shows of the app (its core)."""
import asyncio

import pytest

pytest.importorskip("nicegui")


def simulate(core, scenario):
  """Run scenario(user, server) against the web UI's pages (a User of NiceGUI's: a simulated browser tab)"""
  async def run():
    from nicegui.testing.user_simulation import user_simulation
    from slurp.web import pages
    from slurp.web.server import WebServer
    async with user_simulation() as user:
      server = WebServer(core)
      pages.build(server) # (after the simulation began: it clears the pages)
      await scenario(user, server)
  asyncio.run(run())


def tab_rows(user):
  from nicegui import ui
  tables = list(user.find(ui.table).elements)
  return [(r["name"], r["where"], r["connection"], r["level_class"]) for r in tables[0].rows] if tables else None


def test_the_tabs_and_their_connections(check, core):
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("slurp")
    await user.should_see("Tabs")
    rows = tab_rows(user)
    check("the page shows the app's tabs: name, where, the state of the connection (coloured by its health)",
          rows == [("Local", "this machine", "● local", "text-positive"),
                   ("daint", "user@daint.alps.cscs.ch", "● healthy · 12 ms", "text-positive"),
                   ("jureca", "jureca", "○ not connected", "text-warning")], rows)
    core.rows[2] = dict(core.rows[2], connection="◌ connecting", level="warn")
    core.rows.append({"id": 3, "name": "new", "where": "new", "connection": "○ not connected", "level": "warn"})
    server.push(None, "tabs", core.tabs()) # (as the app publishes them: from another thread, through NiceGUI's loop)
    for _ in range(30):
      await asyncio.sleep(0.05)
      if tab_rows(user) and len(tab_rows(user)) == 4:
        break
    rows = tab_rows(user)
    check("it follows what the app publishes: a connection's new state, a new tab",
          rows and rows[2][2] == "◌ connecting" and rows[3][0] == "new", rows)
    check("the page knows which web link it came through (none here: no holder in front)", list(server.pages.values()) == [""], server.pages)
  simulate(core, scenario)
