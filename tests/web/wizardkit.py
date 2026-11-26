"""Helpers of the transfer wizard's web tests (test_wizard_page.py, test_wizard_route.py, test_wizard_variants.py,
test_dialogs_wizard.py): the wizard opened by a page, its controls driven as a browser would"""
import gc

from nicekit import emit
from transferkit import until, view_of, with_tabs


def tabs(core):
  """The fake core's three tabs (transferkit.with_tabs), daint with a home as a connection has one -> (local, daint, jureca)"""
  local, daint, jureca = with_tabs(core)
  daint.connection.home = "/users/me"
  return local, daint, jureca

def click(control):
  """A click on a button (a wizard's own: with its tooltip's wrapper)"""
  emit(getattr(control, "button", control), "click", {})

def enter(field, value):
  """A value typed into a field, then Enter"""
  field.value = value
  emit(field, "keydown.enter", {})

def text_of(box):
  """The text an element shows: its own and that of what is in it"""
  return "".join(getattr(e, "text", "") or "" for e in [box, *box.descendants()])

def tip(control):
  """The tooltip of a wizard's button ("": none)"""
  return control.text or ""

def files(tmp_path):
  """A folder to copy (two files, two folders: 488.3 KiB) and a place for it -> (source, destination)"""
  src, dst = tmp_path / "run42", tmp_path / "dst"
  (src / "sub").mkdir(parents=True)
  dst.mkdir()
  (src / "sub" / "a.bin").write_bytes(b"x" * 500000)
  (src / "b.txt").write_bytes(b"hello")
  return src, dst

async def opened(user, core, answers, **how):
  """The wizard opened by the page (how: source_uid, editing) -> it; its answer goes to answers"""
  from nicegui import background_tasks
  from slurp.web.transferwizard import Wizard, open_wizard
  view = view_of(user)
  before = {id(o) for o in gc.get_objects() if isinstance(o, Wizard)}
  async def ask():
    answers.append(await open_wizard(view, **how))
  background_tasks.create(ask(), name="wizard", context=view.client)
  found = []
  await until(core, lambda: found.extend(o for o in gc.get_objects() if isinstance(o, Wizard) and id(o) not in before) or found, 3)
  await until(core, lambda: found and found[0].dialog.value, 3)
  return found[0] if found else None

async def at_route(user, core, src, dst, answers=None):
  """A new wizard between two folders of this machine, on its route step with its check done -> it"""
  w = await opened(user, core, [] if answers is None else answers)
  enter(w.src_path, str(src))
  await until(core, lambda: w.paths)
  w.dst_row["select"].value = "local"
  await until(core, lambda: w.dst_id == "local", 2)
  w.dst_path.value = str(dst)
  await until(core, lambda: w.dest_path)
  for _ in range(3):
    click(w.next)
  await until(core, lambda: w.step == 3 and w.plan.get("done"), 40)
  return w

def button(dialog, label):
  from nicegui import ui
  return next(b for b in dialog.descendants() if isinstance(b, ui.button) and b.text == label)
