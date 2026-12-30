"""What a scanned code opens (/phone): nothing is asked for until the tap (what only looks at a link, a preview, uses no
code up), then the phone's number, until it was typed where slurp is open. Without a code the number at once. The page
loaded again goes on (sessionStorage). Served by the session holder to anyone who reaches the phones' address: nothing of
the user's is in it."""

from . import phoneapp

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>slurp</title><link rel="icon" href="/favicon.ico">""" + phoneapp.HEAD + phoneapp.theme_color() + """<style>
""" + phoneapp.STYLE + """#num { font: 600 44px/1.2 ui-monospace, Menlo, monospace; letter-spacing: .18em; margin: 4px 0 14px;
  color: var(--fg); user-select: all; }
</style></head><body><main><form>
<h1>Open slurp on this phone?</h1><p id="num" data-testid="phone-number" hidden></p>
<p id="say" role="status">It stays signed in until you remove it, in slurp on the computer under <b>Open on a phone</b>. Whoever has this phone can then do
what you can.</p>
<button id="in">Open slurp</button><noscript><p class="err">This needs JavaScript.</p></noscript></form></main>
<script>
const $ = q => document.querySelector(q), say = $("#say"), b = $("#in"), num = $("#num"), code = location.hash.slice(1), KEPT = "slurp-phone";
const TYPE = "Type this number on the computer, in slurp under Open on a phone. This page then opens slurp by itself.";
const LOST = "No answer from slurp on your computer: is Tailscale on here, is the computer awake?";
let w = null, timer = 0, asking = false; // w: what the holder gave this phone: {secret, number}, and the code it came by
const keep = x => { try { x ? sessionStorage.setItem(KEPT, JSON.stringify(x)) : sessionStorage.removeItem(KEPT); } catch {} };
const tell = (t, err) => { if (say.textContent !== t) say.textContent = t; say.className = err ? "err" : ""; };
function over(t) {
  w = null; keep(null); num.hidden = true; b.disabled = false;
  $("h1").textContent = "Not signed in";
  tell(t + (code ? " Show a new code on the computer and scan that." : ""), true);
  b.hidden = !!code; b.textContent = "Show a new number";
}
async function post(path, body) {
  const c = new AbortController(), late = setTimeout(() => c.abort(), 10000);
  try {
    const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body), signal: c.signal});
    if (r.status >= 500) throw 0;
    const j = await r.json();
    return r.ok ? j : {error: j.error};
  } finally { clearTimeout(late); }
}
function show() { // (from now on slurp's own page when it cannot be reached: an icon's window is not signed in at first)
  $("h1").textContent = "The number of this phone"; num.textContent = w.number; num.hidden = false; b.hidden = true; tell(TYPE); look();
  """ + phoneapp.REGISTER + """
}
async function look() {
  clearTimeout(timer);
  if (!w || asking) return;
  asking = true;
  let a = null;
  try { a = await post("/phone/wait", {secret: w.secret}); } catch {}
  asking = false;
  if (a && a.state === "in") { keep(null); return location.replace("/"); }
  if (a && a.state !== "waiting") return over(a.state === "wrong" ? "A wrong number was typed too often." : a.error || "Its time is over.");
  tell(a ? TYPE : LOST, !a);
  timer = setTimeout(look, 1200);
}
async function ask() {
  b.disabled = true;
  try { // (icon: the window of an icon on an iPhone's home screen, whose cookies are its own; only iOS says so)
    const a = await post("/phone/in", {...(code && {code}), touch: navigator.maxTouchPoints > 1, icon: navigator.standalone === true});
    if (a.error) return over(a.error);
    if (a.state === "in") return location.replace("/");
    w = {...a, code}; keep(w); show();
  } catch { tell(LOST, true); b.hidden = false; }
  b.disabled = false;
}
$("form").onsubmit = e => { e.preventDefault(); ask(); };
addEventListener("hashchange", () => location.reload()); // (another one scanned)
document.addEventListener("visibilitychange", () => { if (!document.hidden) look(); });
try { w = JSON.parse(sessionStorage.getItem(KEPT)); } catch {}
if (w && w.code === code) show(); else { w = null; if (!code) { b.textContent = "Show the number"; ask(); } }
</script></body></html>"""
