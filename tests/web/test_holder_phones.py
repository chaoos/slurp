"""The session holder and the phones signed in (docs/remote/phone.md): how a phone comes in (a code and its number, typed where
slurp is open), what is answered without a phone's key, what of a removed phone's ends. A holder in this process before
the real web UI, a phone as plain requests with the headers tailscale serve gives them."""
import asyncio
import json
import os
import stat
import threading
import time

import pytest

from nicekit import browser, client_id, connected, open_socket, with_front

pytest.importorskip("nicegui")

NAME = "box.tail1234.ts.net"
HOST = f"{NAME}:8500"
IPHONE = "Mozilla/5.0 (iPhone; x) Version/18.1 Mobile/15E148 Safari/604.1"
HEAD = {"Host": HOST, "X-Forwarded-Proto": "https", "X-Forwarded-For": "100.64.0.7", "Origin": f"https://{HOST}", "User-Agent": IPHONE}


async def let_phones_in(front, link="PH"):
  answer = await front.command("web_link", link=link, host=NAME, port=8500, phones=True)
  assert answer == {"token": ""}, answer

async def post(s, base, path, body, **head):
  async with s.post(base + path, data=body if isinstance(body, str) else json.dumps(body), headers={**HEAD, "Content-Type": "application/json", **head}) as r:
    return r.status, await r.json(), r.headers.get("Set-Cookie", "")

async def sign_in(front, s, came=(), **body):
  """A phone comes in -> (the app's answer to its number, its headers with its key)"""
  st, a, _ = await post(s, front.base, "/phone/in", body)
  assert st == 200, a
  got = await front.command("web_phone_number", number=a["number"], came=list(came))
  st, b, cookie = await post(s, front.base, "/phone/wait", {"secret": a["secret"]})
  assert (st, b) == (200, {"state": "in"}), b
  return got, {**HEAD, "Cookie": cookie.split(";")[0]}

async def page_of(s, front, head):
  """The phone opens slurp -> (its page's client id, its headers with its key and its ticket)"""
  async with s.get(front.base + "/", headers=head) as r:
    cid = client_id(await r.text())
    ticket = next(c for c in r.headers.getall("Set-Cookie") if c.startswith("__Host-slurp_web_8500=")).split(";")[0]
  return cid, {**head, "Cookie": f"{head['Cookie']}; {ticket}"}


def test_how_a_phone_comes_in(check):
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      r = await s.get(base + "/phone", headers=HEAD)
      check("no phones let in: their address is none of slurp's", r.status == 421, r.status)
      check("…nor is there a code to be had", "no phone is let in" in (await front.command("web_phone_code")).get("error", ""))
      await let_phones_in(front)
      r = await s.get(base + "/", headers=HEAD, allow_redirects=False)
      check("not signed in: to /phone", (r.status, r.headers.get("Location")) == (303, "/phone"), r.status)
      r = await s.get(base + "/phone", headers=HEAD)
      check("…in no frame of another page (a tap there would be a tap here)", r.status == 200 and r.headers.get("X-Frame-Options") == "DENY"
            and r.headers.get("Content-Security-Policy") == "frame-ancestors 'none'", dict(r.headers))
      code = await front.command("web_phone_code")
      st, a, _ = await post(s, base, "/phone/in", {"code": code["code"]})
      check("scanned: it shows a number of four digits", st == 200 and len(a["number"]) == 4 and a["number"].isdigit(), (st, a))
      st, b, _ = await post(s, base, "/phone/in", {"code": code["code"]})
      check("the second to scan it: used", st == 400 and "used already" in b["error"], b)
      st, b, cookie = await post(s, base, "/phone/wait", {"secret": a["secret"]})
      check("scanned alone: not in", b == {"state": "waiting"} and not cookie, b)
      said = await front.command("web_phones", code=code["ref"])
      check("the dialog hears who scanned its code", said["code"] == {"state": "waiting", "scanned": "iPhone, Safari"} and said["waiting"] == [], said)
      check("a wrong number", "look again (2 tries left)" in (await front.command("web_phone_number", number="x"))["error"])
      got = await front.command("web_phone_number", number=a["number"])
      check("its number typed: let in", got == {"phone": 1, "name": "iPhone, Safari"}, got)
      st, b, cookie = await post(s, base, "/phone/wait", {"secret": a["secret"]})
      check("its key: a cookie that no script reads, over HTTPS, of this address, sent from no other site", b == {"state": "in"}
            and cookie.startswith("__Host-slurp_phone=") and all(x in cookie for x in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/", "Max-Age=34560000"))
            and "Domain" not in cookie, cookie)
      from slurp.links import phones
      key, path = cookie.split(";")[0].split("=", 1)[1], phones.file_path()
      check("kept: only its hash, only for the user", key not in open(path).read() and stat.S_IMODE(os.stat(path).st_mode) == 0o600)
      mine = {**HEAD, "Cookie": f"__Host-slurp_phone={key}"}
      async with s.get(base + "/", headers=mine) as r:
        cid, cookies = client_id(await r.text()), r.headers.getall("Set-Cookie")
        check("the web UI, without a token; its key anew (400 days from now)", r.status == 200
              and any(c.startswith(f"__Host-slurp_phone={key}") for c in cookies), cookies)
        check("in no frame of another page", r.headers.get("X-Frame-Options") == "DENY")
      ticket = next(c for c in cookies if c.startswith("__Host-slurp_web_8500=")).split(";")[0]
      check("its page is of the phone", front.server.pages.get(cid) == "phone-1", front.server.pages)
      st, ws, answer = await open_socket(s, base, cid, origin=f"https://{HOST}", headers={**HEAD, "Cookie": ticket})
      check("its socket", connected(answer), (st, answer))
      await ws.close()
      _, two = await sign_in(front, s, icon=True)
      check("another phone, without a code: by its number alone; its icon's window is named", [p["name"] for p in (await front.command("web_phones"))["phones"]]
            == ["iPhone, Home Screen", "iPhone, Safari"], await front.command("web_phones"))
      st, a, _ = await post(s, base, "/phone/in", {}, Cookie=two["Cookie"])
      check("signed in, by a link on another site (its cookie came only with this): in, no number", (st, a) == (200, {"state": "in"}), a)
      phones_file = open(path).read()
      await front.command("web_unlink", link="PH")
      check("no phones let in any more: refused", (await s.get(base + "/", headers=two)).status == 421 and h.phones is None)
      phones.Phones().close() # (another slurp may have them now)
      await let_phones_in(front, "PH2")
      check("again: signed in still", (await s.get(base + "/", headers=two)).status == 200 and open(path).read() == phones_file)
      with pytest.raises(phones.Taken):
        phones.Phones()
  with_front(scenario)


def test_what_is_answered_without_a_key(check):
  """At the phones' address: /phone, what makes an app of it, and what a stranger gets at any address of slurp's. Every
  route of the holder is here: a new one is to be added"""
  async def scenario(front):
    from nicegui import __version__ as version
    from slurp.links import phoneapp
    h, base = front.holder, front.base
    await let_phones_in(front)
    link = (await front.command("web_link", link="L1", expires=None))["token"]
    async with browser() as s:
      code = f"/_nicegui/{version}/static/nicegui.js"
      paths = {"/": ("/", "/?token=", "/?token=x", f"/?token={h.web_token}"), "/terminal": ("/terminal", "/terminal?token=", "/terminal?token=x"),
               "/ws": ("/ws",), "/download/{key}": ("/download/x",), "/slurp-icons.ttf": ("/slurp-icons.ttf",), "/fonts/{name}": ("/fonts/x",),
               "/favicon.ico": ("/favicon.ico",), "/static": ("/static/js/textual.js",),
               "/_nicegui_ws/{tail}": ("/_nicegui_ws/socket.io/?EIO=4&transport=websocket", "/_nicegui_ws/socket.io/?EIO=4&transport=polling"),
               "/_nicegui/{tail}": (code, "/_nicegui/client/a/upload/1", "/_nicegui/slurp/download/" + "x" * 43, "/_nicegui/auto/static/a", "/_nicegui/")}
      own = {"/phone": ("/phone",), "/phone/in": ("/phone/in",), "/phone/wait": ("/phone/wait",),
             "app": ("/slurp.webmanifest", "/slurp-worker.js", "/slurp-app-180.png")}
      routes = {r.resource.canonical for r in h.web[0].app.router.routes()}
      check("every route is looked at", {r for r in routes if r != "/{name}"} == {*paths, *own} - {"app"}, routes)
      local = {"Host": f"127.0.0.1:{front.port}"}
      for path in (p for some in paths.values() for p in some):
        for method in ("GET", "HEAD", "POST", "PUT"):
          want, got = [await s.request(method, base + path, headers=head, allow_redirects=False) for head in (local, HEAD)]
          if path == "/" and method in ("GET", "HEAD"):
            check(f"{method} {path}: how to be let in", (got.status, got.headers.get("Location"), want.status) == (303, "/phone", 403), got.status)
          else:
            check(f"{method} {path}: as at any other address", got.status == want.status
                  and (got.status in (400, 403, 404, 405, 503) or path in (code, "/slurp-icons.ttf", "/favicon.ico", "/static/js/textual.js")),
                  (got.status, want.status))
          check(f"{method} {path}: no cookie", "Set-Cookie" not in got.headers, got.headers.get("Set-Cookie"))
      for path in (p for some in own.values() for p in some):
        check(f"{path}: not at another address", (await s.get(base + path, headers=local)).status in (404, 405))
      for path in own["/phone/in"] + own["/phone/wait"]:
        st, a, _ = await post(s, base, path, {}, **local, Origin=f"http://127.0.0.1:{front.port}", **{"X-Forwarded-Proto": "http"})
        check(f"{path}: not for a page at another address either", (st, a) == (403, {"error": "not for this address"}), (st, a))
      check("a web link's token opens the web UI here too, as at any address", (await s.get(base + f"/?token={link}", headers=HEAD)).status == 200)
      for name in own["app"]:
        r = await s.get(base + name, headers=HEAD)
        check(f"{name}: to anyone at the phones' address, the same for all", r.status == 200 and (await r.read()) == phoneapp.served(name[1:])[0], r.status)
      real, other = os.getuid, lambda: 54321
      os.getuid = other
      try:
        st, a, _ = await post(s, base, "/phone/in", {})
        check("a process of another user of this machine: no number (it could name any device)", st == 403, (st, a))
      finally:
        os.getuid = real
      code = (await front.command("web_phone_code"))["code"]
      for what, body, head in (("a page at another port of the machine's name", {"code": code}, {"Origin": f"https://{NAME}"}),
                               ("a page on another machine of the tailnet", {"code": code}, {"Origin": "https://other.tail1234.ts.net"}),
                               ("no page (no Origin)", {"code": code}, {"Origin": ""}),
                               ("a form", {"code": code}, {"Content-Type": "text/plain"}),
                               ("no JSON", "{", {}), ("JSON, but no object", "[1]", {}), ("too much", {"code": "x" * 5000}, {}),
                               ("the Funnel (from the internet)", {"code": code}, {"Tailscale-Funnel-Request": "?1"})):
        data = body if isinstance(body, str) else json.dumps(body)
        async with s.post(base + "/phone/in", data=data, headers={**HEAD, "Content-Type": "application/json", **head}) as r:
          check(f"{what}: refused", r.status == (421 if "Funnel" in what else 403), r.status)
      check("…and the code is not used up by any of it", (await post(s, base, "/phone/in", {"code": code}))[0] == 200)
      check("half a character: no error", (await post(s, base, "/phone/in", {"code": "\ud800"}))[0] == 400
            and (await post(s, base, "/phone/wait", {"secret": "\ud800"}))[1] == {"state": "gone"})
      async def in_two_parts(path, *meanwhile):
        """A body as over a slow line; meanwhile: a command of the app's"""
        reader, writer = await asyncio.open_connection("127.0.0.1", front.port)
        head = {f"POST {path} HTTP/1.1\r\nHost": HOST, **{k: v for k, v in HEAD.items() if k != "Host"},
                "Content-Type": "application/json", "Content-Length": 15, "Connection": "close"}
        writer.write("".join(f"{k}: {v}\r\n" for k, v in head.items()).encode() + b'\r\n{"touch"')
        await writer.drain()
        await asyncio.sleep(0.2)
        for cmd in meanwhile:
          await front.command(cmd, link="PH")
        writer.write(b": true}")
        answer = await reader.read()
        writer.close()
        return answer.split(b"\r\n")[0]
      for path in ("/phone/in", "/phone/wait"):
        check(f"{path}: a body in two parts is read whole", b" 200 " in await in_two_parts(path))
        said = await in_two_parts(path, "web_unlink")
        check(f"{path}: no phone is let in any more once it is there: refused", b" 403 " in said, said)
        await let_phones_in(front)
  with_front(scenario)


@pytest.mark.skipif(not os.path.exists("/proc/net/tcp"), reason="whose a connection is only Linux says")
def test_a_process_of_another_user_of_this_machine(check, monkeypatch):
  """It could name any device and take the places of the phones that wait. By whatever address it comes: 127.0.0.1 is also ::ffff:127.0.0.1, which
  is in another table of the kernel's; and also if it does not wait for its answer"""
  import io
  import socket
  import struct
  from slurp.links import holder
  head = {**HEAD, "Content-Type": "application/json", "Content-Length": 2, "Connection": "close"}
  request = "POST /phone/in HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in head.items()) + "\r\n{}"
  async def scenario(front):
    h = front.holder
    await let_phones_in(front)
    def opened(family):
      s = socket.socket(family)
      s.connect(("127.0.0.1" if family == socket.AF_INET else "::ffff:127.0.0.1", front.port))
      return s
    async def asks(family):
      """-> the status of its answer"""
      s = opened(family)
      s.sendall(request.encode())
      reader, writer = await asyncio.open_connection(sock=s)
      line = await asyncio.wait_for(reader.readline(), 5)
      writer.close()
      return int(line.split()[1])
    ways = [("127.0.0.1", socket.AF_INET)]
    try:
      opened(socket.AF_INET6).close()
      ways.append(("::ffff:127.0.0.1", socket.AF_INET6))
    except OSError: # (a machine without IPv6)
      pass
    for name, family in ways:
      check(f"by {name}, of this user (or tailscaled): a number", await asks(family) == 200)
    h.phones.waits.clear()
    me = os.getuid()
    monkeypatch.setattr(os, "getuid", lambda: me + 54321)
    for name, family in ways:
      check(f"by {name}, of another user: none", await asks(family) == 403)
      for how, reset in (("goes at once", False), ("goes with a reset", True)):
        s = opened(family)
        s.sendall(request[:40].encode())
        await asyncio.sleep(0.1) # (it is taken by now)
        s.sendall(request[40:].encode())
        if reset:
          s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        s.close()
        await asyncio.sleep(0.1)
        check(f"…one that {how} takes no place", not h.phones.waits, h.phones.waits)
        h.phones.waits.clear()
      s = opened(family) # (one that goes while the kernel's tables are read: after its connection's other end, before its own)
      own = f":{s.getsockname()[1]:04X}"
      monkeypatch.setattr(holder, "open", lambda path: io.StringIO("".join(x for x in open(path) if not x.split()[1].endswith(own))), raising=False)
      s.sendall(request.encode())
      reader, writer = await asyncio.open_connection(sock=s)
      line = await asyncio.wait_for(reader.readline(), 5)
      check("…nor one that goes just then", int(line.split()[1]) == 403 and not h.phones.waits, (line, h.phones.waits))
      writer.close()
      monkeypatch.delattr(holder, "open")
    monkeypatch.undo()
  with_front(scenario)


def test_a_body_that_is_not_what_it_says(check, monkeypatch, caplog):
  """Anyone in the tailnet may send one to the phones' two routes: it is refused, and nothing of it is in the holder's log (it was a page of
  traceback each time)"""
  import gzip
  from slurp.links import holder
  monkeypatch.setattr(holder, "PHONE_BODY_FOR", 0.5)
  caplog.set_level("INFO")
  async def scenario(front):
    await let_phones_in(front)
    async def send(path, body, cut=False, **head):
      """-> the status of the answer (cut: it goes in the middle of its body)"""
      reader, writer = await asyncio.open_connection("127.0.0.1", front.port)
      head = {**HEAD, "Content-Type": "application/json", "Content-Length": len(body), "Connection": "close", **head}
      writer.write(f"POST {path} HTTP/1.1\r\n".encode() + "".join(f"{k}: {v}\r\n" for k, v in head.items()).encode() + b"\r\n" + body)
      await writer.drain()
      if cut:
        await asyncio.sleep(0.05)
        writer.close()
        return None
      line = await asyncio.wait_for(reader.readline(), 5)
      writer.close()
      return int(line.split()[1])
    code = (await front.command("web_phone_code"))["code"]
    good = json.dumps({"code": code}).encode()
    seen = len(caplog.records)
    for path in ("/phone/in", "/phone/wait"):
      for what, body, more in ([(f"it says it is {kind}, and is not", good, {"Content-Encoding": kind}) for kind in ("gzip", "deflate", "br", "zstd")]
                               + [("compressed indeed (no browser does that)", gzip.compress(good), {"Content-Encoding": "gzip"}),
                                  ("lists in lists in lists", b"[" * 4000, {}), ("…in what it is asked for", b'{"code": ' + b"[" * 2000 + b"]" * 2000 + b"}", {}),
                                  ("it does not come", b"{", {"Content-Length": 100})]):
        st = await send(path, body, **more)
        check(f"{path}: {what}: refused", st == 403, st)
      await send(path, b"{", cut=True, **{"Content-Length": 100})
    await asyncio.sleep(0.2)
    said = [r.getMessage() + (r.exc_text or "")[-200:] for r in caplog.records[seen:]]
    check("nothing of it in the log", not said, (len(said), said[:3]))
    check("the code is as good as before", await send("/phone/in", good) == 200)
  with_front(scenario)


def test_an_empty_token_never_matches(check):
  async def scenario(front):
    h, base = front.holder, front.base
    await let_phones_in(front)
    check("the phones' way in has no token", h.web_links["PH"]["token"] == "")
    check("no token, an empty one: no link", h.token_link("") is None and h.token_link(" ") is None)
    async with browser() as s:
      for head in (HEAD, {"Host": f"127.0.0.1:{front.port}"}):
        for path in ("/?token=", "/?token", "/terminal?token=", "/?token=&token="):
          check(f"{path} at {head['Host']}: refused", (await s.get(base + path, headers=head, allow_redirects=False)).status == 403)
  with_front(scenario)


def test_a_key_is_of_the_phones_address_only(check):
  async def scenario(front):
    base = front.base
    await let_phones_in(front)
    async with browser() as s:
      _, mine = await sign_in(front, s)
      check("(at the phones' address: in)", (await s.get(base + "/", headers=mine)).status == 200)
      await front.command("web_link", link="NAME", host=NAME, port=8443)
      await front.command("web_link", link="ADDR", host=NAME, port=41234, https=False)
      for host, proto in ((f"{NAME}:8443", "https"), (f"{NAME}:41234", "http"), (NAME, "https"), (f"127.0.0.1:{front.port}", "http"),
                          ("localhost:8500", "https")):
        r = await s.get(base + "/", headers={**mine, "Host": host, "X-Forwarded-Proto": proto}, allow_redirects=False)
        check(f"{host}: the key opens nothing, and is not given out", r.status == 403 and "Set-Cookie" not in r.headers,
              (r.status, r.headers.get("Set-Cookie")))
        check(f"{host}: no /phone", (await s.get(base + "/phone", headers={**HEAD, "Host": host, "X-Forwarded-Proto": proto})).status == 404)
      st = [(await s.get(base + "/", headers={**HEAD, "Cookie": f"__Host-slurp_phone={k}"}, allow_redirects=False)).status
            for k in ("", "x", "x" * 43, "é" * 43)]
      check("keys that are none", st == [303] * 4, st)
      r = await s.get(base + "/", headers={**mine, "Cookie": f"__Host-slurp_phone={'x' * 43}; {mine['Cookie']}"})
      check("a second cookie of that name (another port's page can add one) does not take it away", r.status == 200, r.status)
      await front.command("web_link", link="PH", host=NAME, port=8500, https=False) # (the app never says so)
      r = await s.get(base + "/", headers={**mine, "X-Forwarded-Proto": "http"}, allow_redirects=False)
      check("were their address one of plain HTTP: no key is taken there or given out", r.status == 403 and "Set-Cookie" not in r.headers, r.status)
  with_front(scenario)


async def is_over(ws):
  async with asyncio.timeout(5): # (what its page was sent before that comes first)
    while (await ws.receive()).type.name not in ("CLOSE", "CLOSED", "CLOSING"):
      pass
  return True

def test_a_removed_phone(check, tmp_path, monkeypatch):
  """Its key, its ticket, its socket, a download and an upload under way: all end; another phone's go on"""
  from slurp.cluster import remote
  from slurp.state import ClusterState
  from slurp.web import download
  path, held, read = tmp_path / "big.bin", threading.Event(), remote.fs_read
  path.write_bytes(b"x" * (400 << 10))
  def slow(path, offset=0, size=None):
    if offset == 128 << 10: # (the third part waits)
      held.wait(20)
    return read(path, offset, size)
  monkeypatch.setattr(download, "PART", 64 << 10)
  monkeypatch.setattr(remote, "fs_read", slow)
  async def scenario(front):
    h, base = front.holder, front.base
    front.server.core.clusters[10] = ClusterState("Local")
    await let_phones_in(front)
    async with browser() as s:
      _, one = await sign_in(front, s)
      _, two = await sign_in(front, s)
      (cid, mine), (cid2, other) = await page_of(s, front, one), await page_of(s, front, two)
      _, ws, answer = await open_socket(s, base, cid, origin=f"https://{HOST}", headers=mine)
      _, ws2, answer2 = await open_socket(s, base, cid2, origin=f"https://{HOST}", headers=other)
      check("(two phones, a page each)", connected(answer) and connected(answer2))
      async def offer():
        from nicegui import Client, ui
        with Client.instances[cid]:
          field = ui.upload()
        return download.offer(front.server, Client.instances[cid], 10, str(path)), field.props["url"]
      url, to = await asyncio.to_thread(lambda: front.server.call(offer(), 5))
      down = await s.get(base + url, headers=mine)
      await asyncio.wait_for(down.content.readexactly(64 << 10), 5)
      async def endless():
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="big"\r\nContent-Type: text/plain\r\n\r\n'
        while True:
          yield b"x" * 1024
          await asyncio.sleep(0.02)
      up = asyncio.ensure_future(s.post(base + to, data=endless(), headers={**mine, "Content-Type": "multipart/form-data; boundary=b"}))
      for _ in range(100):
        await asyncio.sleep(0.02)
        if sum(link == "phone-1" for link, _ in h.web_requests) == 2:
          break
      check("(a download and an upload under way)", sorted(link for link, _ in h.web_requests) == ["phone-1", "phone-1"], h.web_requests)
      code = await front.command("web_phone_code", by="phone-1")
      check("Remove: its name", await front.command("web_phone_remove", phone=1) == {"name": "iPhone, Safari"})
      check("at once: its key, its ticket, its codes are none", (await s.get(base + "/", headers=mine, allow_redirects=False)).status == 303
            and (await open_socket(s, base, cid, origin=f"https://{HOST}", headers=mine))[0] == 403
            and (await s.get(base + url, headers=mine)).status == 403 and (await post(s, base, "/phone/in", {"code": code["code"]}))[0] == 400)
      check("…and it lets in nobody any more", "removed" in (await front.command("web_phone_number", number="1", by="phone-1", came=["phone-1"]))["error"]
            and "removed" in (await front.command("web_phone_code", by="phone-1"))["error"])
      await front.command("web_phone_cut", phone=1)
      check("cut: its socket", await is_over(ws))
      held.set()
      import aiohttp
      with pytest.raises(aiohttp.ClientError):
        await asyncio.wait_for(down.read(), 5)
      try:
        got = (await asyncio.wait_for(up, 5)).status
      except (aiohttp.ClientError, OSError) as e:
        got = repr(e)
      check("…its upload", got != 200, got)
      check("…nothing of it is left", not [link for link, _ in h.web_requests] and not [r for r in h.web_sockets if r[2].link == "phone-1"]
            and not [t for t in h.web_ui_tickets.values() if t.link == "phone-1"], h.web_requests)
      check("a second time: gone already", "already" in (await front.command("web_phone_remove", phone=1))["error"])
      check("the other phone goes on", (await s.get(base + "/", headers=other)).status == 200 and not ws2.closed)
      await ws2.close()
  with_front(scenario)


def test_a_phone_that_is_away(check, monkeypatch):
  """A locked phone: its page is there for 5 minutes, its ticket too. Removed meanwhile, both end at once: nothing waits for it"""
  from slurp.links import holder
  from slurp.web import away
  clock = [0.0]
  class Time: # (the holder's clock, put forward)
    def __getattr__(self, name):
      return getattr(time, name)
    def monotonic(self):
      return time.monotonic() + clock[0]
  async def scenario(front):
    from nicegui import Client
    h, base = front.holder, front.base
    await let_phones_in(front)
    async with browser() as s:
      _, one = await sign_in(front, s)
      cid, mine = await page_of(s, front, one)
      dial = lambda: open_socket(s, base, cid, origin=f"https://{HOST}", headers=mine)
      _, ws, answer = await dial()
      check("(its page, connected)", connected(answer))
      await ws.close()
      monkeypatch.setattr(holder, "time", Time())
      clock[0] = away.KEEP - 20
      status, ws, answer = await dial()
      check("back within 5 minutes: the same page goes on", connected(answer), (status, answer))
      await ws.close()
      clock[0] += away.KEEP + 5
      check("later: its ticket is over", (await dial())[0] == 403)
      r = await s.get(base + "/", headers={**mine, "NiceGUI-Check": "connect_error"}, allow_redirects=False)
      check("... it is to load slurp anew, still signed in", (r.status, r.headers.get("Location")) == (303, "/"), r.status)
      cid, mine = await page_of(s, front, one)
      _, ws, _ = await dial()
      await ws.close()
      await front.command("web_phone_remove", phone=1)
      check("removed while it is away: its ticket opens nothing", (await dial())[0] == 403)
      await asyncio.to_thread(front.server.end_link, "phone-1") # (webcore_phones.phone_remove)
      await front.command("web_phone_cut", phone=1)
      check("... its page is gone, and nothing of it is kept", cid not in Client.instances and not h.web_ui_tickets, (list(Client.instances), h.web_ui_tickets))
  with_front(scenario)


def test_removed_without_the_app(check, monkeypatch):
  """The app does not have the removed phone's pages cut (it hangs): the holder does, soon"""
  from slurp.links import holder
  monkeypatch.setattr(holder, "PHONE_CUT", 0.3)
  async def scenario(front):
    await let_phones_in(front)
    async with browser() as s:
      _, one = await sign_in(front, s)
      cid, mine = await page_of(s, front, one)
      _, ws, _ = await open_socket(s, front.base, cid, origin=f"https://{HOST}", headers=mine)
      await front.command("web_phone_remove", phone=1)
      check("its socket ends all the same", await is_over(ws))
  with_front(scenario)


def test_the_way_in_ends(check):
  """It stops (no web view, slurp quits): the phones' sockets end, they stay signed in. A late word of its address does not
  bring it back"""
  async def scenario(front):
    h, base = front.holder, front.base
    await let_phones_in(front)
    async with browser() as s:
      _, one = await sign_in(front, s)
      cid, mine = await page_of(s, front, one)
      _, ws, _ = await open_socket(s, base, cid, origin=f"https://{HOST}", headers=mine)
      await front.command("web_unlink", link="PH")
      check("its socket ends", await is_over(ws))
      late = await front.command("web_link", link="PH", host=NAME, port=8500, change=True)
      check("its address said late: refused", "ended" in late.get("error", "") and "PH" not in h.web_links and not h.allowed_host(HOST), late)
      await let_phones_in(front, "PH2")
      check("the next one: signed in still", (await s.get(base + "/", headers=one)).status == 200)
      await let_phones_in(front, "PH3")
      check("another in its place: one way in", "PH2" not in h.web_links and h.phone_link == "PH3" and h.phones is not None)
      await h.web_ui_set(None)
      r = await s.get(base + "/", headers=one)
      check("the web UI is away for a moment: not the terminal page; it asks again", r.status == 503, r.status)
      from slurp.links import phones
      check("(the phones are this slurp's)", "another slurp" in phones.taken())
      await h.web_stop()
      check("the web view stops: they are free, for this slurp's next one too", phones.taken() == "" and h.phones is None, phones.taken())
  with_front(scenario)


def test_a_page_comes_back_after_a_restart(check):
  """NiceGUI's own question of a page whose socket is refused: a phone's page loads anew when its ticket is not known any
  more (slurp started again: it knows no ticket of before), one that is removed too (/phone then says how to be let in). Until
  the phones' address is known here (slurp just started) it is to ask again"""
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      early = lambda: s.get(base + "/", headers={"Host": HOST, "NiceGUI-Check": "connect_error"}, allow_redirects=False)
      r = await early()
      check("no phone is let in: this address is not slurp's", r.status == 421, r.status)
      await front.command("web_link", link="PH", phones=True)
      r = await early()
      check("the phones' address is served, but not said here yet: ask again", r.status == 503, r.status)
      await let_phones_in(front)
      _, one = await sign_in(front, s)
      _, mine = await page_of(s, front, one)
      ask = lambda head: s.get(base + "/", headers={**head, "NiceGUI-Check": "connect_error"}, allow_redirects=False)
      r = await ask(mine)
      check("its ticket is good: it stays, and tries its socket again", r.status == 204, r.status)
      h.web_ui_tickets.clear()
      r = await ask(mine)
      check("its ticket is not known any more: load it anew", (r.status, r.headers.get("Location")) == (303, "/"), r.status)
      await front.command("web_phone_remove", phone=1)
      r = await ask(mine)
      check("removed: it hears so (NiceGUI loads the page anew then; one that said \"Session ended.\" leaves it at that)", r.status == 403, r.status)
      r = await s.get(base + "/", headers=mine, allow_redirects=False)
      check("... and its page, loaded anew: to /phone", (r.status, r.headers.get("Location")) == (303, "/phone"), r.status)
  with_front(scenario)


def test_last_seen(check):
  """A page that stays open for days is not loaded anew: its phone was seen just now all the same"""
  async def scenario(front):
    from slurp.links import phones
    await let_phones_in(front)
    async with browser() as s:
      _, one = await sign_in(front, s)
      await sign_in(front, s)
      cid, mine = await page_of(s, front, one)
      _, ws, _ = await open_socket(s, front.base, cid, origin=f"https://{HOST}", headers=mine)
      for p in front.holder.phones.data["phones"]:
        p["seen"] -= 86400
      told = {p["id"]: time.time() - p["seen"] for p in (await front.command("web_phones"))["phones"]}
      check("one with a page open: now; the other: a day ago", told[1] < 60 and told[2] > 86000, told)
      check("...written down", time.time() - phones.load()["phones"][0]["seen"] < 60, phones.load())
      await ws.close()
  with_front(scenario)


def test_who_let_it_in(check):
  """What the app says of who typed the number is kept with the phone; a terminal page's web link the holder knows"""
  async def scenario(front):
    h = front.holder
    await let_phones_in(front)
    await front.command("web_link", link="ab12")
    async with browser() as s:
      await sign_in(front, s, came=["ab12"])
      check("no page of a web link that ended types a number", "ended" in (await front.command("web_phone_number", number="1", by="cd34"))["error"])
      await sign_in(front, s, came=["phone-1"])
      listed = {p["id"]: p for p in (await front.command("web_phones"))["phones"]}
      check("the web link, the phone; what that one came through too", [(p["via"], p["links"], p["by"]) for p in (listed[1], listed[2])]
            == [([], ["ab12"], "web link ab12"), ([1], ["ab12"], "iPhone, Safari")], listed)
      check("the active view is slurp's terminal", (await front.command("web_phones"))["view"] is None)
      from slurp.links.holder import View
      view = View(h, "web", "a browser", lambda data: None, lambda code: None, 80, 24)
      view.link = "ab12"
      h.attach(view)
      check("…the terminal page of a web link: that link", (await front.command("web_phones"))["view"] == "ab12")
      h.detach(view)
      code = (await front.command("web_phone_code", by="ab12"))["code"]
      await front.command("web_unlink", link="ab12")
      check("a web link ends: a code its page made is good no more", (await post(s, front.base, "/phone/in", {"code": code}))[0] == 400)
  with_front(scenario)
