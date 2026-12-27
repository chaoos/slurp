"""The picture of how a transfer's data flows, in the web UI (web/flow.py): a Mermaid flowchart from the description
the terminal draws in characters (transferview.flow): the boxes with their marks, names and what runs there, the
arrows with what they say and the bandwidth measured, moving while it runs; then how a direct route logs in and the
estimate. Whatever is in a name stays text. (Drawn by Mermaid in a real browser: tests/e2e/test_web_transfers_tab.py.)"""
import pytest

pytest.importorskip("nicegui")

from slurp import transferview as TV  # noqa: E402

LAB = {"name": "lab", "mark": "●", "style": "bold green", "remote": True}
JEDI = {"name": "jedi", "mark": "○", "style": "dim", "remote": True}
HERE = {"name": "Local", "mark": "⌂", "style": "green", "remote": False}


def test_the_flowchart(check):
  from slurp.web.flow import mermaid_text
  relay = TV.flow("relay", "slurp", LAB, JEDI, "lab", "jedi")
  text = mermaid_text(relay, moving=3, rate=12 * 2 ** 20)
  lines = text.split("\n")
  check("a relay between two clusters: left to right, the source, slurp between them, the destination", lines[0] == "flowchart LR"
        and lines[1] == "  b0[\"<span class='text-green-8 text-weight-bold'>●</span> <span class='text-weight-bold'>lab</span>"
                        "<br/><small class='text-grey-6'>rsync (sends)</small>\"]"
        and lines[2] == "  b1([\"<span class='text-cyan-8 text-weight-bold'>⇄ slurp</span><br/><small class='text-grey-6'>passes the bytes</small>\"])"
        and lines[3].startswith("  b2[\"<span class='text-grey-6'>○</span> <span class='text-weight-bold'>jedi</span>"), lines[:4])
  check("…on each arrow what it says, under it the bandwidth measured; moving while it runs",
        lines[4] == "  b0 e0@-- \"<i>relay</i><br/><span class='text-cyan-8 text-weight-bold'>12.0 MiB/s</span>\" --> b1"
        and lines[5] == "  e0@{ animate: true }" and lines[6].startswith("  b1 e1@-- \"<i>relay</i>") and lines[7] == "  e1@{ animate: true }", lines[4:8])
  check("…what passes the data is marked", lines[-2:] == ["  classDef mover stroke:#0097a7", "  class b1 mover"], lines[-2:])
  text = mermaid_text(TV.flow("direct-push", "job", LAB, None, "lab", "jedi", job="9201", login="key"), measuring=True)
  check("not running: nothing moves; the bandwidth not measured yet: said; a tab that is not open: ✕; what runs where, with its job",
        "animate" not in text and "<span class='text-grey-6'>measuring …</span>" in text and "<span class='text-red-8'>✕</span>" in text
        and "rsync logs in to jedi with the temporary key (transfer job 9201)" in text and "<i>push · key</i>" in text, text)
  text = mermaid_text(TV.flow("same-fs", "detached", HERE, HERE, 'my "data" <b>#1 & style: x#2;', "Local"))
  check("a name stays text, whatever is in it (quotes, tags, Mermaid's own words)",
        "my #quot;data#quot; #lt;b#gt;#35;1 #amp; sty<wbr>le: x#35;2#59;" in text and '"data"' not in text and "<b>" not in text, text)
  hostile = "%%{init: {'theme': 'dark'}}%% $$x^2$$$ `code` a\rb\tc\x00d\u2028e classDef z"
  drawn = mermaid_text(TV.flow("relay", "slurp", LAB, JEDI, hostile, "jedi"))
  label = drawn.split("\n")[1]
  check("…a directive (%%{…}%%), a formula ($$…$$), markdown (a backtick): none of their signs is left for Mermaid ($$ also in codes: broken)",
        "#37;#37;#123;init: #123;#39;theme#39;: #39;dark#39;#125;#125;#37;#37; #36;<wbr>#36;x^2#36;<wbr>#36;<wbr>#36; #96;code#96;" in label
        and not any(sign in label.replace("<span class='", "").replace("'>", "").replace("<small class='", "") for sign in "%{}$`'"), label)
  check("…a line break, a tab, any control character: a blank (a label is one line)", "a b c d e class<wbr>Def z" in label
        and len(drawn.split("\n")) == len(mermaid_text(TV.flow("relay", "slurp", LAB, JEDI, "lab", "jedi")).split("\n")), drawn)
  check("no bandwidth: only the arrow's words", "<i>same filesystem</i>\" -->" in text, text)


def test_the_picture_in_a_page(check, core):
  from nicegui import ui
  from test_pages import simulate
  from slurp.web.flow import flow_picture
  async def scenario(user, server):
    await user.open("/")
    with user.client.content:
      picture = flow_picture(TV.flow("direct-pull", "detached", LAB, JEDI, "lab", "jedi", login="you"), estimate="about 12 min at 40 MiB/s")
      none = flow_picture()
    text = "".join(getattr(e, "text", "") for e in picture.login.default_slot.children)
    check("the picture: a Mermaid diagram of the flow", isinstance(picture.picture, ui.mermaid) and picture.picture.content == picture.content
          and "<i>pull · your login</i>" in picture.content, picture.content)
    check("…under it how the direct route logs in, and the estimate", text.startswith("you ── password, code ──▶ lab")
          and picture.login.visible and picture.estimate.text == "⏱ about 12 min at 40 MiB/s" and picture.estimate.visible, (text, picture.estimate.text))
    check("no flow yet: no picture (Mermaid would draw an error for an empty one)", none.picture is None and not none.box.visible)
    sent = picture.picture
    picture.update(TV.flow("direct-pull", "detached", LAB, JEDI, "lab", "jedi", login="you"), estimate="about 12 min at 40 MiB/s")
    check("the same flow again: not drawn anew", picture.picture is sent and picture.picture.content == picture.content)
    picture.update(TV.flow("relay", "slurp", LAB, JEDI, "lab", "jedi"), moving=0, rate=2 ** 20)
    check("another flow: drawn; no login line, no estimate", "1.0 MiB/s" in picture.picture.content and not picture.login.visible
          and not picture.estimate.visible, picture.picture.content)
    none.update(TV.flow("relay", "slurp", LAB, JEDI, "lab", "jedi"))
    check("a flow for the one that had none: its picture, first in its box", none.picture is not None and none.box.visible
          and none.box.default_slot.children[0] is none.picture)
    check("a phone's, after it: the same flow from top to bottom, one of the two shown", none.box.default_slot.children[1] is none.narrow
          and none.narrow.content == none.picture.content.replace("flowchart LR", "flowchart TB", 1) != none.picture.content
          and "slurp-wide" in none.picture.classes and "slurp-narrow" in none.narrow.classes, none.narrow.content[:40])
    check("…drawn anew with it", "1.0 MiB/s" in picture.narrow.content and picture.narrow.content.startswith("flowchart TB"), picture.narrow.content)
  simulate(core, scenario)
