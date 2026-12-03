"""The pages of the web UI. One page, at /: its address keeps the web link's token, which every reload needs (NiceGUI
reloads a page with its address), so the UI never moves to another address; views change inside the page.

What it shows comes from the server's core (the app's, built on Textual's loop and handed over as plain data): the
pages only read it."""

import json


# The pill at the top while the page's connection to slurp is down (a second or more: the page is dimmed and takes no
# clicks meanwhile), and the toast when it is back (drafts, for Roman's OK)
DOWN = "slurp not reachable · reconnecting…"
BACK = "slurp is reachable again"

# A page that loses slurp without being told (its link's address went away, e.g. a Cloudflare tunnel replaced, or its
# connection is down for long) says so after a minute, instead of staying under NiceGUI's "Connection lost. Trying to
# reconnect..." for good; it goes away when the page reconnects. A browser that keeps no cookies is told at once.
GONE_SCRIPT = """<script>
(function () {
  var since = null, DOWN = %s, BACK = %s;
  function notice(text, again) {
    var box = document.getElementById("slurp-gone");
    if (!box) {
      box = document.createElement("div"); box.id = "slurp-gone";
      box.style.cssText = "position:fixed;inset:0;z-index:10000;background:rgba(255,255,255,.96);color:#222;" +
        "font:18px system-ui,sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px";
      var p = document.createElement("p"); p.id = "slurp-gone-text"; box.appendChild(p);
      if (again) {
        var b = document.createElement("button"); b.textContent = "Reload"; b.onclick = function () { location.reload(); };
        b.style.cssText = "font:inherit;padding:4px 16px;cursor:pointer;border:1px solid #888;border-radius:4px;background:#f4f4f4";
        box.appendChild(b);
      }
      document.body.appendChild(box);
    }
    document.getElementById("slurp-gone-text").textContent = text;
  }
  if (!navigator.cookieEnabled) {
    notice("This page needs cookies for its address (a ticket of this browser): allow them, then reload.", true);
    return;
  }
  var pill = document.createElement("div"); pill.id = "slurp-down"; pill.textContent = DOWN;
  document.body.appendChild(pill);
  setInterval(function () {
    var s = window.socket, box = document.getElementById("slurp-gone"), body = document.body;
    if (window.slurpEnded) { body.classList.remove("slurp-down"); return; } // (it was told: "Session ended.")
    if (!s || s.connected) {
      if (body.classList.contains("slurp-down") && window.Quasar) {
        Quasar.Notify.create({message: BACK, position: "bottom-right", icon: "check_circle", timeout: 4000,
                              classes: "slurp-toast slurp-toast-positive"});
      }
      since = null; body.classList.remove("slurp-down"); if (box) box.remove(); return;
    }
    if (since === null) { since = Date.now(); return; }
    body.classList.add("slurp-down"); // (down for a second or more: not a blink of the socket)
    if (Date.now() - since > 60000) {
      notice("slurp is not reachable from here: its link ended or has a new address, or the connection is down.", true);
    }
  }, 1000);
})();
</script>""" % (json.dumps(DOWN), json.dumps(BACK))

def build(server):
  """Register the pages (again: NiceGUI's test fixture clears them; a page registered again replaces the old one)"""
  from fastapi import Request
  from nicegui import Client, ui
  from . import download, theme
  from .view import BrowserView
  download.route(server) # (the files a page offers its browser)

  @ui.page("/")
  async def index(client: Client, request: Request):
    server.page_opened(client, request)
    ui.add_head_html(theme.head())
    theme.field_defaults()
    ui.colors(**theme.colors())
    ui.add_body_html(GONE_SCRIPT)
    BrowserView(server, client).build()
