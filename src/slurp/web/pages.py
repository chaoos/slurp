"""The pages of the web UI. One page, at /: its address keeps the web link's token, which every reload needs (NiceGUI
reloads a page with its address), so the UI never moves to another address; views change inside the page.

What it shows comes from the server's core (the app's, built on Textual's loop and handed over as plain data): the
pages only read it."""


# A page that loses slurp without being told (its link's address went away, e.g. a Cloudflare tunnel replaced, or its
# connection is down for long) says so after a minute, instead of staying under NiceGUI's "Connection lost. Trying to
# reconnect..." for good; it goes away when the page reconnects. A browser that keeps no cookies is told at once.
GONE_SCRIPT = """<script>
(function () {
  var since = null;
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
  setInterval(function () {
    var s = window.socket, box = document.getElementById("slurp-gone");
    if (window.slurpEnded) return; // (it was told: "Session ended.")
    if (!s || s.connected) { since = null; if (box) box.remove(); return; }
    if (since === null) { since = Date.now(); return; }
    if (Date.now() - since > 60000) {
      notice("slurp is not reachable from here: its link ended or has a new address, or the connection is down.", true);
    }
  }, 5000);
})();
</script>"""

def build(server):
  """Register the pages (again: NiceGUI's test fixture clears them; a page registered again replaces the old one)"""
  from fastapi import Request
  from nicegui import Client, ui
  from . import download
  from .view import BrowserView
  download.route(server) # (the files a page offers its browser)

  @ui.page("/")
  async def index(client: Client, request: Request):
    server.page_opened(client, request)
    ui.add_body_html(GONE_SCRIPT)
    BrowserView(server, client).build()
