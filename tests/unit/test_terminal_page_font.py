"""The terminal page takes Roboto Mono from the holder, whatever way textual-serve's template asks Google for it"""
import re

from slurp.links import holder as hd

TEMPLATES = {
  "textual-serve's (css)": """<!DOCTYPE html>
<html>
  <head>
    <link rel="stylesheet" href="/static/css/xterm.css" />

    <link
      rel="stylesheet"
      href="https://fonts.googleapis.com/css?family=Roboto%20Mono"
    />
    <script src="/static/js/textual.js"></script>
  </head>""",
  "css2, preconnects, href before rel": """<html><head>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@400;700&display=swap" rel="stylesheet">
    <link rel='preload' href='https://fonts.gstatic.com/s/robotomono/v23/x.woff2' as='font' crossorigin>
    <link rel="stylesheet" href="/static/css/xterm.css" />
  </head>""",
  "protocol-relative": """<html><head>
    <link rel="stylesheet" href="//fonts.googleapis.com/css2?family=Roboto+Mono">
    <style>@import url(//fonts.gstatic.com/x.css);</style>
    <link rel="stylesheet" href="/static/css/xterm.css" />
  </head>""",
  "an @import": """<html><head><style>@import url("https://fonts.googleapis.com/css2?family=Roboto+Mono");
    @import 'https://fonts.googleapis.com/css?family=Roboto+Mono'; body { background: #000; }</style></head>""",
}


def test_the_terminal_page_asks_no_one_else_for_its_font(check):
  for name, template in TEMPLATES.items():
    page = hd.own_fonts(template)
    links = re.findall(r'<link\b[^>]*>', page)
    ours = [link for link in links if hd.TEXT_FONT_CSS in link]
    check(f"{name}: nothing from Google", "googleapis" not in page and "gstatic" not in page, page)
    check("…slurp's Roboto Mono as a stylesheet, once", len(ours) == 1 and 'rel="stylesheet"' in ours[0], ours)
    check("…the page's other links stay", '<link rel="stylesheet" href="/static/css/xterm.css" />' in page or "xterm" not in template, links)
    if "@import" in template:
      check("…the imports point at it", page.count(f'@import url("{hd.TEXT_FONT_CSS}")') == template.count("@import")
            and ("body { background: #000; }" in page or "body {" not in template), page)
