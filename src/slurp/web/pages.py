"""The pages of the web UI. One page, at /: its address keeps the web link's token, which every reload needs (NiceGUI
reloads a page with its address), so the UI never moves to another address; views change inside the page.

What it shows comes from the server's core (the app's, built on Textual's loop and handed over as plain data): the
pages only read it."""

import json

from ..links.phones import phone_id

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
      notice(window.slurpGone || "slurp is not reachable from here: its link ended or has a new address, or the connection is down.", true);
    }
  }, 1000);
})();
</script>""" % (json.dumps(DOWN), json.dumps(BACK))

# A phone that is signed in needs nothing but slurp itself to open it again (its key). So a page of it that was told "Session
# ended.", as slurp was quit, says that it waits, asks for slurp as long as it is looked at, and loads itself anew then. It asks
# as NiceGUI does for a page that lost its connection (NiceGUI-Check: the holder's web_ui_page): 303, or 204 with a live ticket:
# signed in; 403: it was removed, there is nothing to wait for
WAITS = "This page comes back by itself when slurp runs again."
GONE_PHONE = "slurp is not reachable. Is Tailscale switched on on this phone? Is the computer awake, with slurp running?"
PHONE_SCRIPT = """<script>
(function () {
  window.slurpGone = %s; // (GONE_SCRIPT's words, here)
  let asking = false;
  async function look() {
    if (asking || document.hidden || !window.slurpEnded) return;
    asking = true;
    const c = new AbortController(), late = setTimeout(() => c.abort(), 8000);
    let r = null;
    try { r = await fetch("/", {headers: {"NiceGUI-Check": "phone"}, redirect: "manual", cache: "no-store", signal: c.signal}); } catch {}
    clearTimeout(late);
    asking = false;
    if (r && (r.type === "opaqueredirect" || r.status === 204)) return location.reload();
    let p = document.getElementById("slurp-waits");
    if (r && r.status === 403) return p?.remove();
    if (p) return;
    p = document.createElement("p"); p.id = "slurp-waits"; p.textContent = %s;
    p.style.cssText = "margin: 8px 20px 16px; font-size: 16px; opacity: .75";
    document.querySelector("#slurp-ended > p")?.after(p);
  }
  setInterval(look, 5000);
  document.addEventListener("visibilitychange", look);
  addEventListener("online", look);
})();
</script>""" % (json.dumps(GONE_PHONE), json.dumps(WAITS))

def build(server):
  """Register the pages (again: NiceGUI's test fixture clears them; a page registered again replaces the old one)"""
  from fastapi import Request
  from nicegui import Client, ui
  from . import download, theme
  from .away import KEEP
  from .view import BrowserView
  download.route(server) # (the files a page offers its browser)

  @ui.page("/", reconnect_timeout=KEEP)
  async def index(client: Client, request: Request):
    server.page_opened(client, request)
    ui.add_head_html(theme.head())
    theme.field_defaults()
    ui.colors(**theme.colors())
    ui.add_body_html(GONE_SCRIPT)
    if phone_id(request.headers.get("x-slurp-link")) is not None:
      ui.add_body_html(PHONE_SCRIPT)
    BrowserView(server, client).build()
