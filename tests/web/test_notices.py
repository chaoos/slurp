"""Notifications nobody caused (an automatic reconnect, "connected to", a link event, a warning of slurp's): the app
publishes them by tab, a browser shows those of the tab it shows (the others are not about what it shows)."""
import asyncio

import pytest

pytest.importorskip("nicegui")


def test_notices_of_the_tab_shown(check, core):
  core.rows[1] = dict(core.rows[1], in_tui=True) # (the browser starts on daint)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("user@daint.alps.cscs.ch")
    server.push(11, "notice", ("daint", "connected to user@daint.alps.cscs.ch", "information"))
    server.push(12, "notice", ("jureca", "session jureca broke: no answer", "warning"))
    for _ in range(40):
      await asyncio.sleep(0.05)
      if user.notify.messages:
        break
    await asyncio.sleep(0.2)
    check("the notice of the tab this browser shows: shown", "connected to user@daint.alps.cscs.ch" in user.notify.messages,
          user.notify.messages)
    check("…one of another tab: not", not any("jureca" in m for m in user.notify.messages), user.notify.messages)
  from test_pages import simulate
  simulate(core, scenario)
