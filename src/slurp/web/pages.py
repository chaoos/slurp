"""The pages of the web UI. One page, at /: its address keeps the web link's token, which every reload needs (NiceGUI
reloads a page with its address), so the UI never moves to another address; views change inside the page.

What it shows comes from the server's core (the app's, built on Textual's loop and handed over as plain data): the
pages only read it."""

import json

from ..links import phoneapp
from ..links.phones import phone_id
from .server import END_PAGE, SESSION_ENDED

# The pill at the bottom (on a phone: at the top) while the page's connection to slurp is down (a second or more: the page is dimmed and takes no
# clicks meanwhile), and the toast when it is back (drafts, for Roman's OK). Nothing that does something is kept for later
# either: socket.io would send it when slurp is back, minutes later (a Submit that was given up since; in a shell the second
# command without the first, which was lost as the connection went). Only what is in a field goes along, a terminal's size, and
# which part of a list or a log is in sight. A tap in the first moment, while nothing on the page says so (a phone just unlocked,
# whose page connects again), is done if slurp is there before the page is dimmed; what is typed into a shell never is
DOWN = "slurp not reachable · reconnecting…"
BACK = "slurp is reachable again"
STAYS = "This page has ended, with edits that are not saved. Copy them, then reload." # (over their texts, each with Copy)
AWAY = "slurp is not reachable from here: its link ended or has a new address, or the connection is down." # (after a minute, with Reload)
KEEPS = "Your edits are not saved, and stay on this page until you reload it: copy them, or wait." # (then too, over their texts)

# A page that loses slurp without being told (its link's address went away, e.g. a Cloudflare tunnel replaced, or its
# connection is down for long) says so after a minute, instead of staying under NiceGUI's "Connection lost. Trying to
# reconnect..." for good; it goes away when the page reconnects. A browser that keeps no cookies is told at once. One that loses
# it while it is still loading says so sooner, if its style sheets had come (no script of a page runs before them).
#
# Only time in view counts: a phone stops a page that is not shown, so the first thing the page would see on its return is
# that minutes passed. Back in view (or when the computer woke, or there is a network again) it connects at once, if its
# connection is down, or silent for longer than slurp's pings are apart (12 s: it died unnoticed), not at socket.io's next
# try; web/away.py says how long slurp keeps the page.
#
# What it uses of NiceGUI and socket.io (tests/e2e/test_web_away.py tries each in a browser):
# - window.socket, its manager's "ping" and "reconnect_attempt", opts.query.next_message_id (which messages the page has:
#   NiceGUI says it only at socket.io's own tries, else it loads the page anew), window.nextMessageId;
# - NiceGUI loads the page anew when one try takes 20 s (timeout): in a network that swallows everything that is an
#   error page of the browser's in place of this one. So no try has a time limit of socket.io's, but one of this script's;
# - NiceGUI says again after a drop what slurp said meanwhile, but not what the page said: what is typed into a connection that has
#   died unnoticed (18 s at most) never arrives. An editor even says only what changes, by its place in the text (codemirror.js): with
#   one of them lost, all after it goes to the wrong place, into the file too. So each field and editor that said something since the
#   ping before slurp's last one says what is in it now, as its connection goes: socket.io keeps that for the next one, before what is
#   typed after it. An editor says it as one change that puts the whole text in place of what slurp has (sections, inserted), a
#   terminal its size (a phone turned in a tunnel); and what is in sight of a list, a log, a tree is said again too;
# - when a try fails NiceGUI asks the page's address once whether the page is still there (NiceGUI-Check), and not again until
#   it was connected. Asked in the first moment of a drop the answer is yes (204); so this script goes on asking. And it loads
#   the page anew when it is not: with edits that are not saved the browser asked first, and again with each try, on a page
#   that was dimmed for good (an iPhone's does not ask: they were gone). So its "connect_error" is taken over: what is not
#   saved is shown instead, to copy (another subtab, where it may be, cannot be opened without slurp). Which edits those are the
#   page knows better than slurp, which may not have heard of the last ones: it compares each editor's text with what is saved;
# - an open dialog of Quasar's takes the focus back from whatever is beside it (focusin on the body), so from the text to copy;
# - sessionStorage.__nicegui_tab_closed (TAB_ID: it was read): whether the page of this browser tab was closed: then the next one is its
#   reload, and has its shells (web/shells.py). NiceGUI says so in beforeunload, which iOS does not always send, and no
#   phone when it throws away a page that is not shown: there it is noted as soon as the page is hidden. Not on a computer:
#   a duplicated tab gets a copy of it, and would pass for the reload of the one in the background (server.py gives up a
#   page that was loaded anew); its browser tells the next page that it threw one away (wasDiscarded).
GONE_SCRIPT = """<script>
(function () {
  var DOWN = %s, BACK = %s, STAYS = %s, AWAY = %s, KEEPS = %s, SILENT = 20000, LOOK = 15000, PART = 200000;
  var known = null, seen = 0, tried = 0, looked = 0; // the socket; the last ping of slurp, try to connect, look at the address
  var since = null, back = false, ticked = Date.now(); // down in view since then; the page has just come back; the last tick
  var leaving = false, stays = false; // it is loaded anew (once: that may take long); slurp has it no more, its edits are shown
  var asked = false; // the page's address, since the connection went
  function part(box, kind, text, clicked) {
    var e = document.createElement(kind); e.textContent = text; box.appendChild(e);
    if (clicked) e.onclick = clicked;
    return e;
  }
  function notice(text) {
    var box = document.getElementById("slurp-gone");
    if (!box) {
      box = document.createElement("div"); box.id = "slurp-gone";
      part(box, "p", text).id = "slurp-gone-text";
      part(box, "button", "Reload", reload);
      box.addEventListener("focusin", function (e) { e.stopPropagation(); }); // (a dialog that is open would take it back)
      document.body.appendChild(box);
      if (HTMLScriptElement.supports && HTMLScriptElement.supports("importmap")) // (NiceGUI's words for a browser that is too old hide all else until its code is there)
        ["esm-fallback", "esm-fallback-style"].forEach(function (id) { var e = document.getElementById(id); if (e) e.remove(); });
    }
    document.getElementById("slurp-gone-text").textContent = text;
    return box;
  }
  function reload() { // (location.reload() does nothing in Firefox once one said "stay")
    window.stop(); // (Chromium waits until one of its six connections is free: what still loads may hang on dead ones)
    tried = 0; // (Firefox has ended a try to connect by that, and says so to nobody: if one stays, the next follows at once)
    location.replace(location.pathname + location.search);
  }
  if (!navigator.cookieEnabled) {
    notice("This page needs cookies for its address (a ticket of this browser): allow them, then reload.");
    return;
  }
  var pill = document.createElement("div"); pill.id = "slurp-down"; pill.textContent = DOWN;
  document.body.appendChild(pill);

  function hidden() { return document.visibilityState === "hidden"; }
  function socket() { // (NiceGUI makes it after this script)
    var s = window.socket;
    if (s && s !== known) {
      known = s; seen = tried = Date.now(); since = null;
      s.io.timeout(false);
      s.io.on("ping", function () { seen = Date.now(); before = said; said = new Map(); });
      s.io.on("reconnect_attempt", function () { tried = Date.now(); });
      s.on("connect", function () { seen = Date.now(); asked = leaving = false; setTimeout(again, 1000); }); // (what slurp put into one meanwhile is there)
      s.on("disconnect", again);
      s.off("connect_error"); // (NiceGUI's)
      s.on("connect_error", function (e) {
        if (e.message === "Implicit handshake failed") gone(); // (slurp is there and lets this browser in, without this page)
        else if (!asked) look();
      });
      var emit = s.emit;
      s.emit = function (kind, data) {
        if (kind === "event") {
          var type = kindOf(data), c = getElement(data.id), sight = said.get(data.id) || new Map();
          if (SIGHT.test(type)) sight.set(data.listener_id + (type === "load" ? JSON.stringify(data.args) : ""), data);
          said.set(data.id, sight);
          if (!s.connected && !LASTS.test(type) && (document.body.classList.contains("slurp-down") || c && c.terminal)) return s;
        }
        return emit.apply(s, arguments);
      };
    }
    return s;
  }
  // the events that say how something is (the others do something); those of slurp's lists, logs and HDF5 trees: what is in sight, open
  var LASTS = /^(update:|(resize|ready|view|virtualScroll|expanded|load)$)/, SIGHT = /^(view|virtualScroll|expanded|load)$/;
  function kindOf(data) {
    var e = mounted_app.elements[data.id], listener = e && e.events.find(function (l) { return l.listener_id === data.listener_id; });
    return listener ? listener.type : "";
  }
  function drop() { // what was tapped before the page said that slurp is not there, or before one left: not done later either
    var s = window.socket;
    if (s) s.sendBuffer = s.sendBuffer.filter(function (p) { return p.data[0] !== "event" || LASTS.test(kindOf(p.data[1])); });
  }
  // the elements that said something to slurp since its last ping, and between the two before: each with its last events of SIGHT
  var said = new Map(), before = new Map();
  function again() {
    new Set([...before.keys(), ...said.keys()]).forEach(function (id) {
      say(id);
      new Map([...(before.get(id) || []), ...(said.get(id) || [])]).forEach(function (data) { window.socket.emit("event", data); });
    });
  }
  function say(id) { // what is in a field, in an editor; how big a terminal is
    var c = getElement(id), doc = c && c.editor && c.editor.state.doc;
    if (doc) for (var at = 0, to; ; at = to) { // (in parts, each up to the start of a line: slurp hangs up on a message of more than 1 MB)
      to = Math.min(at + PART, doc.length);
      if (to < doc.length && doc.lineAt(to).from > at) to = doc.lineAt(to).from;
      var text = doc.slice(at, to), all = {sections: [0, text.length], inserted: [text.toJSON()]};
      c.$emit("update:value", at ? {sections: [at, -1, 0, text.length], inserted: [[], text.toJSON()]} : all);
      if (to === doc.length) break;
    }
    else if (c && c.inputValue !== undefined) c.$emit("update:value", c.inputValue);
    else if (c && c.terminal) c.$emit("resize", {cols: c.terminal.cols, rows: c.terminal.rows});
  }
  window.slurpSay = say;
  // the editors one edits a script in: where it is, its text when slurp last said that it is the file's, whether slurp says that it
  // has other edits (it may not have heard of the last ones), whether they were copied out of a notice
  var edited = new Map();
  window.slurpEdited = function (id, path, unsaved) { // (slurp says it; path null: edited no more)
    var c = getElement(id), was = edited.get(id);
    if (path === null || !c || !c.editor) edited.delete(id);
    else edited.set(id, {path: path, unsaved: unsaved, saved: unsaved && was ? was.saved : c.editor.state.doc});
  };
  window.slurpUnsaved = unsaved;
  function unsaved() { // the editors with edits that are neither saved nor copied
    return Array.from(edited.keys()).filter(function (id) {
      var c = getElement(id), e = edited.get(id);
      return !e.copied && (stays || c && c.editor && (e.unsaved || !c.editor.state.doc.eq(e.saved))); // (no editor: its tab was closed)
    });
  }
  window.addEventListener("beforeunload", function (e) { if (unsaved().length) { e.preventDefault(); e.returnValue = ""; } }); // (the browser asks, in its own words)
  var early = setInterval(function () { if (socket()) clearInterval(early); }, 100); // (what is said from the start on)
  function connect(s) { // a new try, now (one that hangs is given up)
    s.io.opts.query.next_message_id = window.nextMessageId;
    tried = Date.now();
    s.disconnect(); s.connect();
  }
  function look() { // is the page still there? (its ticket may have ended, slurp was started again)
    if (leaving || stays) return;
    looked = Date.now(); asked = true;
    fetch(location.href, {headers: {"NiceGUI-Check": "connect_error"}, redirect: "manual", cache: "no-store"}).then(function (r) {
      if (r.status >= 500) asked = false;
      if (!window.slurpEnded && window.socket && window.socket.connected) return;
      var refused = r.status === 401 || r.status === 403;
      if (r.type === "opaqueredirect" || (!window.slurpEnded && refused)) gone(refused);
    }).catch(function () { asked = false; });
  }
  function gone(refused) { // it is not: loaded anew, by its address
    if (leaving || stays) return;
    refused = refused && /[?&]token=/.test(location.search); // (its link ended: all that its address has is a bare refusal)
    if (!window.slurpEnded && unsaved().length) stay(refused);
    else if (refused) (END_PAGE)(ENDED);
    else { leaving = true; reload(); }
  }
  window.slurpStay = stay;
  function stay(ended) { // (ended: its link did)
    var s = window.socket, box = document.getElementById("slurp-gone"), left = unsaved();
    edited.forEach(function (e, id) { if (left.indexOf(id) < 0) edited.delete(id); });
    stays = true; // (from here on slurp may take the editors away)
    if (s.connected) setTimeout(function () { s.disconnect(); }, 300); // (slurp said it: the answer goes first)
    else s.disconnect();
    document.body.classList.remove("slurp-down");
    if (box) box.remove(); // (AWAY's)
    show(box = notice(STAYS));
    if (ended) box.lastChild.onclick = function () { if (unsaved().length) reload(); else (END_PAGE)(ENDED); };
  }
  function show(box) { // the edits that are not saved, each to copy, over Reload
    var last = box.lastChild;
    if (phone && document.activeElement) document.activeElement.blur(); // (its keyboard would cover them)
    unsaved().forEach(function (id) {
      var script = edited.get(id), text, copy;
      function take() { var c = getElement(id); if (c && c.editor) text.value = c.editor.state.doc.toString(); }
      part(box, "p", script.path);
      text = part(box, "textarea", ""); text.readOnly = true; take();
      copy = part(box, "button", "Copy", function () {
        take(); // (the editor may still have the keys)
        text.focus(); text.select();
        if (document.activeElement !== text || !document.execCommand("copy")) return;
        copy.textContent = "Copied"; script.copied = true; // (asked about no more)
      });
    });
    box.appendChild(last);
  }
  function come() { // in view again, awake, or there is a network
    var s = socket(), now = ticked = Date.now();
    if (hidden()) drop();
    if (hidden() || stays) return;
    since = null;
    if (window.slurpEnded) { look(); return; } // (it was told; what opens again, e.g. a phone let in, opens again)
    if (!s || (s.connected && now - seen < SILENT)) return;
    back = true;
    connect(s);
  }
  var phone = matchMedia("(pointer: coarse)").matches;
  if (document.wasDiscarded) try { sessionStorage.__nicegui_tab_closed = "true"; } catch (e) {}
  function closed(yes) {
    try { if (typeof TAB_ID !== "undefined") sessionStorage.__nicegui_tab_closed = yes ? "true" : "false"; } catch (e) {} // (before: NiceGUI has not read it yet)
  }
  document.addEventListener("visibilitychange", function () { if (phone || !hidden()) closed(hidden()); come(); }); // (as a page goes: after pagehide)
  window.addEventListener("pagehide", function () { closed(true); });
  // (asked, one may stay. WebKit says nothing after this as a page goes that is still loading, an iPhone not even this: there it is
  // noted as closed until it is loaded)
  window.addEventListener("beforeunload", function () { setTimeout(function () { if (document.readyState === "complete") closed(phone && hidden()); }, 1000); });
  if (phone) var loading = setInterval(function () { closed(true); }, 100);
  document.addEventListener("readystatechange", function () { // (stopped, it is complete too; not in WebKit)
    if (document.readyState === "complete") { clearInterval(loading); closed(phone && hidden()); }
  });
  window.addEventListener("pageshow", function (e) { if (e.persisted) { closed(phone && hidden()); come(); } });
  window.addEventListener("online", come);
  window.slurpCome = come; // (web/pull.py: a finger pulls the page down)

  setInterval(function () {
    if (Date.now() - ticked > 10000 && !hidden()) come(); // (the computer slept, this page in view)
    var s = socket(), now = ticked = Date.now(), box = document.getElementById("slurp-gone"), body = document.body;
    if (window.slurpEnded) { body.classList.remove("slurp-down"); return; } // (it was told: "Session ended.")
    if (stays) return;
    if (!s && /^http/.test(location.protocol)) { // (NiceGUI has not begun; in a copy that was saved it never does)
      var all = document.readyState === "complete"; // (all that comes is here: some of its code is missing)
      if (hidden()) { since = null; return; }
      if (since === null) since = now;
      if (all && now - since > 3000 && now - looked > LOOK) look();
      if (now - since > (all ? 10000 : 60000) && !box) notice(window.slurpGone || AWAY);
      return;
    }
    if (!s || s.connected) {
      if (body.classList.contains("slurp-down") && !hidden() && !(back && since !== null && now - since < 5000) && window.Quasar) {
        Quasar.Notify.create({message: BACK, position: "bottom-right", icon: "check_circle", timeout: 4000,
                              classes: "slurp-toast slurp-toast-positive"});
      } // (not each time a phone is unlocked)
      since = null; back = false; body.classList.remove("slurp-down");
      if (box) { box.remove(); edited.forEach(function (e) { e.copied = false; }); } // (one edits on)
      return;
    }
    if (hidden()) { since = null; return; }
    if (since === null) { since = now; return; }
    if (!body.classList.contains("slurp-down")) drop();
    body.classList.add("slurp-down"); // (down for a second or more: not a blink of the socket)
    if (now - tried > SILENT) connect(s);
    if (now - since > 5000 && now - looked > LOOK) look();
    if (now - since > 60000 && !box) {
      var edits = unsaved().length;
      box = notice((window.slurpGone || AWAY) + (edits ? " " + KEEPS : ""));
      if (edits) show(box);
    }
  }, 1000);
})();
</script>""".replace("(END_PAGE)(ENDED)", f"({END_PAGE})({json.dumps(SESSION_ENDED)})") % tuple(json.dumps(t) for t in (DOWN, BACK, STAYS, AWAY, KEEPS))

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
  setInterval(look, 5000); // (the moment it is looked at again: GONE_SCRIPT)
  // the phone's own bar over the page has the header's colour, also when Options say light or dark for the web UI
  new MutationObserver(() => {
    const colour = getComputedStyle(document.body).getPropertyValue("--s-panel").trim();
    if (colour) for (const m of document.querySelectorAll('meta[name="theme-color"]')) m.content = colour;
  }).observe(document.body, {attributes: true, attributeFilter: ["class"]});
})();
</script>""" % (json.dumps(GONE_PHONE), json.dumps(WAITS))

# ... and there slurp is an app of its own, once its icon is on the home screen (links/phoneapp.py): what the browser reads of
# it, and the service worker, whose page "slurp is not reachable" is there in place of the browser's error
APP = phoneapp.HEAD + phoneapp.theme_color() + f"<script>{phoneapp.REGISTER}</script>"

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
      ui.add_head_html(APP)
      ui.add_body_html(PHONE_SCRIPT)
    BrowserView(server, client).build()
