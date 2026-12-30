"""The session holder in front of the web UI (docs/remote/web-access.md): what gets in and what does not. A holder in
this process (without an app: its web view only) before the real web UI (NiceGUI on its thread, on its socket), and a
browser as plain requests: the page with the link's token every time, the ticket of each browser for the rest, the
socket only from the page's own address, a web link's own token that opens nothing once the link ended."""
import asyncio
import atexit
import os
import shutil
import tempfile

import pytest

from nicekit import browser, client_id, connected, open_socket, with_front, raw_get

pytest.importorskip("nicegui")


def short_folder(prefix):
  """A new folder with a short path (a socket's has room for 107 bytes), gone at the end"""
  folder = tempfile.mkdtemp(prefix=prefix)
  atexit.register(shutil.rmtree, folder, ignore_errors=True)
  return folder


def test_the_page_needs_the_token_every_time(check):
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      async with s.get(base + "/") as r:
        check("without the token: refused", r.status == 403 and "token" in await r.text())
      async with s.get(base + "/?token=wrong") as r:
        check("a wrong token: refused", r.status == 403)
      async with s.get(base + f"/?token={h.web_token}") as r:
        page = await r.text()
        cookie = r.cookies.get(f"slurp_web_{front.port}")
        check("with the token: the web UI's page (not the terminal page)", r.status == 200 and client_id(page) and "textual-terminal" not in page, page[:200])
        check("…a ticket for this browser: HttpOnly, SameSite=Strict, for the whole site, gone with the browser",
              cookie is not None and cookie["httponly"] and cookie["samesite"] == "Strict" and cookie["path"] == "/" and not cookie["expires"]
              and not cookie["max-age"], cookie and cookie.OutputString())
        check("…kept nowhere, sent nowhere, framed nowhere", r.headers.get("Cache-Control") == "no-store" and r.headers.get("Referrer-Policy") == "no-referrer"
              and r.headers.get("X-Frame-Options") == "DENY" and "frame-ancestors 'none'" in r.headers.get("Content-Security-Policy", ""), dict(r.headers))
        check("…the token is not in the page", h.web_token not in page)
      async with s.get(base + "/") as r:
        check("a reload without the token: refused, the ticket the browser has does not open the page", r.status == 403)
      async with s.head(base + f"/?token={h.web_token}") as r:
        check("HEAD /: answered, no page made for it", r.status == 405)
  with_front(scenario)


def test_the_web_uis_files_and_its_socket(check):
  async def scenario(front):
    h, base, version = front.holder, front.base, front.server.version # (the NiceGUI that runs: its version is in the path)
    async with browser() as stranger:
      async with stranger.get(base + f"/_nicegui/{version}/static/nicegui.js") as r:
        check("NiceGUI's own code: for anyone who reaches the holder (the same for everyone), cached privately only",
              r.status == 200 and "private" in r.headers.get("Cache-Control", "") and "public" not in r.headers.get("Cache-Control", ""),
              (r.status, r.headers.get("Cache-Control")))
      async with stranger.get(base + "/_nicegui/auto/static/0123/x.txt") as r:
        check("what is a browser's (files the web UI hands out): not without a ticket", r.status == 403)
      for raw in (f"/_nicegui/{version}/static/../../../terminal", f"/_nicegui/{version}/static/..%2F..%2F..%2Fterminal",
                  "/_nicegui/9.9.9/static/nicegui.js"):
        status = await raw_get(front.port, raw)
        check(f"a path that climbs out, or another version of NiceGUI ({raw}): not passed on", status == 404, status)
    async with browser() as s:
      async with s.get(base + f"/?token={h.web_token}") as r:
        cid = client_id(await r.text())
      status, ws, answer = await open_socket(s, base, cid)
      check("the page's socket (websocket, its own address, its ticket): the web UI takes it", status == 101 and connected(answer), (status, answer))
      if ws is not None:
        await ws.close()
      for name, kw in (("from another site's page", {"origin": "http://evil.example"}),
                       ("from a page on another port of localhost", {"origin": f"http://127.0.0.1:{front.port + 1}"}),
                       ("without an Origin", {"origin": ""}),
                       ("as long-polling", {"transport": "polling"})):
        status, ws, _ = await open_socket(s, base, cid, **kw)
        check(f"the socket {name}: refused", status == 403, status)
      async with s.get(base + "/_nicegui_ws/socket.io/?EIO=4", headers={"Origin": base}) as r:
        check("engine.io without a transport (it would poll): refused", r.status == 403, r.status)
      async with s.post(base + f"/_nicegui/client/{cid}/upload/1", data=b"x") as r:
        check("an upload not from the page (no Origin): refused", r.status == 403, r.status)
    async with browser() as other:
      status, _, _ = await open_socket(other, base, cid)
      check("the socket without the browser's ticket (another browser, which knows the page's id): refused", status == 403, status)
  with_front(scenario)


def test_a_web_link_has_its_own_token(check):
  async def scenario(front):
    h, base = front.holder, front.base
    first = (await front.command("web_link", link="L1"))["token"]
    second = (await front.command("web_link", link="L2"))["token"]
    check("each web link has a token of its own (the same when asked again)", first and second and first != second
          and (await front.command("web_link", link="L1"))["token"] == first)
    async with browser() as s:
      async with s.get(base + f"/?token={h.web_token}") as r:
        check("the web view's own token opens nothing once the links have theirs", r.status == 403, r.status)
      async with s.get(base + f"/?token={first}") as r:
        cid = client_id(await r.text())
        check("a link's token opens the page", r.status == 200 and cid)
      status, ws, answer = await open_socket(s, base, cid)
      check("its socket is up", connected(answer), answer)
      async with s.get(base + f"/terminal?token={first}") as r:
        check("…and the terminal page", r.status == 200 and "textual-terminal" in await r.text())
      terminal = await s.ws_connect(base + "/ws?width=80&height=24")
      await asyncio.sleep(0.2)
      check("the terminal page's view is attached", any(v.kind == "web" for v in h.views))
      await front.command("web_unlink", link="L1")
      closed = await ws.receive(timeout=5) if ws is not None else None
      check("the link ended: the web UI's socket that came through it is closed at once", closed is not None and closed.type.name in ("CLOSE", "CLOSED", "CLOSING"), closed)
      for _ in range(20):
        if not any(v.kind == "web" for v in h.views):
          break
        await asyncio.sleep(0.1)
      check("…and so is the terminal page's view", not any(v.kind == "web" for v in h.views))
      await terminal.close()
      async with s.get(base + f"/?token={first}") as r:
        check("…its URL opens nothing any more, by whatever way the holder is reached", r.status == 403)
      async with s.get(base + f"/terminal?token={first}") as r:
        check("…the terminal page neither", r.status == 403)
      status, _, _ = await open_socket(s, base, cid)
      check("…and the browser's ticket of it is gone", status == 403, status)
      async with s.get(base + f"/?token={second}") as r:
        check("the other link goes on", r.status == 200)
  with_front(scenario)


def test_tabs_of_a_browser_share_its_ticket(check):
  async def scenario(front):
    token = (await front.command("web_link", link="L1"))["token"]
    async with browser() as s:
      async with s.get(front.base + f"/?token={token}") as r:
        one = r.cookies.get(f"slurp_web_{front.port}").value
        cid = client_id(await r.text())
      _, ws, _ = await open_socket(s, front.base, cid)
      async with s.get(front.base + f"/?token={token}") as r:
        two = r.cookies.get(f"slurp_web_{front.port}").value
      check("a second tab (or a reload) keeps the browser's live ticket of that link: the tabs never take each other's",
            one == two, (one, two))
      if ws is not None:
        await ws.close()
  with_front(scenario)


def test_a_load_whose_socket_never_opens(check, monkeypatch):
  """A second tab that is closed before it is there, or a page the browser loads ahead: the ticket stays as good for the page that is open"""
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_ISSUE", 0.3)
  async def scenario(front):
    page = front.base + f"/?token={(await front.command('web_link', link='L1'))['token']}"
    async with browser() as s:
      async with s.get(page) as r:
        cid = client_id(await r.text())
      _, ws, answer = await open_socket(s, front.base, cid)
      check("(a page, its socket)", connected(answer), answer)
      async with s.get(page) as r:
        check("(another load, no socket)", r.status == 200, r.status)
      await asyncio.sleep(0.6) # (longer than a ticket waits for one)
      await ws.close()
      async with s.get(page, headers={"NiceGUI-Check": "connect_error"}, allow_redirects=False) as r:
        check("the page loses its connection for a moment: it is still there", r.status == 204, r.status)
      status, ws, answer = await open_socket(s, front.base, cid)
      check("…and goes on", connected(answer), (status, answer))
      if ws is not None:
        await ws.close()
  with_front(scenario)


def test_nicegui_asks_whether_its_page_is_still_there(check, monkeypatch):
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_GRACE", 0.5)
  async def scenario(front):
    base = front.base
    token = (await front.command("web_link", link="L1"))["token"]
    probe = {"NiceGUI-Check": "connect_error"}
    async with browser() as s:
      async with s.get(base + f"/?token={token}", headers=probe, allow_redirects=False) as r:
        check("a browser without any ticket (it keeps no cookies for the address): no reload, it would only repeat",
              r.status == 204, r.status)
      async with s.get(base + f"/?token={token}") as r:
        cid = client_id(await r.text())
      _, ws, _ = await open_socket(s, base, cid)
      async with s.get(base + f"/?token={token}", headers=probe, allow_redirects=False) as r:
        check("its ticket is live: yes (it reconnects)", r.status == 204, r.status)
      if ws is not None:
        await ws.close()
      await asyncio.sleep(1.2) # (the ticket's grace after its last socket, shortened here)
      async with s.get(base + f"/?token={token}", headers=probe, allow_redirects=False) as r:
        check("its ticket ended: load the page anew (with its address, so its token; it gets a new ticket)",
              r.status == 303 and r.headers.get("Location") == f"/?token={token}", (r.status, r.headers.get("Location")))
      async with browser() as before: # (its page was left open while slurp was started again, with the same link)
        cookie = {"Cookie": f"slurp_web_{front.port}=a-ticket-of-the-holder-before"}
        async with before.get(base + f"/?token={token}", headers=probe | cookie, allow_redirects=False) as r:
          check("its ticket is not known here: load the page anew too (it keeps cookies, and its token is good)", r.status == 303, r.status)
        async with before.get(base + "/?token=wrong", headers=probe | cookie, allow_redirects=False) as r:
          check("…not with a token that opens nothing", r.status == 403, r.status)
      async with s.get(base + "/?token=wrong", headers=probe, allow_redirects=False) as r:
        check("its token opens nothing (any more): no (it reloads into the refusal)", r.status == 403)
      await front.command("web_app") # (the web UI went away)
      async with s.get(base + f"/?token={token}", headers=probe, allow_redirects=False) as r:
        check("the web UI is not there: later (it asks again, and reloads once it is back)", r.status == 503, r.status)
      async with s.get(base + "/?token=wrong", headers=probe, allow_redirects=False) as r:
        check("…but a token that opens nothing: no, also then", r.status == 403, r.status)
  with_front(scenario)


def test_the_first_link_ends_what_came_with_the_web_views_token(check):
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      async with s.get(base + f"/?token={h.web_token}") as r:
        cid = client_id(await r.text())
      _, ws, answer = await open_socket(s, base, cid)
      check("with the web view's own token (no link has one yet): the page and its socket", connected(answer), answer)
      await front.command("web_link", link="L1")
      closed = await ws.receive(timeout=5) if ws is not None else None
      check("the first link with a token of its own: what came with the web view's token ends", closed is not None
            and closed.type.name in ("CLOSE", "CLOSED", "CLOSING"), closed)
      status, _, _ = await open_socket(s, base, cid)
      check("…its ticket too", status == 403, status)
  with_front(scenario)


def test_the_holder_ends_an_expired_link_itself(check, monkeypatch):
  """The app ends a link at its end (its pages say so first); the holder ends it a little later itself, should the
  app's loop be stuck"""
  import time
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_EXPIRY_GRACE", 0.2)
  async def scenario(front):
    h, base = front.holder, front.base
    token = (await front.command("web_link", link="L1", expires=time.time() + 0.3))["token"]
    other = (await front.command("web_link", link="L2", expires=None))["token"]
    await h.end_expired_links()
    async with browser() as s:
      async with s.get(base + f"/?token={token}") as r:
        check("before its end: it opens the page", r.status == 200)
      await asyncio.sleep(0.6)
      await h.end_expired_links() # (the holder's ticker does this each second)
      async with s.get(base + f"/?token={token}") as r:
        check("after its end (and the grace for the app): nothing", r.status == 403, r.status)
      async with s.get(base + f"/?token={other}") as r:
        check("a link without an end goes on", r.status == 200)
    task = asyncio.ensure_future(asyncio.sleep(30))
    h.web_requests.add(("L2", task))
    await front.command("web_unlink", link="L2")
    await asyncio.sleep(0)
    check("a link's end also ends its requests being passed on (an upload, a download)", task.cancelled())
  with_front(scenario)


def test_only_this_slurps_addresses(check):
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      for host in ("evil.example", "evil.example:8000", "localhost.evil.example"):
        async with s.get(base + f"/?token={h.web_token}", headers={"Host": host}) as r:
          check(f"another address ({host}: a page whose name now points to 127.0.0.1): refused", r.status == 421, r.status)
      for host in ("localhost:8000", "127.0.0.1:8001", "[::1]:8000", "localhost"):
        async with s.get(base + f"/terminal?token={h.web_token}", headers={"Host": host}) as r:
          check(f"localhost or an IP address, any port ({host}): taken", r.status == 200, r.status)
      async with s.get(base + f"/?token={h.web_token}", headers={"Host": "words-here.trycloudflare.com"}) as r:
        check("a Cloudflare address before a link named it: refused", r.status == 421)
      token = (await front.command("web_link", link="CF", host="Words-Here.trycloudflare.com."))["token"]
      tls = {"Host": "words-here.trycloudflare.com", "X-Forwarded-Proto": "https", "Cf-Connecting-Ip": "203.0.113.9"}
      async with s.get(base + f"/?token={token}", headers=tls) as r:
        cookie = r.headers.get("Set-Cookie", "")
        check("the address of a Cloudflare link: taken; its ticket only over HTTPS (__Host-: not for any other address)",
              r.status == 200 and cookie.startswith("__Host-slurp_web=") and "Secure" in cookie, (r.status, cookie))
      async with s.get(base + f"/?token={token}", headers={"Host": "words-here.trycloudflare.com"}) as r:
        cookie = r.headers.get("Set-Cookie", "")
        check("…HTTPS by its address, also when a request does not say so (cloudflared on a websocket's upgrade)",
              r.status == 200 and cookie.startswith("__Host-slurp_web=") and "Secure" in cookie, (r.status, cookie))
      await front.command("web_link", link="CF", host="other-words.trycloudflare.com")
      async with s.get(base + f"/?token={token}", headers=tls) as r:
        check("its address after a new tunnel: the old one is refused", r.status == 421, r.status)
  with_front(scenario)


def test_the_terminal_page_beside_the_web_ui(check):
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      async with s.get(base + f"/?token={h.web_token}") as r:
        check("without a web UI registered (nicegui missing, not started): / is the terminal page, as before",
              r.status == 200 and "textual-terminal" in await r.text())
      async with s.get(base + f"/?token={h.web_token}", headers={"NiceGUI-Check": "connect_error"}) as r:
        check("…and a web UI page that asks is told to ask again later", r.status == 503)
      async with s.get(base + "/_nicegui/4.1.0/static/nicegui.js") as r:
        check("…its files are not there", r.status == 404)
      async with s.get(base + f"/terminal?token={h.web_token}") as r:
        page = await r.text()
        check("/terminal: the terminal page, its socket and files where they were", r.status == 200 and "textual-terminal" in page
              and f"ws://127.0.0.1:{front.port}/ws" in page and f"http://127.0.0.1:{front.port}/static/" in page)
      async with s.get(base + "/favicon.ico") as r:
        check("the holder's own favicon (slurp's)", r.status == 200 and r.content_type == "image/x-icon")
  with_front(scenario, web_ui=False)


def test_the_terminal_pages_font_comes_from_the_holder(check):
  async def scenario(front):
    import re
    h, base = front.holder, front.base
    async with browser() as s:
      async with s.get(base + f"/terminal?token={h.web_token}") as r:
        page = await r.text()
    links = re.findall(r'<link\s+rel="stylesheet"\s+href="([^"]+)"', page)
    check("the terminal page asks no one else for a font (textual-serve's template: Google's Roboto Mono)",
          "googleapis" not in page and "gstatic" not in page and "/fonts/roboto-mono.css" in links, links)
    async with browser() as stranger: # (no ticket: the same for everyone, as its scripts)
      async with stranger.get(base + "/fonts/roboto-mono.css") as r:
        css = await r.text()
        check("its CSS: from the holder, cached", r.status == 200 and r.content_type == "text/css" and "max-age" in r.headers.get("Cache-Control", ""),
              (r.status, r.content_type, r.headers.get("Cache-Control")))
      files = sorted(set(re.findall(r"url\(([^)]+)\)", css)))
      check("…Roboto Mono, regular and bold, as woff2", "font-family: 'Roboto Mono'" in css and "font-weight: 700" in css
            and files and all(f.endswith(".woff2") and "/" not in f for f in files), files)
      for f in files:
        async with stranger.get(base + "/fonts/" + f) as r:
          body = await r.read()
          check(f"…{f}: from the holder", r.status == 200 and r.content_type == "font/woff2" and body[:4] == b"wOF2", (r.status, r.content_type))
      for raw in ("/fonts/LICENSE.txt", "/fonts/..%2Fslurp-icons.ttf", "/fonts/../../links/holder.py", "/fonts/nothing.woff2"):
        status = await raw_get(front.port, raw)
        check(f"nothing else there ({raw})", status == 404, status)
      async with stranger.get(base + "/fonts/roboto-mono.css", headers={"Host": "evil.example"}) as r:
        check("…and only for this slurp's addresses", r.status == 421, r.status)
  with_front(scenario, web_ui=False)


def test_the_apps_web_commands(check):
  """The web commands come only from the holder's own app (its key), over a connection it keeps; the web view it
  started is its own: stopped by it (or when it goes), not by a slurp started in a slurp shell"""
  from slurp.links import holder
  async def run():
    folder = short_folder("slurp-holder-")
    path = os.path.join(folder, "h.sock")
    h = holder.Holder(path, [])
    server = await asyncio.start_unix_server(h.serve_socket, path=path)
    try:
      def blocking():
        out = {}
        try:
          holder.WebChannel(path, "not the key")
          out["wrong key"] = "taken"
        except OSError as e:
          out["wrong key"] = str(e)
        out["one-shot link"] = holder.control("web_link", path=path, link="L1")
        channel = holder.WebChannel(path, h.key)
        out["start"] = channel.request("web_start")
        out["link"] = channel.request("web_link", link="L1")
        out["again"] = channel.request("web_link", link="L1", host="x.trycloudflare.com")
        out["socket of another"] = channel.request("web_app", socket="/etc/passwd")
        out["one-shot stop"] = holder.control("web_stop", path=path)
        out["late"] = channel.request("web_link", timeout=0.000001, link="L2") # (its reply comes too late)
        out["after"] = channel.request("web_link", link="L3")
        out["L2"] = channel.request("web_link", link="L2")
        out["L3"] = channel.request("web_link", link="L3")
        out["running"] = h.web is not None
        channel.close()
        return out
      out = await asyncio.to_thread(blocking)
      check("another key (a slurp started in a slurp shell inherits the holder, not the key): refused", "not the app" in out["wrong key"], out["wrong key"])
      check("a web command sent the usual way: refused", "own connection" in (out["one-shot link"] or {}).get("error", ""), out["one-shot link"])
      check("the app's own connection: the web view starts, a link gets its token, the same when asked again",
            (out["start"] or {}).get("port") and (out["link"] or {}).get("token") and (out["again"] or {}).get("token") == (out["link"] or {}).get("token"), out)
      check("the web UI's socket must be one of this user in a private directory", "private" in (out["socket of another"] or {}).get("error", ""),
            out["socket of another"])
      check("the app's web view: a stop sent the usual way is refused", "belongs to the app" in (out["one-shot stop"] or {}).get("error", ""), out["one-shot stop"])
      check("a reply that came too late is not taken for the next request's (each has its id)", out["late"] is None and out["running"]
            and (out["after"] or {}).get("token") == (out["L3"] or {}).get("token") != (out["L2"] or {}).get("token"), out)
      for _ in range(50):
        if h.web is None:
          break
        await asyncio.sleep(0.1)
      check("the app's connection closed (the app is gone): its web view stops (it fails closed)", h.web is None)
    finally:
      server.close()
      async with h.web_lock:
        await h.web_stop()
  asyncio.run(run())


def test_what_the_web_ui_hears_from_a_browser(check):
  """Headers that only the holder says are dropped, whatever a browser sends (also with _ for -: ASGI servers take those
  as the same header), and the holder's own added"""
  from multidict import CIMultiDict
  from slurp.links.holder import Holder

  class Request:
    headers = CIMultiDict([("Host", "localhost:8000"), ("X-Slurp-Link", "L9"), ("X_Slurp_Link", "L9"), ("x-forwarded-for", "1.2.3.4"),
                           ("X-Forwarded-Proto", "https"), ("Forwarded", "for=1.2.3.4"), ("Cookie", "slurp_web_8000=t; other=1"),
                           ("Referer", "http://localhost:8000/?token=secret"), ("Accept", "text/html"), ("Upgrade", "websocket"),
                           ("Sec-WebSocket-Key", "k"), ("Origin", "http://localhost:8000")])
  out = Holder.web_ui_headers(Request(), "L1", True, socket=True)
  check("the web UI hears: the link of the browser's ticket, the scheme the holder saw, its Host and Origin, ordinary headers",
        out.getall("X-Slurp-Link") == ["L1"] and out.getall("X-Forwarded-Proto") == ["https"] and out["Host"] == "localhost:8000"
        and out["Origin"] == "http://localhost:8000" and out["Accept"] == "text/html", dict(out))
  check("…not: the browser's own X-Slurp-*, X_Slurp_*, X-Forwarded-For, Forwarded, cookies, the Referer (with a token), hop-by-hop",
        not any(k.lower() in ("x_slurp_link", "x-forwarded-for", "forwarded", "cookie", "referer", "upgrade", "sec-websocket-key") for k in out),
        list(out))


def test_a_socket_connecting_as_its_link_ends_is_not_let_through(check):
  """A socket whose handshake is under way when its link ends (revoke, its time limit) does not stay: the holder checks
  its ticket again before it relays it, and the web UI has no page left for it"""
  async def scenario(front):
    h, base = front.holder, front.base
    token = (await front.command("web_link", link="L1"))["token"]
    async with browser() as s:
      async with s.get(base + f"/?token={token}") as r:
        cid = client_id(await r.text())
      sockets = [asyncio.ensure_future(open_socket(s, base, cid, tab=f"t{i}")) for i in range(16)]
      await asyncio.sleep(0.003)
      await front.command("web_unlink", link="L1")
      await asyncio.to_thread(front.server.end_link, "L1")
      results = await asyncio.gather(*sockets, return_exceptions=True)
      await asyncio.sleep(0.5)
      left = [r for r in results if not isinstance(r, Exception) and r[1] is not None and not r[1].closed]
      check("no socket of the ended link is left, in the holder or at the browser", not left
            and not any(rec[2].link == "L1" for rec in h.web_sockets), (len(left), [rec[2].link for rec in h.web_sockets]))
      for r in results:
        if not isinstance(r, Exception) and r[1] is not None:
          await r[1].close()
  with_front(scenario)


def test_the_token_does_not_reach_the_web_ui(check, monkeypatch):
  from slurp.web.server import WebServer
  seen = []
  opened = WebServer.page_opened
  def record(self, client, request):
    seen.append(str(request.url))
    return opened(self, client, request)
  monkeypatch.setattr(WebServer, "page_opened", record)
  async def scenario(front):
    token = (await front.command("web_link", link="L1"))["token"]
    async with browser() as s:
      async with s.get(front.base + f"/?token={token}&zoom=2") as r:
        check("the page", r.status == 200)
    check("the web UI gets the page's request without the token (it is in no log of it either)",
          seen and "token" not in seen[0] and "zoom=2" in seen[0], seen)
  with_front(scenario)


def test_what_comes_back_from_the_web_ui(check):
  """What the web UI answers: cached nowhere but its own code (privately), no cookie of its, no CORS headers"""
  async def scenario(front):
    token = (await front.command("web_link", link="L1"))["token"]
    folder = short_folder("slurp-test-file-")
    path = f"{folder}/data.txt"
    open(path, "w").write("a browser's file")
    async def add():
      from nicegui import app
      return app.add_static_file(local_file=path)
    url = front.server.call(add(), 5)
    async with browser() as stranger:
      async with stranger.get(front.base + url) as r:
        check("a file of the web UI's (a browser's): not without a ticket", r.status == 403, r.status)
    async with browser() as s:
      async with s.get(front.base + f"/?token={token}") as r:
        pass
      async with s.get(front.base + url) as r:
        body = await r.text()
        check("with the browser's ticket: the file, not cached (NiceGUI says public)", r.status == 200 and body == "a browser's file"
              and r.headers.get("Cache-Control") == "no-store", (r.status, dict(r.headers)))
        check("…no cookie of the web UI's, no CORS headers", "Set-Cookie" not in r.headers
              and not any(k.lower().startswith("access-control-") for k in r.headers), dict(r.headers))
  with_front(scenario)


def test_an_upload_is_passed_on_as_it_came(check):
  """Its body as it is, with what it says of it: one that says it is compressed stays so (the holder unpacked it, and still passed on that it is)"""
  import gzip
  from aiohttp import web
  got = []
  async def takes(request):
    got.append((request.headers.get("Content-Encoding"), await request.read()))
    return web.Response(text="ok")
  async def scenario(front):
    token = (await front.command("web_link", link="L1"))["token"]
    app = web.Application(client_max_size=1 << 24) # (in the web UI's place)
    app.router.add_route("*", "/{tail:.*}", takes)
    runner = web.AppRunner(app, auto_decompress=False)
    await runner.setup()
    folder = short_folder("slurp-test-")
    await web.UnixSite(runner, f"{folder}/n.sock").start()
    check("(a stand-in for the web UI)", await front.command("web_app", socket=f"{folder}/n.sock", version="4.1.0") == {"ok": True})
    async with browser() as s:
      async with s.get(front.base + f"/?token={token}") as r:
        check("(its page)", r.status == 200, r.status)
      got.clear()
      data = os.urandom(300 << 10) + b"slurp" * 9999
      for body, kind in ((data, None), (gzip.compress(data), "gzip"), (data, "gzip")):
        async with s.post(front.base + "/_nicegui/client/a-b/upload/1", data=body, headers={"Origin": front.base, **({"Content-Encoding": kind} if kind else {})}) as r:
          status = r.status
        check(f"an upload that says it is {kind or 'nothing'}: as it was sent", status == 200 and got and got.pop() == (kind, body), status)
    await front.command("web_app")
    await runner.cleanup()
  with_front(scenario)


def test_limits(check, monkeypatch):
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_ISSUE", 0.4)
  async def scenario(front):
    base = front.base
    token = (await front.command("web_link", link="L1"))["token"]
    async with browser() as s:
      async with s.get(base + f"/?token={token}") as r:
        cid = client_id(await r.text())
      await asyncio.sleep(0.8)
      status, _, _ = await open_socket(s, base, cid)
      check("a ticket whose page never opened its socket (in time) is gone: its socket is refused", status == 403, status)
      async with s.get(base + f"/?token={token}") as r:
        cid = client_id(await r.text())
      status, ws, answer = await open_socket(s, base, cid)
      check("(a new page load: its socket)", connected(answer), answer)
      import aiohttp
      await ws.send_str("x" * (holder.WEB_MESSAGE_MAX + 1))
      message = await ws.receive(timeout=5)
      check("a message larger than any of the web UI's page: the socket ends", message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED,
            aiohttp.WSMsgType.CLOSING, aiohttp.WSMsgType.ERROR) or ws.closed, message)
  with_front(scenario)


async def silent(port, number):
  """So many connections of someone who says nothing -> [(reader, writer)]"""
  return [await asyncio.open_connection("127.0.0.1", port) for _ in range(number)]


def still_open(connections):
  return sum(not reader.at_eof() and reader.exception() is None for reader, _ in connections)


async def until(true, seconds=5):
  """-> whether it is true within these seconds"""
  for _ in range(int(seconds * 50)):
    if true():
      return True
    await asyncio.sleep(0.02)
  return bool(true())


def test_connections_of_strangers_take_nobodys_place(check, monkeypatch):
  """Anyone who reaches the port can open any number of connections, and say nothing: the holder has only so many at a time (each takes one of
  its open files, a second one when it is passed on), and those of who is signed in stay"""
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_CONNECTIONS", 20)
  async def scenario(front):
    h, base, version = front.holder, front.base, front.server.version
    async with browser() as s:
      async with s.get(base + f"/?token={h.web_token}") as r:
        cid = client_id(await r.text())
      _, ws, answer = await open_socket(s, base, cid)
      check("(a page with its socket)", connected(answer), answer)
      strangers = await silent(front.port, 60)
      check("60 connections that say nothing: the last ones are open, 20 in all", await until(lambda: still_open(strangers) <= 19)
            and still_open(strangers[-15:]) == 15, still_open(strangers))
      async def file(path):
        async with s.get(base + path) as r:
          return r.status, len(await r.read())
      got = await asyncio.wait_for(asyncio.gather(file(f"/?token={h.web_token}"), *[file(f"/_nicegui/{version}/static/nicegui.js") for _ in range(45)]), 20)
      check("who is signed in gets in all the same: a page, and more of its files at once than there are places", {status for status, _ in got} == {200}
            and len({size for _, size in got[1:]}) == 1, [g for g in got if g[0] != 200])
      strangers += await silent(front.port, 60)
      try:
        closed = await ws.receive(timeout=0.3)
      except asyncio.TimeoutError:
        closed = None
      check("…their page's socket stays, however many come after it", closed is None and len(h.web_sockets) == 1, closed)
      async with browser() as other:
        async with other.get(base + "/?token=wrong") as r:
          check("a stranger who asks for something is answered, too", r.status == 403, r.status)
      await ws.close()
    for _, writer in strangers:
      writer.close()
  with_front(scenario)


def test_all_places_taken_by_who_is_signed_in(check, monkeypatch):
  """None of them is closed while it does something: the next one waits. One that only waits for its next request (a proxy keeps it) goes"""
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_CONNECTIONS", 5)
  async def scenario(front):
    h, base = front.holder, front.base
    page = base + f"/?token={h.web_token}"
    async with browser() as s, browser() as other, browser() as third:
      sockets = []
      for i in range(4):
        async with s.get(page) as r:
          cid = client_id(await r.text())
        sockets.append((await open_socket(s, base, cid, tab=f"t{i}"))[1])
      async with s.get(page) as r: # (its connection stays open, for the browser's next request)
        await r.read()
      async with await asyncio.wait_for(other.get(page), 5) as r:
        cid = client_id(await r.text())
        check("four pages' sockets, and one connection that is idle: another browser gets in, that one goes", r.status == 200 and len(h.web_sockets) == 4,
              (r.status, len(h.web_sockets)))
      sockets.append((await open_socket(other, base, cid))[1])
      late = asyncio.ensure_future(third.get(page))
      await asyncio.sleep(0.4)
      check("five sockets, all places: the next one waits, no page loses its socket", not late.done() and len(h.web_sockets) == 5
            and not any(ws.closed for ws in sockets), (late, len(h.web_sockets)))
      await sockets.pop().close()
      async with await asyncio.wait_for(late, 5) as r:
        check("…until one of them is closed", r.status == 200, r.status)
      for ws in sockets:
        await ws.close()
  with_front(scenario)


def test_who_does_not_read_holds_no_page_back(check):
  """NiceGUI's own code goes to anyone. One who asks for a large file of it (Plotly's: 4.6 MB, more than the buffers on the way take) and does
  not read it keeps a connection to the web UI for as long as they like"""
  import socket
  async def scenario(front):
    from nicegui import dependencies
    h, base, code = front.holder, front.base, f"/_nicegui/{front.server.version}"
    large = next(f"{code}/esm/{key}/index.js" for key, module in dependencies.esm_modules.items() if module.name == "nicegui-plotly")
    def asks():
      s = socket.socket()
      s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
      s.connect(("127.0.0.1", front.port))
      s.sendall(f"GET {large} HTTP/1.1\r\nHost: 127.0.0.1\r\nAccept-Encoding: identity\r\n\r\n".encode())
      return s
    readers = await asyncio.to_thread(lambda: [asks() for _ in range(110)])
    await asyncio.sleep(1)
    async with browser() as s, browser() as other:
      async with await asyncio.wait_for(s.get(base + f"/?token={h.web_token}"), 5) as r:
        cid = client_id(await r.text())
        check("110 of them: a page loads all the same", r.status == 200 and cid, r.status)
      async with s.get(base + large) as r:
        check("…its files too, this very one", r.status == 200 and len(await r.read()) > 4e6, r.status)
      _, ws, answer = await open_socket(s, base, cid)
      check("…and its socket", connected(answer), answer)
      await ws.close()
      async with other.get(f"{base}{code}/static/nicegui.js") as r:
        check("40 of them are passed on to the web UI: the next one hears that they are too many", r.status == 429 and len(h.web_requests) == 40,
              (r.status, len(h.web_requests)))
      for reader in readers:
        reader.close()
      check("they go: nothing of theirs is left", await until(lambda: not h.web_requests), len(h.web_requests))
      async with other.get(f"{base}{code}/static/nicegui.js") as r:
        check("…and who asks gets it again", r.status == 200, r.status)
  with_front(scenario)


def test_a_page_that_is_loading_as_its_link_ends_gets_its_code(check):
  """It is anyone's. A page without some of it stayed white, and did not say that its link had ended"""
  import socket
  import time
  async def scenario(front):
    from nicegui import dependencies
    h, code = front.holder, f"/_nicegui/{front.server.version}"
    large = next(f"{code}/esm/{key}/index.js" for key, module in dependencies.esm_modules.items() if module.name == "nicegui-plotly")
    token = (await front.command("web_link", link="L1"))["token"]
    async with browser() as s:
      async with s.get(front.base + f"/?token={token}") as r:
        check("a page of a web link", r.status == 200, r.status)
      cookies = "; ".join(f"{c.key}={c.value}" for c in s.cookie_jar)
    def asks():
      reader = socket.socket()
      reader.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096) # (more than the buffers on the way take)
      reader.connect(("127.0.0.1", front.port))
      reader.sendall(f"GET {large} HTTP/1.1\r\nHost: 127.0.0.1:{front.port}\r\nCookie: {cookies}\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n".encode())
      return reader
    reader, other = asks(), asks()
    check("(a large file of its code is on its way, for a page: no stranger)", await until(lambda: h.web_requests) and None not in [l for l, _ in h.web_requests], h.web_requests)
    await asyncio.sleep(0.3)
    await front.command("web_unlink", link="L1")
    check("(it was when the link ended)", len(h.web_requests) == 2 and "L1" not in h.web_links, h.web_requests)
    def reads():
      got = b""
      while part := reader.recv(1 << 16):
        got += part
      return got
    got = await asyncio.wait_for(asyncio.to_thread(reads), 20)
    check("its link ends meanwhile: all of it comes", len(got) > 4e6 and got.endswith(b"0\r\n\r\n"), (len(got), got[-20:]))
    check("(another one is not read)", len(h.web_requests) == 1, h.web_requests)
    t0 = time.monotonic()
    await front.command("web_app")
    await front.command("web_stop")
    check("slurp is quit: it does not wait for that", time.monotonic() - t0 < 2 and not h.web_requests, (time.monotonic() - t0, h.web_requests))
    reader.close()
    other.close()
  with_front(scenario)


def test_a_connection_that_goes_while_a_file_is_sent_over_it(check, monkeypatch, caplog):
  """Its place is given to another one (all are taken, and nobody signed in is at its end): nothing of it is left, and the next ones work, which get
  its number as an open file"""
  import socket
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_CONNECTIONS", 20)
  async def scenario(front):
    h = front.holder
    def asks():
      s = socket.socket()
      s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
      s.connect(("127.0.0.1", front.port))
      s.sendall(b"GET /static/js/textual.js HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n" * 12) # (6 MB: more than the buffers on the way take)
      return s
    async def page():
      """-> the status of one, over a connection of its own (as a proxy's)"""
      async with browser() as s:
        try:
          async with asyncio.timeout(3), s.get(front.base + f"/terminal?token={h.web_token}", headers={"Connection": "close"}) as r:
            await r.read()
            return r.status
        except TimeoutError:
          return "no answer"
    readers = await asyncio.to_thread(lambda: [asks() for _ in range(60)])
    await asyncio.sleep(0.5)
    got = [await page() for _ in range(20)]
    check("60 who do not read a file they asked for, of 20 at a time: pages load", got == [200] * 20, got)
    for reader in readers:
      reader.close()
    await asyncio.sleep(0.5)
    got = [await page() for _ in range(20)]
    check("…and after they have gone", got == [200] * 20, got)
    left = lambda: [t for t in asyncio.all_tasks() if "RequestHandler.start" in repr(t)]
    check("nothing of them is left", await until(lambda: len(left()) <= 1), left()[:3])
  with_front(scenario, web_ui=False)
  check("nothing of it in the log", not caplog.records, [r.getMessage()[:200] for r in caplog.records[:3]])


def test_what_a_stranger_sends_does_not_fill_the_memory(check):
  """A request may have 1 MB of headers. One that is refused is not kept, and over a connection whose answer is not read no more than two wait"""
  import gc
  import socket
  import tracemalloc
  head = "Host: 127.0.0.1\r\n" + "".join(f"X-{i}: {'a' * 8100}\r\n" for i in range(120))
  async def scenario(front):
    loop = asyncio.get_running_loop()
    async def kept(first, path, number, reads):
      """A request for the first, then so many for the path -> what the holder keeps of them (MB), while the connection is open"""
      s = socket.socket()
      s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
      s.setblocking(False)
      await loop.sock_connect(s, ("127.0.0.1", front.port))
      async def read():
        while await loop.sock_recv(s, 65536):
          pass
      reading = asyncio.create_task(read()) if reads else None
      gc.collect()
      before = tracemalloc.get_traced_memory()[0]
      try:
        async with asyncio.timeout(2): # (it takes no more: the holder does not read on)
          await loop.sock_sendall(s, f"GET {first} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode() * 12)
          for _ in range(number):
            await loop.sock_sendall(s, f"GET {path} HTTP/1.1\r\n{head}\r\n".encode())
          await asyncio.sleep(0.3)
      except TimeoutError:
        pass
      after = tracemalloc.get_traced_memory()[0]
      if reading is not None:
        reading.cancel()
        await asyncio.wait([reading])
      s.close()
      return round((after - before) / 1e6, 1)
    tracemalloc.start()
    gc.disable()
    try:
      for what, *how in (("no such path", "/favicon.ico", "/nothing", 40, True), ("not by this method", "/favicon.ico", "/phone/in", 40, True),
                         ("after a file that is not read", "/static/js/textual.js", "/nothing", 40, False)):
        mb = await kept(*how)
        check(f"40 requests with 1 MB of headers each, {what}: a few MB at most are kept", mb < 12, mb)
    finally:
      gc.enable()
      tracemalloc.stop()
  with_front(scenario, web_ui=False)


def test_a_silent_connection_is_closed(check, monkeypatch):
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_IDLE", 0.5)
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      async with s.get(base + f"/?token={h.web_token}") as r:
        cid = client_id(await r.text())
      _, ws, answer = await open_socket(s, base, cid)
      strangers = await silent(front.port, 3)
      strangers[0][1].write(b"GET / HTTP/1.1\r\nHost: ") # (one that begins a request, and never ends it)
      check("a connection without a request is closed after a time", await until(lambda: not still_open(strangers), 3), still_open(strangers))
      check("…a page's socket stays (it says nothing for long)", connected(answer) and len(h.web_sockets) == 1 and not ws.closed, len(h.web_sockets))
      await ws.close()
    for _, writer in strangers:
      writer.close()
  with_front(scenario)


def test_no_open_file_left(check, monkeypatch, caplog):
  """The holder may open no more files: it says so once, and takes connections again when it can (asyncio's own server says it 128 times, and
  twice as often each second)"""
  import errno
  tries = []
  async def scenario(front):
    loop = asyncio.get_running_loop()
    take = loop.sock_accept
    async def none_left(sock):
      tries.append(sock)
      if len(tries) < 3:
        raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
      return await take(sock)
    monkeypatch.setattr(loop, "sock_accept", none_left)
    for name, number in (("(the one it waits for already)", 0), ("the next one is taken once there are files again", 3)):
      async with browser() as s:
        async with await asyncio.wait_for(s.get(front.base + "/"), 8) as r:
          check(name, r.status == 403 and len(tries) >= number, (r.status, len(tries)))
  with_front(scenario, web_ui=False)
  said = [r.getMessage() for r in caplog.records if "takes no connection" in r.getMessage()]
  check("said once in the log", len(said) == 1 and "Too many open files" in said[0], said)


def six_at_a_time(monkeypatch, h, mac=False):
  """The holder has no open file for more connections than these. mac: the system looks whether somebody comes before it looks for a file, and
  sends them away without one (Linux: the other way round)"""
  import errno
  loop = asyncio.get_running_loop()
  take = loop.sock_accept
  async def sock_accept(sock):
    came = await take(sock) if mac else None
    if sum(t.get_extra_info("socket").fileno() >= 0 for t in h.web_open) >= 6:
      if came:
        came[0].close()
      raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
    return came or await take(sock)
  monkeypatch.setattr(loop, "sock_accept", sock_accept)


@pytest.mark.parametrize("mac", [False, True])
def test_no_open_file_left_as_strangers_have_them(check, monkeypatch, mac):
  """More are taken elsewhere than were left for it (many terminals): a stranger's connection goes then too, before all places are taken"""
  async def scenario(front):
    h = front.holder
    six_at_a_time(monkeypatch, h, mac)
    strangers = await silent(front.port, 1) # (the one it waited for before)
    strangers += await silent(front.port, 5)
    await until(lambda: len(h.web_open) == 6)
    if mac:
      new = await silent(front.port, 1)
      check("one more is sent away; two of the strangers go for the next, which needs two files (one to the web UI)", await until(lambda: not still_open(new))
            and await until(lambda: still_open(strangers) == 4) and not still_open(strangers[:2]), [still_open([s]) for s in strangers])
    async with browser() as s:
      async with asyncio.timeout(3), s.get(front.base + f"/terminal?token={h.web_token}") as r:
        check("six strangers have all there are: who is signed in gets in", r.status == 200, r.status)
    check("…in the place of the one that was silent for the longest", await until(lambda: not still_open(strangers[:1])) and still_open(strangers[-3:]) == 3,
          [still_open([s]) for s in strangers])
    for _, writer in strangers:
      writer.close()
  with_front(scenario, web_ui=False)


def test_no_open_file_left_and_no_stranger_has_one(check, monkeypatch):
  """A connection of who is signed in that waits for its next request goes, not a new one whose first request is on its way"""
  async def scenario(front):
    h = front.holder
    page = f"/terminal?token={h.web_token}"
    six_at_a_time(monkeypatch, h)
    async with browser() as idle, browser() as s:
      async def get(session):
        async with session.get(front.base + page) as r:
          await r.read()
          return r.status
      came = await asyncio.gather(*[get(idle) for _ in range(5)])
      [(reader, writer)] = await silent(front.port, 1)
      await until(lambda: len(h.web_open) == 6)
      async with asyncio.timeout(3):
        check("one more gets in", came == [200] * 5 and await get(s) == 200, came)
      writer.write(f"GET {page} HTTP/1.1\r\nHost: 127.0.0.1:{front.port}\r\n\r\n".encode())
      check("…and so does the new one before it, which had said nothing yet", b" 200 " in await reader.readline(), still_open([(reader, writer)]))
      writer.close()
  with_front(scenario, web_ui=False)


def test_places_for_connections(check, monkeypatch):
  """As many as this process may have open files for, two each: a Mac's Terminal lets it have 256"""
  import resource
  from slurp.links import holder
  for files, places in ((256, 100), (1024, 400), (1048576, 400), (resource.RLIM_INFINITY, 400), (100, 40)):
    monkeypatch.setattr(resource, "getrlimit", lambda what, files=files: (files, files))
    check(f"{files} open files: {places} connections", holder.web_places() == places, holder.web_places())


def test_nothing_secret_in_the_logs(check):
  import logging
  from yarl import URL
  records = []
  class Keep(logging.Handler):
    def emit(self, record):
      records.append(self.format(record))
  keep = Keep(logging.DEBUG)
  # the levels slurp logs at: its own (with --log, and the holder's log), aiohttp's in the holder's log; NiceGUI's, as
  # the web UI's start left them (warnings only)
  names = {"slurp": logging.DEBUG, "aiohttp.access": logging.INFO, "aiohttp.server": logging.INFO, "aiohttp.web": logging.INFO,
           "nicegui": None, "uvicorn": None, "uvicorn.error": None, "uvicorn.access": None, "engineio.server": None, "socketio.server": None}
  async def scenario(front):
    levels = {}
    for name, level in names.items(): # (now: the web UI's start set its loggers' handlers)
      lg = logging.getLogger(name)
      levels[name] = lg.level
      if level is not None:
        lg.setLevel(level)
      lg.addHandler(keep)
    try:
      token = (await front.command("web_link", link="L1"))["token"]
      async with browser() as s:
        async with s.get(front.base + f"/?token={token}") as r:
          cid = client_id(await r.text())
        _, ws, _ = await open_socket(s, front.base, cid)
        ticket = s.cookie_jar.filter_cookies(URL(front.base)).get(f"slurp_web_{front.port}")
        async with s.get(front.base + f"/nothing-here?token={token}") as r:
          pass
        async with s.get(front.base + f"/_nicegui/{front.server.version}/static/nothing?token={token}") as r:
          pass
        if ws is not None:
          await ws.close()
      await front.command("web_unlink", link="L1")
    finally:
      for name in names:
        logging.getLogger(name).removeHandler(keep)
        logging.getLogger(name).setLevel(levels[name])
    text = "\n".join(records)
    check("the logs have something to say (else this check checks nothing)", records, records)
    check("…no token, ticket, key, client or tab id in any log record", token not in text and front.holder.key not in text
          and (ticket is None or ticket.value not in text) and cid not in text and "tab-1" not in text, text[-800:])
  with_front(scenario)


def test_nothing_a_stranger_sends_is_in_the_log(check, caplog):
  """Anyone who reaches the port can send these all day: each is answered as what it is (no error of the holder's), and leaves nothing in its
  log (a page of traceback, a path of 7 KB, one that begins a new line and looks like slurp's own)"""
  caplog.set_level("INFO")
  async def scenario(front):
    code, host = f"/_nicegui/{front.server.version}/static", f"Host: 127.0.0.1:{front.port}\r\n"
    fake = "x%0D%1B%5BK2026-12-27%2003:00:00,000%20INFO%20phone%207%20removed"
    async def send(data, cut=False):
      """-> the status of the answer (cut: it does not wait for one)"""
      reader, writer = await asyncio.open_connection("127.0.0.1", front.port)
      writer.write(data if isinstance(data, bytes) else data.encode())
      await writer.drain()
      if cut:
        writer.transport.abort()
        return None
      line = await asyncio.wait_for(reader.readline(), 5)
      writer.close()
      return int(line.split()[1])
    seen, get = len(caplog.records), lambda path, more="": f"GET {path} HTTP/1.1\r\n{host}{more}Connection: close\r\n\r\n"
    for what, data in {"no HTTP": "GARBAGE\r\n\r\n", "TLS": bytes.fromhex("16030100c6010000c20303") + b"x" * 40,
                       "a header of 9000 bytes": get("/", f"X-Long: {'a' * 9000}\r\n"), "400 headers": get("/", "".join(f"X-{i}: 1\r\n" for i in range(400))),
                       "a path of 9000 bytes": get("/" + "a" * 9000), "two Hosts": get("/", "Host: evil.example\r\n"),
                       "a header that is none": get("/", "no colon\r\n"), "a control character in one": get("/", "X: \x01\r\n"),
                       "a chunk that is none": f"POST / HTTP/1.1\r\n{host}Transfer-Encoding: chunked\r\n\r\nzz\r\n",
                       "a length that is none": f"POST / HTTP/1.1\r\n{host}Content-Length: x\r\n\r\n",
                       "a path that is no address": get("//[/"), "bytes that are no text": get(code + "/%ff%fe"), "a NUL": get("/static/%00"),
                       "a file's name of 5000 bytes": get("/static/" + "a" * 5000), "…of one directory": get("/static/" + "a/" * 2500),
                       "a new line in the name of one": get(f"{code}/{fake}"), "a query of odd things": get("/?token=%ff%00%0a&token=x&token="),
                       "cookies that are none": get("/terminal", "Cookie: =; ;;slurp_view; slurp_view=\xe9;\x7f=\r\n"),
                       "one that is no text": get("/terminal", "Cookie: slurp_view=\xff\r\n").encode("latin-1"),
                       "…at a file anyone gets": get("/static/nothing", "Cookie: slurp_view=\xff\r\n").encode("latin-1")}.items():
      status = await send(data)
      check(f"{what}: answered", 400 <= status < 500, status)
    for i in range(60): # (gone before the answer came)
      await send(get(f"{code}/{fake}" if i % 2 else f"{code}/{'y' * 7000}"), cut=True)
      await asyncio.sleep(i % 10 / 2000)
    await until(lambda: not front.holder.web_requests)
    await asyncio.sleep(0.1)
    said = [f"{r.name}: {r.getMessage()[:200]!r} {r.exc_text and r.exc_text[-120:]!r}" for r in caplog.records[seen:]]
    check("nothing of it in the log", not said, (len(said), said[:6]))
  with_front(scenario)


def test_the_web_uis_socket_must_stay_private(check):
  async def scenario(front):
    import os
    import socket
    open_dir = short_folder("slurp-open-")
    os.chmod(open_dir, 0o755)
    other = socket.socket(socket.AF_UNIX)
    other.bind(f"{open_dir}/n.sock")
    reply = await front.command("web_app", socket=f"{open_dir}/n.sock", version="4.1.0")
    check("a socket in a directory others can enter: refused", "private" in (reply.get("error") or ""), reply)
    token = (await front.command("web_link", link="L1"))["token"]
    path = front.server.path
    os.rename(path, path + ".away") # (someone else's socket in its place, as a cleaner of /tmp and another user could)
    shutil.copy(__file__, path)
    async with browser() as s:
      async with s.get(front.base + f"/?token={token}") as r:
        check("the web UI's socket replaced: the holder passes nothing on (503)", r.status == 503, r.status)
    os.unlink(path)
    os.rename(path + ".away", path)
    other.close()
  with_front(scenario)


def test_the_terminal_pages_socket_only_from_its_page(check):
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      async with s.get(base + f"/terminal?token={h.web_token}&fontsize=abc") as r:
        check("the terminal page (a font size that is not one: the usual one)",
              r.status == 200 and 'data-font-size="16"' in await r.text(), r.status)
      async with s.get(base + "/ws") as r:
        check("its socket asked for without a websocket: no", r.status == 400, r.status)
      h.deliveries["k"] = ("f.txt", b"data", __import__("time").time())
      async with s.get(base + "/download/k") as r:
        check("…its ticket stays unused: no download with it", r.status == 403, r.status)
      import aiohttp
      try:
        await s.ws_connect(base + "/ws?width=80&height=24", headers={"Origin": "http://localhost:9999"})
        status = 101
      except aiohttp.WSServerHandshakeError as e:
        status = e.status
      check("its socket from a page of another address (another port of localhost): refused", status == 403, status)
      try:
        await s.ws_connect(base + "/ws?width=abc&height=24", headers={"Origin": base})
        status = 101
      except aiohttp.WSServerHandshakeError as e:
        status = e.status
      async with s.get(base + "/download/k") as r:
        check("its socket asked for with a size that is not one: no, and its ticket stays unused (no download with it)",
              status == 400 and r.status == 403, (status, r.status))
      ws = await s.ws_connect(base + "/ws?width=80&height=24", headers={"Origin": base})
      await asyncio.sleep(0.2)
      check("its socket from its own page: a view of the holder", any(v.kind == "web" for v in h.views))
      await ws.close()
      await asyncio.sleep(0.2)
      async with s.get(base + f"/terminal?token={h.web_token}"): # (another page load: another ticket)
        pass
      ws = await s.ws_connect(base + "/ws?width=70000&height=70000", headers={"Origin": base})
      await asyncio.sleep(0.2)
      sizes = [(v.width, v.height) for v in h.views if v.kind == "web"]
      await ws.close()
      await asyncio.sleep(0.2)
      check("a size beyond any screen: the largest one (its view as usual, gone with its socket)",
            sizes == [(1000, 500)] and not any(v.kind == "web" for v in h.views), (sizes, [v.kind for v in h.views]))
  with_front(scenario, web_ui=False)


def test_the_flow_pictures_library_comes_through_the_holder(check):
  """Mermaid (ui.mermaid: the picture of how a transfer's data flows) is NiceGUI's own code, bundled with it in many
  parts that the page loads as it needs them: each comes through the holder as the rest of NiceGUI's code (nothing
  from another site), for the version that runs only"""
  async def scenario(front):
    import os
    from nicegui import dependencies, ui
    ui.mermaid # (NiceGUI's elements register their code when they are first asked for, as a page with a picture does)
    version = front.server.version
    key, module = next((k, m) for k, m in dependencies.esm_modules.items() if m.name == "nicegui-mermaid")
    parts = sorted(name for name in os.listdir(module.path) if name.endswith(".js"))
    component = next(k for k in dependencies.js_components if k.endswith("mermaid.js"))
    check("Mermaid as NiceGUI bundles it: its entry and its many parts", "index.js" in parts and len(parts) > 20, len(parts))
    async with browser() as stranger:
      refused = []
      for path in [f"components/{component}", *(f"esm/{key}/{name}" for name in parts)]:
        async with stranger.get(f"{front.base}/_nicegui/{version}/{path}") as r:
          if r.status != 200 or "javascript" not in r.headers.get("Content-Type", ""):
            refused.append((path, r.status, r.headers.get("Content-Type")))
      check("its element and every part of the library come through the holder", not refused, refused[:5])
      status = await raw_get(front.port, f"/_nicegui/9.9.9/esm/{key}/index.js")
      check("…not for another version of NiceGUI", status == 404, status)
  with_front(scenario)
