"""Downloads (web/download.py): a file of a tab to the browser that asked, streamed in parts with the tab's connection,
by a one-time key bound to the page and its web link, for a minute. In NiceGUI's simulated browser (the route as the
page's browser fetches it), and through the session holder in front of the real web UI (its ticket, its streaming: the
browser has the first part while the rest is read, a download cut short is not complete)."""
import asyncio
import gc
import os
import threading

import pytest

from nicekit import browser, client_id, with_front

pytest.importorskip("nicegui")

from slurp.state import ClusterState  # noqa: E402

DATA = bytes(range(256)) * 4100 + b"end" # (1 MB and a bit: parts of 64 KiB here)


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


@pytest.fixture
def reads(monkeypatch):
  """The parts read (offset, size), the reads held or failed as a test says (hold: an event a part waits for, fail: the
  offsets that fail)"""
  from slurp.cluster import remote
  from slurp.web import download
  monkeypatch.setattr(download, "PART", 64 << 10)
  real = remote.fs_read
  seen = {"parts": [], "hold": {}, "fail": set(), "threads": set()}
  def fs_read(path, offset=0, size=None):
    seen["parts"].append((offset, size))
    seen["threads"].add(threading.current_thread().name)
    if offset in seen["hold"]:
      seen["hold"][offset].wait(10)
    if offset in seen["fail"]:
      raise OSError("the connection was lost")
    return real(path, offset, size)
  monkeypatch.setattr(remote, "fs_read", fs_read)
  return seen


def test_a_download_in_the_page(check, core, tmp_path, reads, monkeypatch):
  from slurp.web import away, download
  path = tmp_path / "result ü.dat"
  path.write_bytes(DATA)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = ClusterState("Local")
  async def scenario(user, server):
    from slurp.web import files
    from slurp.web.view import TabPanel
    await user.open("/")
    await user.should_see("Jobs")
    panel = next(o for o in gc.get_objects() if isinstance(o, TabPanel) and not o.box.is_deleted)
    files.download(panel, str(path))
    response = await user.download.next(timeout=3)
    check("the file to the browser, whole: an attachment with its name (RFC 5987), its length, kept nowhere, octet-stream",
          response.status_code == 200 and response.content == DATA and response.headers["content-length"] == str(len(DATA))
          and response.headers["content-disposition"] == "attachment; filename=\"result _.dat\"; filename*=UTF-8''result%20%C3%BC.dat"
          and response.headers["cache-control"] == "no-store" and response.headers["content-type"] == "application/octet-stream",
          (response.status_code, dict(response.headers)))
    check("…read in parts (64 KiB here), on threads, not on NiceGUI's loop", reads["parts"] == [(o, min(64 << 10, len(DATA) - o)) for o in range(0, len(DATA), 64 << 10)]
          and not any("slurp-web" in t or t == "MainThread" for t in reads["threads"]), (reads["parts"][:3], reads["threads"]))
    await user.should_see(f"downloading result ü.dat ({__import__('humanize').naturalsize(len(DATA))})")
    url = str(response.request.url).removeprefix("http://test")
    again = await user.http_client.get(url)
    check("its key a second time: refused", again.status_code == 404 and "Download again" in again.text, (again.status_code, again.text))
    client = user.client
    key_url = download.offer(server, client, 10, str(path))
    server.downloads[key_url[-43:]].expires -= away.KEEP + 30 # (its page was away for as long as it is kept: it hears of the key when it is back)
    late = await user.http_client.get(key_url)
    check("a key used by a page that was away for minutes: the file", late.status_code == 200, late.status_code)
    key_url = download.offer(server, client, 10, str(path))
    server.downloads[key_url[-43:]].expires -= download.EXPIRY + 1
    late = await user.http_client.get(key_url)
    check("a key not used for longer: refused", late.status_code == 404, late.status_code)
    server.pages[client.id] = "L1" # (the page came through a web link …)
    key_url = download.offer(server, client, 10, str(path))
    other = await user.http_client.get(key_url, headers={"x-slurp-link": "L2"})
    check("…its key through another web link: refused (and used up)", other.status_code == 404 and key_url[-43:] not in server.downloads, other.status_code)
    key_url = download.offer(server, client, 10, str(path))
    ok = await user.http_client.get(key_url, headers={"x-slurp-link": "L1"})
    check("…through its own: the file", ok.status_code == 200 and ok.content == DATA, ok.status_code)
    for name, url in (("a key never made", download.ROUTE.format(key="x" * 43)),):
      refused = await user.http_client.get(url)
      check(f"{name}: refused", refused.status_code == 404, refused.status_code)
    os.chmod(path, 0)
    files.download(panel, str(path))
    if os.geteuid() != 0:
      await user.should_see(f"cannot download {path}: you cannot read it")
    os.chmod(path, 0o600)
    files.download(panel, str(tmp_path))
    await user.should_see(f"cannot download {tmp_path}: not a file")
    check("a directory, a file you cannot read: said so, nothing fetched", len(user.download.http_responses) == 1)
  from test_pages import simulate
  simulate(core, scenario)


def test_a_download_of_a_page_gone_or_a_tab_closed(check, core, tmp_path):
  from slurp.web import download
  path = tmp_path / "a.txt"
  path.write_text("a")
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = ClusterState("Local")
  async def scenario(user, server):
    from types import SimpleNamespace
    await user.open("/")
    await user.should_see("Jobs")
    closed = download.offer(server, user.client, 99, str(path))
    r = await user.http_client.get(closed)
    check("its tab closed meanwhile: refused", r.status_code == 404 and "its tab is closed" in r.text, (r.status_code, r.text))
    gone = download.offer(server, SimpleNamespace(id="no-such-page"), 10, str(path))
    r = await user.http_client.get(gone)
    check("its page gone: refused", r.status_code == 404, r.status_code)
  from test_pages import simulate
  simulate(core, scenario)


def test_the_disposition(check):
  from slurp.web.download import disposition
  check("ASCII: as it is", disposition("run.out") == 'attachment; filename="run.out"')
  check("quotes, backslashes, ; and %: replaced in the plain name, kept in the real one",
        disposition('a"b\\c;d%.txt') == "attachment; filename=\"a_b_c_d_.txt\"; filename*=UTF-8''a%22b%5Cc%3Bd%25.txt")
  check("control characters, a line break: never in the header", "\n" not in disposition("a\nb") and "\r" not in disposition("a\rb"))


# ---- through the holder (its ticket, GET only, streamed)
def offer(front, cid, path, uid=10):
  """(the test's loop) A key for the page cid, as Download makes one -> its URL"""
  async def make():
    from nicegui import Client
    from slurp.web import download
    return download.offer(front.server, Client.instances[cid], uid, str(path))
  return front.server.call(make(), 5)


def test_through_the_holder(check, tmp_path, reads):
  path = tmp_path / "big.bin"
  path.write_bytes(DATA)
  async def scenario(front):
    front.server.core.clusters[10] = ClusterState("Local")
    one = (await front.command("web_link", link="L1"))["token"]
    two = (await front.command("web_link", link="L2"))["token"]
    async with browser() as s, browser() as stranger, browser() as other:
      async with s.get(front.base + f"/?token={one}") as r:
        cid = client_id(await r.text())
      async with other.get(front.base + f"/?token={two}") as r:
        pass
      url = offer(front, cid, path)
      async with stranger.get(front.base + url) as r:
        check("without the browser's ticket: refused by the holder", r.status == 403, r.status)
      for method in ("HEAD", "POST", "PUT"):
        async with s.request(method, front.base + url) as r:
          check(f"{method}: refused by the holder (GET only)", r.status == 403, r.status)
      async with other.get(front.base + url) as r:
        check("a ticket of another web link (another browser): refused", r.status == 404, r.status)
      url = offer(front, cid, path)
      reads["parts"].clear()
      held = reads["hold"][128 << 10] = threading.Event() # (the third part waits …)
      async with s.get(front.base + url) as r:
        first = await asyncio.wait_for(r.content.readexactly(128 << 10), 5)
        ok = await until(lambda: len(reads["parts"]) == 3)
        check("streamed: the browser has the first parts while the rest is still to be read (one part ahead)", ok and first == DATA[:128 << 10]
              and len(reads["parts"]) == 3, reads["parts"])
        held.set() # (… until the browser had the first two)
        rest = await r.content.read()
        check("…then the rest: the whole file, its length known, no-store, not compressed", r.status == 200 and first + rest == DATA
              and r.headers.get("Content-Length") == str(len(DATA)) and r.headers.get("Cache-Control") == "no-store"
              and "Content-Encoding" not in r.headers and "attachment" in r.headers.get("Content-Disposition", ""), dict(r.headers))
      async with s.get(front.base + url) as r:
        check("its key a second time: refused", r.status == 404, r.status)
      url = offer(front, cid, path)
      reads["hold"].clear()
      reads["fail"].add(192 << 10) # (the fourth part cannot be read: the connection lost)
      got, error = b"", None
      import aiohttp
      try:
        async with s.get(front.base + url) as r:
          async for chunk in r.content.iter_any():
            got += chunk
      except aiohttp.ClientPayloadError as e:
        error = e
      check("a part that cannot be read: the browser's download is cut, not complete (fewer bytes than said, an error)",
            error is not None and len(got) < len(DATA) and got == DATA[:len(got)], (error, len(got)))
      reads["fail"].clear()
      url = offer(front, cid, tmp_path / "gone")
      async with s.get(front.base + url) as r:
        check("a file gone by the time it is fetched: said so, nothing saved", r.status == 404 and "no such file" in await r.text(), r.status)
      url = offer(front, cid, path)
      async with s.get(front.base + url) as r:
        check("(and the holder goes on: the next one whole)", await r.read() == DATA)
  with_front(scenario)
