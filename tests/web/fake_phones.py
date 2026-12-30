"""The app's part of the fake core for Open on a phone (ui/webcore_phones.py): the real codes, numbers and phones
(links/phones.py), without a session holder or Tailscale; the test sets the address, or why there is none"""
import shutil
import tempfile
import weakref

from slurp.links import phones


class FakePhoneCommands:
  phone_address = "https://box.tail1234.ts.net:8500"
  phone_why = ""
  phone_other = False # its port is another's
  phone_links = ()

  @property
  def phone_store(self):
    """(made when it is asked for the first time: most tests have no phones; in a folder of its own, gone with this: a page
    shown without the tests' sandbox must not write into the user's state)"""
    if "phone_kept" not in self.__dict__:
      folder = tempfile.mkdtemp(prefix="slurp-phones-")
      weakref.finalize(self, shutil.rmtree, folder, ignore_errors=True)
      self.phone_kept = phones.Phones(folder + "/phones.json")
    return self.phone_kept

  def phones_known(self):
    return self.phone_store.listed() if "phone_kept" in self.__dict__ else []

  def phone_scans(self, code=None, agent="iPhone Safari", icon=False):
    """A phone asks to be let in -> the number it shows"""
    return self.phone_store.ask_in(code, agent, icon=icon)["number"]

  def phone_in(self, agent="iPhone Safari", came=(), icon=False):
    """A phone is signed in -> its id"""
    return self.phone_store.let_in(self.phone_scans(agent=agent, icon=icon), came)["id"]

  async def phones(self, code=None):
    self.calls.append(("phones", code))
    store, pages = self.phone_store, list(self.server.pages.values()) if self.server is not None else []
    return {"address": self.phone_address, "why": self.phone_why, "another": self.phone_other, "phones": store.listed(), "waiting": store.waiting(),
            "open": {l: pages.count(l) for l in pages}, "links": list(self.phone_links), **({"code": store.code_state(code)} if code else {})}

  async def phone_code(self, by=None):
    self.calls.append(("phone_code", by))
    self.phone_codes = [*getattr(self, "phone_codes", []), self.phone_store.new_code(by)]
    return self.phone_codes[-1]

  async def phone_number(self, number, by=None):
    self.calls.append(("phone_number", number, by))
    try:
      phone = self.phone_store.let_in(number, [by] if by else [])
    except phones.Refused as e:
      return {"error": str(e)}
    return {"phone": phone["id"], "name": phone["name"]}

  async def phone_remove(self, pid, by=None):
    self.calls.append(("phone_remove", pid, by))
    name = self.phone_store.remove(pid)
    return {"name": name} if name else {"error": "it is signed out already"}

  async def phone_another(self):
    self.calls.append(("phone_another",))
    self.phone_other, self.phone_why, self.phone_address = False, "", "https://box.tail1234.ts.net:8501"
    return ""
