"""A Markdown file in the web UI (web/markdownview.py, NiceGUI's simulated browser): rendered (in a worker), its table of
contents, a link to a relative path opened in slurp, Reload. (A web address and a heading of it: the browser's own,
tests/e2e/web_pager_scenarios.py.)"""
import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from test_pager import local_tab, opened, until  # noqa: E402


def test_markdown(check, core, tmp_path):
  (tmp_path / "docs").mkdir()
  (tmp_path / "docs" / "setup.txt").write_text("set up\n")
  md = tmp_path / "README.md"
  md.write_text("# Runs\n\nSee [the setup](docs/setup.txt), <https://example.org> and [Results](#results).\n\n"
                "```python\nprint('hi')\n```\n\n## Results &amp; plots\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
  local_tab(core)
  async def scenario(user, server):
    from slurp.web.markdownview import MarkdownView
    panel, v = await opened(user, str(md))
    ok = await until(lambda: "<h1>" in v.doc.props.get("innerHTML", ""))
    check("a Markdown file: in its view, rendered (in a worker: the element's content stays empty)", ok and isinstance(v, MarkdownView)
          and "<table>" in v.doc.props["innerHTML"] and v.doc.content == "" and v.doc.props.get("sanitize") is True, v.doc.props.get("innerHTML"))
    toc = [label.text for label in v.toc.descendants() if hasattr(label, "text")]
    check("its table of contents: its headings", toc == ["Runs", "Results & plots"], toc)
    emit(v.doc, "click", "docs/setup.txt")
    key = f"path {tmp_path}/docs/setup.txt"
    ok = await until(lambda: key in panel.views and panel.views[key][2] is not None)
    check("a link to a relative path: opened in slurp (relative to the file's directory)", ok, list(panel.views))
    emit(v.doc, "click", "mailto:me@example.org")
    emit(v.doc, "click", "gone.txt")
    await user.should_see("no existing file or directory named gone.txt")
    check("…another kind of address: nothing; a path that is not there: said", len(panel.views) == 2, list(panel.views))
    md.write_text("# Changed\n")
    v.reload()
    ok = await until(lambda: "Changed" in v.doc.props.get("innerHTML", ""))
    check("Reload: read again", ok)
    back = next(b for b in v.box.descendants() if getattr(b, "text", "") == "Contents")
    check("a phone shows the text, its headings behind Contents", v.panes.shows == "doc" and back.visible and "slurp-narrow" in back.classes)
    emit(back, "click", {})
    check("…Contents: them", v.panes.shows == "list" and not back.visible)
    md.write_text("no headings\n")
    v.reload()
    ok = await until(lambda: "no headings" in v.doc.props.get("innerHTML", ""))
    check("…a text without any: the text, no Contents", ok and v.panes.shows == "doc" and not back.visible, v.panes.shows)
  from test_pages import simulate
  simulate(core, scenario)


def test_markdown_unreadable(check, core, tmp_path):
  """A Markdown file that cannot be read: said, also in its subtab (it was left empty)"""
  import os
  md = tmp_path / "secret.md"
  md.write_text("# x\n")
  os.chmod(md, 0)
  local_tab(core)
  async def scenario(user, server):
    panel, v = await opened(user, str(md))
    ok = await until(lambda: v.note.text.startswith("cannot read"))
    check("said in its place", ok and v.note.visible, v.note.text)
  from test_pages import simulate
  try:
    simulate(core, scenario)
  finally:
    os.chmod(md, 0o600)


def test_markdown_not_read(check, core, tmp_path, monkeypatch):
  """Reading it failed otherwise (said in a toast): its place says so too (its spinner turned for good), and a Reload reads it"""
  from slurp.web import markdownview
  md = tmp_path / "notes.md"
  md.write_text("# Notes\n")
  local_tab(core)
  render = markdownview.render
  def broken(text):
    raise ValueError("no such luck")
  monkeypatch.setattr(markdownview, "render", broken)
  async def scenario(user, server):
    panel, v = await opened(user, str(md))
    ok = await until(lambda: not v.spin.visible)
    check("said in its place, nothing turns", ok and v.note.visible and v.note.text == f"{md} was not read", (v.spin.visible, v.note.text))
    monkeypatch.setattr(markdownview, "render", render)
    v.reload()
    said = v.note.text
    ok = await until(lambda: "Notes" in v.doc.props.get("innerHTML", ""))
    check("Reload: it says that it reads, then the text", ok and said == "reading …" and not v.note.visible, said)
    monkeypatch.setattr(markdownview, "render", broken)
    v.reload()
    ok = await until(lambda: not v.spin.visible)
    check("…and once more, in vain: the text stays, over it that it is the one before", ok and v.note.text == f"{md} was not read again" and "Notes" in v.doc.props["innerHTML"], v.note.text)
  from test_pages import simulate
  simulate(core, scenario)
