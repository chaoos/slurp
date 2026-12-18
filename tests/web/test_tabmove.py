"""Tabs moved with the mouse (web/tabmove.py), in NiceGUI's simulated browser: what the browser says when a tab is
dropped (the page's event "slurp_tab_moved") moves it in its row, for the header's cluster tabs and for a panel's
subtabs; the pinned tabs (Transfers, Overview, All transfers and Endpoints) stay first; the order is the page's own (the
app's rows keep theirs, a tab added comes last, one closed goes); what is not a movable tab stays. The browser's drag
itself, in a real browser: tests/e2e/test_web_tabmove.py."""
import pytest

from nicekit import emit
from tabskit import opened, until, values, with_tabs

pytest.importorskip("nicegui")


def dropped(user, tab, before=None):
  """The browser dropped a tab before another (None: at the end of its row)"""
  from slurp.web import tabmove
  emit(user.client.layout, tabmove.EVENT, {"tab": tab.html_id, "before": before.html_id if before is not None else None})

def names(tabs):
  return [t.props.get("name") for t in tabs.default_slot.children]


def test_tabs_move(check, core):
  from slurp.web import tabmove
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    item = view.tab_items
    check("the header's tabs and a panel's subtabs are movable; Transfers, Overview are pinned", tabmove.MOVABLE in view.tabs.classes
          and tabmove.PINNED in view.transfers_tab.classes and names(view.tabs) == ["transfers", "10", "11", "12"], names(view.tabs))
    dropped(user, item[12], item[10])
    check("a tab dropped before another: it goes there (this page's order)", names(view.tabs) == ["transfers", "12", "10", "11"]
          and view.tab_order() == [12, 10, 11] and [r["id"] for r in core.rows] == [10, 11, 12], names(view.tabs))
    dropped(user, item[12])
    check("…dropped at the end of the row: it goes last", view.tab_order() == [10, 11, 12], view.tab_order())
    dropped(user, item[11], view.transfers_tab)
    check("…before a pinned tab: it goes after it (Transfers stays first)", names(view.tabs) == ["transfers", "11", "10", "12"], names(view.tabs))
    dropped(user, view.transfers_tab, item[12])
    check("a pinned tab does not move", names(view.tabs)[0] == "transfers", names(view.tabs))
    added = (await core.tab_add(values(destination="eiger"), by="")).get("uid")
    await until(core, lambda: added in view.tab_items, 3)
    check("a tab added: last; the others keep this page's order", view.tab_order() == [11, 10, 12, added], view.tab_order())
    await core.tab_close(10, by="")
    await until(core, lambda: 10 not in view.tab_items, 3)
    check("a tab closed: gone; the others keep this page's order", view.tab_order() == [11, 12, added], view.tab_order())
    # ---- a panel's subtabs
    with view.area: # (as a click of the page does it: in its slot)
      panel = view.show_cluster(11)
      panel.show_jobs()
      panel.open_view("a", lambda box: None)
      panel.open_view("b", lambda box: None)
    tabs = panel.subtabs
    tab = {t.props.get("name"): t for t in tabs.default_slot.children}
    check("a tab's subtabs are movable, Overview pinned", tabmove.MOVABLE in tabs.classes and tabmove.PINNED in tab["overview"].classes
          and names(tabs) == ["overview", "jobs", "a", "b"], names(tabs))
    dropped(user, tab["b"], tab["jobs"])
    check("a subtab dropped before another: it goes there", names(tabs) == ["overview", "b", "jobs", "a"], names(tabs))
    dropped(user, tab["a"], tab["overview"])
    check("…before Overview: after it", names(tabs) == ["overview", "a", "b", "jobs"], names(tabs))
    dropped(user, tab["overview"])
    check("…Overview does not move", names(tabs)[0] == "overview", names(tabs))
    dropped(user, tab["a"], item[12])
    check("a subtab dropped before a tab of another row: it stays", names(tabs) == ["overview", "a", "b", "jobs"] and view.tab_order() == [11, 12, added])
    with view.area:
      panel.close_view("a")
    check("…closed: gone, the others keep their order", names(tabs) == ["overview", "b", "jobs"], names(tabs))
    # ---- the Transfers tab's subtabs
    with view.area:
      view.show_transfers()
    await until(core, lambda: view.transfers_panel is not None, 2)
    subtabs = view.transfers_panel.subtabs
    check("the Transfers tab's subtabs are movable, All transfers and Endpoints pinned", tabmove.MOVABLE in subtabs.classes
          and all(tabmove.PINNED in t.classes for t in subtabs.default_slot.children), names(subtabs))
    # ---- what is not a movable tab
    check("not a tab of a movable row, an id not of the page, nothing: nothing moves", not tabmove.move(user.client, {"tab": view.connection.html_id})
          and not tabmove.move(user.client, {"tab": "ng-999999"}) and not tabmove.move(user.client, None) and not tabmove.move(user.client, {"tab": "x"}))
  simulate(core, scenario)
