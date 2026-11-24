"""The session holder in front of the web UI (docs/remote/web-access.md): what gets in and what does not. A holder in
this process (without an app: its web view only) before the real web UI (NiceGUI on its thread, on its socket), and a
browser as plain requests: the page with the link's token every time, the ticket of each browser for the rest, the
socket only from the page's own address, a web link's own token that opens nothing once the link ended."""
import asyncio
import os
import tempfile

import pytest

from nicekit import browser, client_id, connected, open_socket, with_front

pytest.importorskip("nicegui")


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
    h, base = front.holder, front.base
    async with browser() as stranger:
      async with stranger.get(base + "/_nicegui/4.1.0/static/nicegui.js") as r:
        check("NiceGUI's own code: for anyone who reaches the holder (the same for everyone), cached privately only",
              r.status == 200 and "private" in r.headers.get("Cache-Control", "") and "public" not in r.headers.get("Cache-Control", ""),
              (r.status, r.headers.get("Cache-Control")))
      async with stranger.get(base + "/_nicegui/auto/static/0123/x.txt") as r:
        check("what is a browser's (files the web UI hands out): not without a ticket", r.status == 403)
      async with stranger.get(base + "/_nicegui/4.1.0/../../terminal") as r:
        check("a path that climbs out: not passed on", r.status in (403, 404), r.status)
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


def test_the_apps_web_commands(check):
  """The web commands come only from the holder's own app (its key), over a connection it keeps; the web view it
  started is its own: stopped by it (or when it goes), not by a slurp started in a slurp shell"""
  from slurp.links import holder
  async def run():
    folder = tempfile.mkdtemp(prefix="slurp-holder-")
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
      check("a reply that came too late is not taken for the next request's (each has its id)", out["late"] is None
            and (out["after"] or {}).get("token") and out["after"]["token"] != (out["link"] or {}).get("token") and out["running"], out)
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
