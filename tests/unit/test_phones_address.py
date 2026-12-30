"""The phones' address in the tailnet (links/share.py: start_phones, stop_phones; docs/remote/phone.md), against the stand-in
tailscale of test_tailscale.py: always the same port, tried again until Tailscale is there, never plain HTTP, gone with
slurp however that ends"""
import asyncio
import subprocess
import sys
import time
import types

import pytest

from slurp.links import share, tailscale
from test_tailscale import DNS, fake, run, status, until, web_link, web_server  # noqa: F401 (fake: a fixture)

pytest.importorskip("asyncssh")


def way_in(port, keep=0):
  link = web_link(relay=share.TAILSCALE + "://name", port=port)
  link.phones, link.uses, link.expiry, link.keep_port, link.web_token = True, None, None, keep, ""
  return link

async def start(manager, port, keep=0):
  link = way_in(port, keep)
  manager.start_phones(link)
  return link

async def end(manager, link):
  await manager.stop_phones()
  await until(link.task.done)

def served(fake): # noqa: F811
  return list(fake.read()["serve"].get("Foreground", {}).values())


def test_the_same_address_again(check, fake): # noqa: F811
  async def scenario():
    server = await web_server()
    port = server.sockets[0].getsockname()[1]
    m = share.ShareManager()
    link = await start(m, port)
    await until(link.ready)
    first, kept = link.address(), link.keep_port
    check("the machine's name over HTTPS, a port of the phones' own; not one of the links", first == f"https://{DNS}:8500" and kept == 8500 and m.links == [],
          (first, kept))
    web = m.create(web_link(relay=share.TAILSCALE + "://name", port=port))
    await until(web.ready)
    check("a web link beside it: another port", web.relay_port == 443, web.relay_port)
    await end(m, link)
    check("its end takes it back before anything else ends (the web view's port would be free), and only it",
          [list(e["TCP"]) for e in served(fake)] == [["443"]], served(fake))
    m.revoke(web)
    await m.stopped()
    m = share.ShareManager()
    link = await start(m, port, kept)
    await until(link.ready)
    check("after a restart: the same", link.address() == first, link.address())
    await end(m, link)
    fake.set(serve={"TCP": {str(kept): {"HTTPS": True}}})
    link = await start(m, port, kept)
    await until(lambda: link.relay_state == "broken")
    check("another has it: said, and never another port by itself", "8500" in link.relay_error and "is taken" in link.relay_error and link.port_taken == 1,
          link.relay_error)
    link.again = True
    await until(lambda: link.port_taken > 1, 5)
    check("…how often in a row", link.port_taken == 2, link.port_taken)
    fake.set(serve={})
    link.again = True
    check("free again: there, at once when someone looks", await until(link.ready, 5) and link.address() == first and link.port_taken == 0,
          (link.address(), link.port_taken))
    await end(m, link)
    fake.set(serve={"TCP": {"8500": {"HTTPS": True}}})
    link = await start(m, port)
    await until(link.ready)
    check("no port kept yet: the next free one", link.keep_port == 8501, link.keep_port)
    await end(m, link)
    server.close()
  run(scenario())


def test_beside_a_link_without_an_address_yet(check, fake): # noqa: F811
  """(its first certificate takes some seconds, or its port is another's: it has no port meanwhile)"""
  async def scenario():
    server = await web_server()
    port = server.sockets[0].getsockname()[1]
    m = share.ShareManager()
    slow = web_link(relay=share.TAILSCALE + "://name", port=port)
    slow.way = "name"
    m.links.append(slow)
    web = m.create(web_link(relay=share.TAILSCALE + "://name", port=port))
    check("another web link gets one", await until(web.ready), (web.relay_state, web.relay_error))
    m.links.remove(slow)
    m.revoke(web)
    m.links.append(slow)
    link = await start(m, port)
    check("the phones' first way in too", await until(link.ready) and link.keep_port == 8500, (link.relay_state, link.relay_error))
    m.links.remove(slow)
    await end(m, link)
    await m.stopped()
    server.close()
  run(scenario())


def test_two_links_that_start_together(check, fake): # noqa: F811
  """Neither has its port in Tailscale's configuration when the other one looks for a free one"""
  async def scenario():
    server = await web_server()
    port = server.sockets[0].getsockname()[1]
    m = share.ShareManager()
    links = [m.create(web_link(relay=share.TAILSCALE + "://name", port=port)) for _ in range(2)]
    check("each has a port of its own", await until(lambda: all(link.ready() for link in links)) and sorted(link.relay_port for link in links) == [443, 8443],
          [(link.relay_state, link.relay_port, link.relay_error) for link in links])
    for link in links:
      m.revoke(link)
    await m.stopped()
    server.close()
  run(scenario())


def test_the_order_of_its_end(check, fake, monkeypatch): # noqa: F811
  """A page is told through the address, so it goes after that; when the web view is gone already, it goes first"""
  async def scenario():
    server = await web_server()
    port, seen = server.sockets[0].getsockname()[1], []
    async def end_web(link):
      seen.append(len(served(fake)))
    m = share.ShareManager(end_web=end_web)
    for at_once, there in ((False, 1), (True, 0)):
      link = await start(m, port)
      await until(link.ready)
      await m.stop_phones(at_once)
      check(f"at_once={at_once}: its pages are told while it {'is there' if there else 'is gone'}", seen == [there] and served(fake) == []
            and m.phones is None, (seen, served(fake)))
      seen.clear()
      await until(link.task.done, 5)
      check("…it does not start again", link.task.done() and served(fake) == [] and link.relay_state == "closed", link.relay_state)
    async def hangs(link):
      raise RuntimeError("no answer")
    m.end_web = hangs
    link = await start(m, port)
    await until(link.ready)
    await m.stop_phones()
    check("its pages could not be told: gone all the same", served(fake) == [] and m.phones is None)
    link = await start(m, port)
    await m.stop_phones() # (while it starts)
    await until(link.task.done, 5)
    check("ended while it started: nothing of it stays", link.task.done() and await until(lambda: served(fake) == [], 3), served(fake))
    with monkeypatch.context() as patch:
      real, procs = asyncio.create_subprocess_exec, []
      async def made(*argv, **kw):
        procs.append(await real(*argv, **kw))
        await m.stop_phones()
        return procs[-1]
      patch.setattr(asyncio, "create_subprocess_exec", made)
      link = await start(m, port)
      await until(link.task.done, 5)
    check("…also while its process did, which nobody knew yet", link.task.done() and [p.returncode is not None for p in procs] == [True] and served(fake) == [],
          (procs, served(fake)))
    await m.stop_phones() # (none: nothing to do)
    link = await start(m, port)
    await until(link.ready)
    proc = link.tunnel
    await m.stopped()
    check("slurp ends as it is: its process is waited for", proc.returncode is not None and served(fake) == [], served(fake))
    await until(link.task.done, 5)
    server.close()
  run(scenario())


def test_its_end_is_not_confirmed(check, fake, monkeypatch): # noqa: F811
  """The session holder does not say that it let go of the way in: the web view stops, but after the phones' address. Whoever
  takes the web view's port on this machine then would get what a phone sends there: its key"""
  from slurp.links import holder
  from slurp.ui.webui import WebUI
  monkeypatch.setattr(holder, "under_holder", lambda: True)
  async def scenario():
    server = await web_server()
    asked, told = [], []
    webui = WebUI(types.SimpleNamespace(web_port=server.sockets[0].getsockname()[1], notify=lambda *a, **k: None))
    webui.server = types.SimpleNamespace(running=True, pages={"a": "phone-1", "b": "L1", "c": "phone-2", "d": "phone-1"}, end_link=told.append,
                                         stop=lambda: None)
    def request(cmd, **kw):
      asked.append((cmd, len(served(fake))))
      return {"ok": True} if cmd == "web_stop" else None
    webui.request = request
    m = webui.app.link_manager = share.ShareManager(end_web=webui.end_link)
    link = await start(m, webui.app.web_port)
    await until(link.ready)
    await m.stop_phones()
    check("the pages of each phone are told, a web link's not", sorted(told) == ["phone-1", "phone-2"], told)
    check("asked twice, then its address goes, then the web view", asked == [("web_unlink", 1), ("web_unlink", 1), ("web_stop", 0)]
          and webui.app.web_port is None and m.phones is None, asked)
    server.close()
  run(scenario())


def test_tailscale_later_never_plain_http(check, fake, caplog): # noqa: F811
  caplog.set_level("INFO", "slurp")
  async def scenario():
    server = await web_server()
    port = server.sockets[0].getsockname()[1]
    ready = fake.read()["prefs"]
    fake.set(status=status(backend="Stopped"))
    m = share.ShareManager()
    link = await start(m, port)
    await until(lambda: link.relay_state == "broken")
    check("Tailscale is off: said, tried again", "not logged in" in link.relay_error and not link.task.done(), link.relay_error)
    fake.set(status=status(https=False))
    link.again = True
    await until(lambda: "HTTPS" in link.relay_error, 5)
    check("no certificates: said, no plain http instead", link.relay_state == "broken" and not link.public_host and served(fake) == [], link.relay_error)
    fake.set(status=status(), prefs={})
    link.again = True
    check("not Tailscale's operator: said", await until(lambda: "operator" in link.relay_error, 5), link.relay_error)
    fake.set(prefs=ready)
    link.again = True
    check("then it is there", await until(link.ready, 5) and link.https and link.relay_error == "", link.address())
    said = [r for r in caplog.records if "tailscale of link" in r.getMessage()]
    check("none of the tries is a warning, which would come up in the terminal, each minute for as long as Tailscale is off",
          len(said) >= 3 and all(r.levelname == "INFO" for r in said), [(r.levelname, r.getMessage()) for r in said])
    new = status()
    new["Self"]["DNSName"], new["CertDomains"] = "box-1.tail1234.ts.net.", ["box-1.tail1234.ts.net"]
    fake.set(status=new)
    link.tunnel.terminate() # (Tailscale was switched off and on)
    await until(lambda: link.relay_state == "broken")
    link.again = True
    check("the machine has another name now: asked anew", await until(lambda: link.ready() and "box-1" in link.address(), 8), link.address())
    await end(m, link)
    server.close()
  run(scenario())


def test_an_error_does_not_end_it(check, fake, monkeypatch): # noqa: F811
  async def scenario():
    server = await web_server()
    m, real = share.ShareManager(), tailscale.used_ports
    monkeypatch.setattr(tailscale, "used_ports", lambda config: 1 / 0)
    link = await start(m, server.sockets[0].getsockname()[1])
    await until(lambda: link.relay_state == "broken")
    check("said", "zero" in link.relay_error, link.relay_error)
    monkeypatch.setattr(tailscale, "used_ports", real)
    link.again = True
    check("tried again", await until(link.ready, 5))
    await end(m, link)
    server.close()
  run(scenario())


def test_quit_does_not_wait_for_a_tailscale_that_hangs(check, fake, monkeypatch): # noqa: F811
  monkeypatch.setattr(tailscale, "state", lambda: time.sleep(8))
  async def scenario():
    m = share.ShareManager()
    link = await start(m, 9)
    await until(lambda: link.relay_state == "connecting")
    await m.stop_phones()
    link.task.cancel()
  started = time.monotonic()
  run(scenario()) # (asyncio.run waits for the threads of asyncio.to_thread)
  check("over at once", time.monotonic() - started < 5, time.monotonic() - started)


def test_it_ends_with_slurp_everywhere(check, fake): # noqa: F811
  """Where the kernel does not end it (macOS): a killed slurp closes the pipe that sh reads"""
  slurp = subprocess.Popen([sys.executable, "-c", """
import subprocess, time
from slurp.links import tailscale
subprocess.Popen(["sh", "-c", tailscale.WATCHED, "sh", *tailscale.name_argv(8500, 9)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, start_new_session=True)
time.sleep(60)"""])
  def wait(what):
    until = time.monotonic() + 10
    while bool(served(fake)) != what and time.monotonic() < until:
      time.sleep(0.05)
    return bool(served(fake)) == what
  try:
    check("it serves", wait(True))
  finally:
    slurp.kill()
    slurp.wait()
  check("killed: it goes too", wait(False))


def test_watched_ends_on_request(check, fake, monkeypatch): # noqa: F811
  """…while slurp runs: as stop_phones ends it. slurp's own end is the end of a pipe"""
  monkeypatch.setattr(share.sys, "platform", "darwin")
  async def scenario():
    server = await web_server()
    m = share.ShareManager()
    link = await start(m, server.sockets[0].getsockname()[1])
    check("it serves", await until(link.ready), link.relay_error)
    link.tunnel.stdin.close()
    check("the pipe ends: gone", await until(lambda: served(fake) == [], 3), served(fake))
    link.again = True
    check("(slurp is still there: once more)", await until(lambda: link.ready() and served(fake), 5), link.relay_error)
    await m.stop_phones()
    check("gone", await until(lambda: served(fake) == [], 3), served(fake))
    await until(link.task.done)
    web = m.create(web_link(relay=share.TAILSCALE + "://name", port=server.sockets[0].getsockname()[1]))
    check("a web link at the machine's name: so too", await until(web.ready) and web.tunnel.stdin is not None, web.relay_error)
    web.tunnel.stdin.close()
    check("…gone with the pipe", await until(lambda: served(fake) == [], 3), served(fake))
    check("…(once more)", await until(lambda: web.ready() and served(fake), 5), web.relay_error)
    m.revoke(web)
    check("…gone when it is revoked", await until(lambda: served(fake) == [], 3), served(fake))
    await m.stopped()
    server.close()
  run(scenario())
