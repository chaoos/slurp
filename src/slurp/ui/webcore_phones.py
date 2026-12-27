"""The app's side of the phones signed in (docs/remote/phone.md): their way in, a web link at an address that stays
(ShareManager.phones: not one of its links, so no list, count or countdown has it), kept up while a phone is signed in or a
dialog Open on a phone asks, and that dialog's commands. Who is signed in the session holder has (links/phones.py)."""

import asyncio
import logging
import time

from ..config import load_config, modify_config
from ..links import holder, phones as store, share

log = logging.getLogger("slurp")

SILENT = "the session holder did not answer: try again"
NO_HOLDER = "slurp runs without its session holder (--no-holder, --serve, or not in a terminal): no phone can be let in"
NESTED = "this slurp runs in a shell of another slurp: let phones in there"
UNKEPT = "The phones' address cannot be kept: slurp's settings cannot be written. After its next start slurp may have another one."


class PhoneCommands:
  """(a part of WebCore: self.app, self.loop, self.call, self.link_pages are WebCore's) Its state is changed on Textual's
  loop; the async commands are asked from there (the terminal's dialog) or from the web UI's loop"""
  ASKED = 150        # seconds the way in stays after a dialog asked last, with no phone signed in (a code is good for 120)
  AGAIN = 60         # ... until it is tried again when it could not start, and until the file is read again while it is not there
  SOON = 5           # ... until it is tried again while a dialog is open
  TAKEN = 3          # as often in a row its port was another's: the dialog offers another one (once: a slurp that is just ending)
  phone_list = ()    # the phones signed in (store.shown), as last seen: replaced as a whole, read from any loop
  phone_asked = -1e9 # (monotonic) when a dialog asked last
  phone_begun = -1e9 # ... when it was started last
  phone_next = 0.0   # ... when it may be started again
  phone_look = 0.0   # ... when the file is read again
  phone_lost = False # the holder lets no phone in any more, or its web view stopped: the way in is to end, then start again
  phone_task = None  # it is being started or ended, or the file is being read
  phone_asking = None # (the task) the holder is asked whether the way in is still there
  phone_over = False # slurp ends: it does not start again
  phone_why = ""     # why it did not start
  phone_unread = ""  # why their file could not be read, as warned of last
  phone_port = 0     # its port, kept (also when the config cannot be written)
  phone_unsure = ""  # a way in that the holder did not confirm: it may have it, and the file's lock with it

  def phones_known(self):
    """(any loop) The phones signed in, as last seen (what Revoke of a web link says)"""
    return self.phone_list

  def phones_seen(self, phones):
    self.phone_unread = ""
    self.phone_list = tuple(phones)
    share.phone_names = {f"{store.PHONE}{p['id']}": p["name"] for p in phones} # (the log's: share.by_whom)

  def phones_on(self):
    """The web view must stay (App.stop_web_if_unused)"""
    return self.app.link_manager.phones is not None or self.phone_task is not None

  # ---- the way in
  def phones_check(self):
    """(each 2 s, and when a dialog asks) What should be is made so: a way in while a phone is signed in or a dialog asks,
    else none. It is started anew when the web view stopped behind it; and when another slurp of this machine, which had
    the phones, ended"""
    if self.phone_task is not None or self.phone_over or not holder.under_holder():
      return
    now, link = time.monotonic(), self.app.link_manager.phones
    wanted = bool(self.phone_list) or now - self.phone_asked < self.ASKED
    if link is not None:
      gone = self.phone_lost or link.web_port != self.app.web_port # (the port behind it is free: whoever takes it gets the keys)
      if gone or link.task.done() or not wanted:
        self.phone_task = asyncio.ensure_future(self.phones_stop(gone))
      elif self.phone_asking is None:
        self.phone_asking = asyncio.ensure_future(self.phones_still(link))
    elif wanted and now >= self.phone_next:
      self.phone_task = asyncio.ensure_future(self.phones_start())
    elif now >= self.phone_look:
      self.phone_look = now + self.AGAIN
      self.phone_task = asyncio.ensure_future(self.phones_count())

  async def phones_still(self, link):
    """Is the way in still there, who is signed in? The holder hears its address again if it did not hear it"""
    try:
      if link.ready() and link.address() != getattr(link, "web_address_sent", ""):
        await asyncio.to_thread(self.app.webui.link_changed, link)
      reply = await asyncio.to_thread(self.app.webui.request, "web_phones")
      if link is self.app.link_manager.phones and isinstance(reply, dict):
        if "phones" in reply:
          self.phones_seen(reply["phones"])
        else:
          self.phone_lost = True
    except Exception: # (the next one asks again)
      log.exception("asking for the phones")
    finally:
      self.phone_asking = None

  async def phones_count(self):
    """Without a way in: who is signed in, by the file"""
    try:
      self.phones_seen(await asyncio.to_thread(lambda: store.shown(store.load())))
    except OSError as e:
      if self.phone_unread != str(e): # (once: it is read each minute, and a warning comes up in slurp's terminal)
        log.warning(f"the phones signed in: {e}")
      self.phone_unread = self.phone_why = str(e)
    finally:
      self.phone_task = None

  async def phones_start(self):
    self.phone_begun = time.monotonic()
    self.phone_next = self.phone_begun + self.AGAIN
    self.phone_lost = False
    try:
      self.phone_why = await self.phones_open()
    except Exception as e:
      log.exception("the phones' way in did not start")
      self.phone_why = str(e) or repr(e)
    finally:
      self.phone_task = None

  async def phones_open(self):
    """-> "" (it is there, its address is being made) or why not"""
    from .. import web
    from .webui import nested
    webui = self.app.webui
    def request(cmd, **kw):
      return asyncio.to_thread(webui.request, cmd, **kw)
    if nested(await request("web_phones")): # (the holder is another slurp's)
      return NESTED
    if self.phone_unsure:
      if await request("web_unlink", link=self.phone_unsure) is None:
        return SILENT
      self.phone_unsure = ""
    why = web.missing() or await asyncio.to_thread(store.taken) # (nothing is started for that; a phone never gets the terminal page)
    if why:
      return why
    reply, why = await asyncio.to_thread(webui.start)
    if not reply or not reply.get("port"):
      return f"the web view did not start: {(reply or {}).get('error', 'no answer from the session holder')}"
    self.app.web_port = reply["port"]
    if why is not None:
      return why
    link = share.Link("web", "the phones signed in", "", lambda: [], relay=share.TAILSCALE + "://name", uses=None, expiry=None, phones=True,
                      web_port=reply["port"], keep_port=self.phone_port or await asyncio.to_thread(self.kept_port))
    self.phone_unsure = link.id
    answer = await request("web_link", link=link.id, phones=True)
    if not isinstance(answer, dict):
      return SILENT
    self.phone_unsure = ""
    if answer.get("error"):
      return answer["error"]
    if not self.phone_over: # (slurp began to quit meanwhile)
      self.app.link_manager.start_phones(link)
    return ""

  @staticmethod
  def kept_port():
    kept = load_config().get("phone_port")
    port = kept.get(store.machine()) if isinstance(kept, dict) else None
    return port if isinstance(port, int) and 0 < port < 65536 else 0

  @staticmethod
  def keep_port(port):
    """Kept for this machine (0: forgotten) -> whether it could be written"""
    def change(data):
      kept = dict(data["phone_port"]) if isinstance(data.get("phone_port"), dict) else {}
      kept.pop(store.machine(), None)
      data["phone_port"] = {**kept, **({store.machine(): port} if port else {})}
    modify_config(change)
    return PhoneCommands.kept_port() == port

  async def phones_stop(self, gone=False):
    """gone: what is behind it is not there any more"""
    try:
      self.phone_unsure = self.app.link_manager.phones.id # (forgotten by the holder for sure before the next start)
      await self.app.link_manager.stop_phones(at_once=gone)
    except Exception:
      log.exception("ending the phones' way in")
    finally:
      self.phone_lost = False
      self.phone_task = None

  async def phones_end(self):
    """slurp ends: the way in ends before the web view behind it, for good"""
    self.phone_over = True
    if self.phone_task is not None:
      await asyncio.wait({self.phone_task}, timeout=40)
    await self.app.link_manager.stop_phones()

  def phones_event(self, kind, link):
    """(ShareManager's events of it: App.link_event) Its address is there: the holder hears it, its port is kept"""
    if kind != "relay" or link.relay_state != "ready":
      return
    self.phone_why = ""
    if self.phone_port != link.keep_port:
      self.phone_port = link.keep_port
      if self.kept_port() != link.keep_port and not self.keep_port(link.keep_port):
        self.phone_said(UNKEPT)
    asyncio.ensure_future(asyncio.to_thread(self.app.webui.link_changed, link))

  # ---- the dialogs'
  async def on_app(self, fn):
    """fn() on Textual's loop, asked from there or from the web UI's"""
    if self.loop is None or self.loop is asyncio.get_running_loop():
      return fn()
    return await self.call(fn)

  async def phone_ask(self, cmd, **kw):
    reply = await asyncio.to_thread(self.app.webui.request, cmd, **kw)
    return reply if isinstance(reply, dict) else {"error": SILENT}

  async def phones(self, code=None):
    """What a dialog shows (phoneview's docstring), asked again and again while it is open: that keeps the way in there.
    code: the name (ref) of the code it shows"""
    def ask():
      now, manager = time.monotonic(), self.app.link_manager
      soon = now - self.phone_asked > self.SOON or now - self.phone_begun > self.SOON # (it has just opened, or it was a while ago)
      if soon:
        self.phone_next = 0.0
      self.phone_asked = now
      self.phones_check()
      link = manager.phones
      if link is not None and soon and link.relay_state == "broken":
        link.again, self.phone_begun = True, now
      ready = link is not None and link.ready() and link.address() == getattr(link, "web_address_sent", "") # (the holder takes it)
      pages = list(self.link_pages.values())
      return link is not None, {
        "address": link.address() if ready else "", "phones": list(self.phone_list), "waiting": [], "open": {l: pages.count(l) for l in pages},
        "why": "" if ready else NO_HOLDER if not holder.under_holder() else link.relay_error if link is not None else self.phone_why,
        "another": link is not None and link.port_taken >= self.TAKEN,
        "links": [(l.id, l.title, l.kind, tuple(l.came)) for l in manager.active()]}
    there, data = await self.on_app(ask)
    if there:
      reply = await self.phone_ask("web_phones", code=code)
    else: # (its way is not there, or another slurp has them: who is signed in all the same)
      try:
        reply = {"phones": store.shown(await asyncio.to_thread(store.load))}
      except OSError as e:
        reply = {} if data["why"] else {"why": str(e)}
    return data | {k: v for k, v in reply.items() if k in ("phones", "waiting", "code", "why")}

  async def phone_by(self, by):
    """The web link of who asks. by None: slurp's terminal, or the page that shows it, if that is the active view"""
    return by if by is not None else (await self.phone_ask("web_phones")).get("view") or None

  async def phone_code(self, by=None):
    """A new code -> {code, ref, for} or {error}. by: the web link of the page that asks (phone-3: that phone)"""
    return await self.phone_ask("web_phone_code", by=await self.phone_by(by))

  async def phone_number(self, number, by=None):
    """The number that a phone shows was typed -> {phone, name} or {error}"""
    by = await self.phone_by(by)
    came = await self.on_app(lambda: self.app.link_manager.came(by))
    reply = await self.phone_ask("web_phone_number", number=number, by=by, came=came)
    if not reply.get("error"):
      share.audit(f"phone {reply['phone']} ({reply['name']}) signed in" + share.by_whom(by))
      now = await self.phone_ask("web_phones")
      def told():
        if "phones" in now:
          self.phones_seen(now["phones"])
        self.phone_said(f"{reply['name']} is signed in")
      await self.on_app(told)
    return reply

  async def phone_remove(self, pid, by=None):
    """Its key is gone, then its pages say that they ended, and are cut -> {name} or {error}"""
    if self.app.link_manager.phones is not None:
      reply = await self.phone_ask("web_phone_remove", phone=pid)
      if self.app.webui.running:
        await asyncio.to_thread(self.app.webui.server.end_link, f"{store.PHONE}{pid}")
      await self.phone_ask("web_phone_cut", phone=pid)
    else:
      reply = await asyncio.to_thread(self.remove_by_file, pid)
    if not reply.get("error"):
      share.audit(f"phone {pid} ({reply['name']}) removed" + share.by_whom(by))
      def told():
        self.phones_seen([p for p in self.phone_list if p["id"] != pid])
        self.phone_said(f"{reply['name']} was removed")
      await self.on_app(told)
    return reply

  @staticmethod
  def remove_by_file(pid):
    """(a thread) Remove while no way in is there: in the file, if no other slurp has it"""
    from ..phoneview import GONE
    try:
      phones = store.Phones()
    except store.Taken as e:
      return {"error": f"{e}: remove it there"}
    except OSError as e:
      return {"error": str(e)}
    try:
      name = phones.remove(pid)
      return {"name": name} if name else {"error": GONE}
    except OSError as e:
      return {"error": str(e)}
    finally:
      phones.close()

  async def phone_another(self):
    """Another port: only while the kept one is another's -> "" or why not"""
    def forget():
      link = self.app.link_manager.phones
      if link is None or not link.port_taken:
        return "the port is free again"
      self.keep_port(0)
      self.phone_port, link.keep_port, link.again = 0, 0, True # (it takes the next one that is free: ShareManager)
      return ""
    return await self.on_app(forget)

  def phone_said(self, text):
    """Every view hears it: a phone let in can do all that slurp can"""
    from ..phoneview import TITLE
    self.app.notify(text, title=TITLE, severity="warning", timeout=10)
    self.app.webui.publish(None, "link-notice", (TITLE, text, "warning", 10))
