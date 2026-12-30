"""The page on a phone (web/narrow.py), as far as it can be seen without a browser: its stylesheet comes last and has
one condition; what the header has no room for is in ☰ and in ⋮, following what it is a twin of; what is typed in a field
is taken as it is. How it looks: tests/e2e/test_web_phone.py, and every test_web_* with SLURP_PHONE=1."""
import re

import pytest

pytest.importorskip("nicegui")

from categorykit import opened, until  # noqa: E402
from slurp.web import narrow, theme, viewbox  # noqa: E402


def test_the_stylesheet(check):
  style = theme.head().split("</style>")[0]
  check("the phone's rules come after all others (they must win)", style.endswith(narrow.css()) and style.count(narrow.css()) == 1)
  check("one condition for a phone, one for a finger on it, and their opposites, in the page's style", style.count("@media (max-width: 700px)") == 3
        and [style.count(f"@media {which} {{") for which in (narrow.NARROW, narrow.WIDE, narrow.FINGER, narrow.NO_FINGER)] == [2, 1, 1, 1])
  check("…the opposite: wide enough and (high enough, wider still, or with a mouse)", narrow.WIDE ==
        "not (((max-width: 700px)) or ((max-height: 500px) and (max-width: 950px) and (hover: none)))", narrow.WIDE)
  check("…a finger: a phone, and what points on it is coarse", narrow.FINGER ==
        "(max-width: 700px) and (pointer: coarse), (max-height: 500px) and (max-width: 950px) and (hover: none) and (pointer: coarse)", narrow.FINGER)
  check("the braces of its blocks are closed", narrow.css().count("{") == narrow.css().count("}"))
  asked = re.findall(r'matchMedia\("([^"]*)', theme.head())
  check("each script of the page's head asks for a condition, none for the name it is written by", narrow.NARROW in asked and all(a.startswith("(") for a in asked), asked)


def test_fields_take_what_is_typed(check, core):
  from nicegui import ui
  from test_pages import simulate
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      name, text = ui.input("name"), ui.textarea("text")
      prose = ui.input("why").props(theme.PROSE)
    for field in (name, text):
      check("a phone's keyboard changes nothing in it", (field.props.get("autocapitalize"), field.props.get("autocorrect"), field.props.get("spellcheck"))
            == ("off", "off", "false"), dict(field.props))
    check("…but in prose (notes, a reason): capitals, corrections, the spell check", (prose.props.get("autocapitalize"), prose.props.get("autocorrect"),
          prose.props.get("spellcheck")) == ("sentences", "on", "true"), dict(prose.props))
  simulate(core, scenario)


def test_what_the_header_has_no_room_for(check, core):
  from nicegui import ui
  from test_pages import simulate
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    panel = view.panels[11]
    words = lambda e: "".join(getattr(d, "text", "") for d in e.descendants())
    twins = [e for e in user.client.elements.values() if isinstance(e, ui.menu_item) and str(e.props.get("data-testid", "")).startswith("tab-action-")
             and any(p is panel.box for p in e.ancestors())]
    check("⋮ beside the subtabs: the three buttons again, their words", [words(e) for e in twins] == ["Shell on the cluster", "Open a directory…", "Map a directory…"],
          [words(e) for e in twins])
    check("☰: This slurp in your browser…, there while the header's own is", view.narrow_items["web_view"].visible == view.links.web.visible)
    view.hub.dispatch(None, "update", {"version": "99.1"})
    ok = await until(core, lambda: view.update_entry.visible, 3)
    check("☰: ⬆ slurp <version>, as the header's, while a newer one is known", ok and words(view.update_entry) == "⬆ slurp 99.1" == view.update_button.text,
          (view.update_entry.visible, words(view.update_entry)))
  simulate(core, scenario)


def test_the_views_boxes(check, core):
  """What web/viewbox.py's script goes by: each view's box, each panel's, by its class (what it does: tests/e2e/test_web_views.py)"""
  from test_pages import simulate
  async def scenario(user, server):
    view = await opened(user, server, core)
    check("its script is in the page's head", viewbox.JS in theme.head() and ".slurp-view, .slurp-views" in viewbox.JS and ".slurp-fill" in viewbox.JS)
    with view.area:
      panel = view.show_cluster(11)
      panel.open_job("9001")
      view.show_transfers("endpoints")
    boxes = {**panel.fixed, **{name: box for name, (_, box, _) in panel.views.items()}, **view.transfers().fixed}
    check("the boxes of a tab's views, those that stay and one opened, and of Transfers'", len(boxes) == 5 and all(viewbox.BOX in b.classes for b in boxes.values()),
          {name: b.classes for name, b in boxes.items()})
    check("the panels' boxes", all(viewbox.PANEL in p.box.classes for p in (panel, view.transfers())))
  simulate(core, scenario)
