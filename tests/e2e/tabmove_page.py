"""A page with a movable row of tabs for test_web_tabmove.py: Transfers pinned, four tabs with a ✕; what the page
has (its tabs' order, the tab chosen, a ✕ clicked) in #order and #said; #fill: the chosen tab gets its icon and its whole
name (as a view that was still asked for when its subtab opened). python tabmove_page.py PORT"""
import sys

from nicegui import context, ui

from slurp.web import tabmove, theme


@ui.page("/")
def page():
  ui.add_head_html(theme.head())
  tabmove.listen(context.client)
  said = ui.label("").props("id=said")
  tabs = tabmove.movable(ui.tabs(on_change=lambda e: said.set_text(f"chose {e.value}")).props("dense inline-label no-caps").classes("slurp-nav")) # (as the header's)
  with tabs:
    tabmove.pinned(ui.tab("Transfers"))
    for name in ("alpha", "beta", "gamma", "delta"):
      with ui.tab(name):
        ui.button(icon="close").props("flat dense round size=xs").on("click.stop", lambda name=name: said.set_text(f"closed {name}"))
  order = ui.label("").props("id=order")
  def fill():
    tab = next(t for t in tabs.default_slot.children if t.props.get("name") == tabs.value)
    tab.props("icon=description").props["label"] = tab.props["name"] + " and more"
    tab.update()
  ui.button("fill", on_click=fill).props("id=fill")
  ui.timer(0.1, lambda: order.set_text(",".join(t.props.get("name") for t in tabs.default_slot.children)))

ui.run(host="127.0.0.1", port=int(sys.argv[1]), show=False, reload=False) # (without host NiceGUI listens on every network interface)
