"""slurp as an app on a phone: opened by the icon that Add to Home Screen makes, in a window of its own. What the browser
reads of it (the manifest, its icons), and the service worker that shows a page of slurp's when the computer cannot be
reached, in place of the browser's error, which has no way back there. Answered to anyone who reaches the phones'
address (a browser asks for these files without its cookie): nothing of the user's is in them."""

import functools
import json

from ..resources import logo

LIGHT, DARK = "#f7f7f5", "#161618" # (the page's --s-bg: web/theme.py)
NAME = r"slurp\.webmanifest|slurp-worker\.js|slurp-app-(?:180|192|512)\.png" # (the files' names: served)

def theme_color(light=LIGHT, dark=DARK):
  """The colour of the bar over the page (the phone's clock), in its light and its dark mode"""
  return (f'<meta name="theme-color" media="(prefers-color-scheme: light)" content="{light}">'
          f'<meta name="theme-color" media="(prefers-color-scheme: dark)" content="{dark}">')

# (its words are for a phone: only where one points with a finger)
REGISTER = """if (navigator.serviceWorker && matchMedia("(pointer: coarse)").matches) navigator.serviceWorker.register("/slurp-worker.js").catch(() => {});"""
HEAD = ('<link rel="manifest" href="/slurp.webmanifest"><link rel="apple-touch-icon" href="/slurp-app-180.png">'
        '<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="slurp">'
        '<meta name="apple-mobile-web-app-status-bar-style" content="default">')
MANIFEST = {"id": "/", "name": "slurp", "short_name": "slurp", "description": "Slurm jobs, files and shells", "start_url": "/", "scope": "/",
            "display": "standalone", "background_color": LIGHT, "theme_color": LIGHT,
            "icons": [{"src": f"/slurp-app-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": purpose}
                      for n in (192, 512) for purpose in ("any", "maskable")]}

# What the pages of slurp's own have in common: they are in no web UI yet
STYLE = """:root { color-scheme: light dark; --bg: #f7f7f5; --panel: #fff; --fg: #1d1d1f; --muted: #6b6b70; --line: #e2e2de; --accent: #2f5fd0;
  --on: #fff; --err: #b42318; }
@media (prefers-color-scheme: dark) { :root { --bg: #161618; --panel: #1f1f22; --fg: #e8e8ea; --muted: #9a9aa2; --line: #333338;
  --accent: #6f95f0; --on: #0d0d0f; --err: #ff8a7a; } }
body { margin: 0; min-height: 100vh; min-height: 100dvh; display: grid; place-items: center; background: var(--bg); color: var(--fg);
  font: 16px/1.45 system-ui, sans-serif; }
main { box-sizing: border-box; background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 22px;
  width: min(420px, calc(100vw - 32px)); }
h1 { font-size: 19px; margin: 0 0 6px; }
p { color: var(--muted); margin: 0 0 14px; }
.err { color: var(--err); }
[hidden] { display: none; }
button { font: inherit; min-height: 44px; padding: 7px 16px; border-radius: 6px; border: 0; background: var(--accent); color: var(--on); }
"""

# "slurp is not reachable": it asks for the manifest until something answers, then loads the page that was asked for
AWAY = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>slurp</title>""" + theme_color() + """<style>
""" + STYLE + """</style></head><body><main>
<h1>slurp is not reachable</h1><p id="why"></p>
<button id="again">Try again</button>
<p id="say" role="status" style="margin: 14px 0 0">Trying again by itself…</p></main>
<script>
const say = document.getElementById("say");
function why(status) {
  document.getElementById("why").textContent = status
    ? "Your computer answers, but slurp is not ready yet: that takes some seconds after its start."
    : "Is Tailscale switched on on this phone? Is the computer awake, with slurp running?";
}
why({{status}});
let asking = false, tried = false; // tried: by the button: it says what became of it (it may ask by itself just then)
async function look(tapped) {
  if (tapped) { tried = true; say.textContent = "Trying…"; }
  if (asking || document.hidden) return;
  asking = true;
  const c = new AbortController(), late = setTimeout(() => c.abort(), 5000);
  let r = null;
  try { r = await fetch("/slurp.webmanifest", {cache: "no-store", signal: c.signal}); } catch {}
  clearTimeout(late);
  asking = false;
  if (r && r.ok) return location.reload();
  why(r ? r.status : 0);
  if (tried) say.textContent = "No answer yet. Trying again by itself…";
  tried = false;
}
document.getElementById("again").onclick = () => look(true);
let from = null; // (pulled down, as slurp's views: web/pull.py)
addEventListener("touchstart", (e) => { from = e.touches.length === 1 && scrollY <= 1 ? e.touches[0].clientY : null; }, {passive: true});
addEventListener("touchend", (e) => { if (from !== null && e.changedTouches[0].clientY - from > 110) look(true); from = null; }, {passive: true});
setInterval(look, 4000, false);
document.addEventListener("visibilitychange", () => look(false));
addEventListener("online", () => look(false));
</script></body></html>"""

# Only the two pages themselves go through it, never their files, data, sockets or a download; it keeps nothing but the page above.
# Tailscale answers 502 when nothing is behind it yet, the holder 421 when no phone is let in, 503 while the web UI starts (slurp has
# ended: its `tailscale serve` too, nothing answers)
WORKER = """// The service worker of slurp as an app (links/phoneapp.py)
const AWAY = %s, LATE = 8000;
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", ev => ev.waitUntil(self.clients.claim()));
self.addEventListener("fetch", ev => {
  const r = ev.request;
  if (r.mode === "navigate" && r.method === "GET" && ["/", "/phone"].includes(new URL(r.url).pathname)) ev.respondWith(page(r));
});
async function page(request) {
  let r = null;
  try { r = await Promise.race([fetch(request), new Promise(done => setTimeout(done, LATE, null))]); } catch {}
  if (r && ![421, 502, 503, 504].includes(r.status)) return r;
  return new Response(AWAY.replace("{{status}}", String(r ? r.status : 0)),
                      {status: 503, headers: {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}});
}
""" % json.dumps(AWAY)

@functools.cache
def served(name):
  """(the bytes, their type) of a file of the app (NAME)"""
  if name.endswith(".webmanifest"):
    return json.dumps(MANIFEST).encode(), "application/manifest+json"
  if name.endswith(".js"):
    return WORKER.encode(), "application/javascript"
  return logo.app_icon(int(name[len("slurp-app-"):-len(".png")])), "image/png"
