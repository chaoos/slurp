"""Controls that wait for what they asked: while it runs, a button shows a spinner in place of its label and takes no
click (Quasar's loading), another control is disabled, a part of the page (fade) is dimmed; a second click meanwhile
does nothing. until: they stay so after the answer until the change shows in what the page shows (the next update of
the app: a job left the list of running ones, a tab is connecting), at most SETTLE seconds (Roman's choice: busy ends
when the effect is visible, not when the server answered)."""

import asyncio
import contextlib
import inspect

SETTLE = 20.0 # (seconds: at most this long waiting for until() after the answer)
LOOK = 0.2 # (how often until() is asked meanwhile)


def is_busy(control):
  return bool(control is not None and getattr(control, "_slurp_busy", False))

def _alive(element):
  return element is not None and not element.is_deleted

def _start(controls, fade):
  from nicegui import ui
  done = []
  for c in controls:
    if not _alive(c):
      continue
    c._slurp_busy = True
    if isinstance(c, ui.button):
      c.props("loading")
      done.append((c, "loading"))
    elif getattr(c, "enabled", False): # (a text that is clicked has none: only that a second click does nothing)
      c.disable()
      done.append((c, "enabled"))
    else:
      done.append((c, None))
  for f in fade:
    if _alive(f):
      f.classes("slurp-busy")
  return done

def _end(done, fade):
  for c, how in done:
    c._slurp_busy = False
    if c.is_deleted:
      continue
    if how == "loading":
      c.props(remove="loading")
    elif how == "enabled":
      c.enable()
  for f in fade:
    if _alive(f):
      f.classes(remove="slurp-busy")

async def settled(until, seconds=SETTLE):
  """until() is true, or seconds went by -> whether it is (until None: at once, True)"""
  if until is None:
    return True
  loop = asyncio.get_running_loop()
  end = loop.time() + seconds
  while True:
    try:
      if until():
        return True
    except Exception: # (what it looks at went meanwhile: as settled)
      return True
    if loop.time() >= end:
      return False
    await asyncio.sleep(LOOK)

@contextlib.asynccontextmanager
async def busy(*controls, fade=(), until=None, settle=SETTLE):
  """async with busy(button) as first: ... (first False: the control was busy already, a second click: do nothing).
  controls: what shows the wait (None and gone ones are left out); fade: an element or a list of them, dimmed
  meanwhile; until: after the block (when it did not raise), a check that the change shows, asked until it is true or
  settle seconds went by"""
  controls = [c for c in controls if c is not None]
  if any(is_busy(c) for c in controls):
    yield False
    return
  fade = [fade] if fade and not isinstance(fade, (list, tuple)) else list(fade or ())
  done = _start(controls, fade)
  try:
    yield True
    if done or fade: # (nothing shows the wait: nothing waits for the change)
      await settled(until, settle)
  finally:
    _end(done, fade)

def busy_click(work, *more, fade=(), until=None):
  """An on_click handler: work() (no arguments); when it is a coroutine, the clicked button (and more) are busy at once
  and until it is done, a second click doing nothing (until: as busy's, called with work's result); NiceGUI awaits it
  as any handler's, in the button's slot. What does its work at once (no coroutine) runs as it did"""
  def handler(event): # (a parameter without a default: NiceGUI hands the click's arguments only then)
    sender = getattr(event, "sender", None)
    controls = [c for c in (sender, *more) if c is not None]
    if any(is_busy(c) for c in controls):
      return None
    # (an async function's coroutine is made once NiceGUI runs the click: one whose run is cancelled before it begins,
    # e.g. as its page goes, leaves none that was never awaited)
    result = None if inspect.iscoroutinefunction(work) else work()
    if result is not None and not asyncio.iscoroutine(result) or result is None and not inspect.iscoroutinefunction(work):
      return result
    fades = [fade] if fade and not isinstance(fade, (list, tuple)) else list(fade or ())
    done = _start(controls, fades)
    async def waiting():
      try:
        value = await (work() if result is None else result)
        if until is not None:
          await settled(lambda: until(value))
        return value
      finally:
        if result is not None and inspect.getcoroutinestate(result) == inspect.CORO_CREATED:
          result.close()
        _end(done, fades)
    return waiting()
  return handler

OPENING_AFTER = 0.15 # (seconds: what answers sooner opens its dialog without the card in between)

async def opening(view, work):
  """Open first, then fill, for a dialog that asks something before it can be built: work (a coroutine) is awaited;
  when it takes longer than OPENING_AFTER, a card with a spinner shows meanwhile in the page (view: the BrowserView),
  closed by Esc or a click beside it -> (work's result, whether the card was closed: then the dialog does not open;
  work still ends, its result dropped). work's exception is raised as it would be"""
  from nicegui import ui
  task = asyncio.ensure_future(work)
  done, _ = await asyncio.wait({task}, timeout=OPENING_AFTER)
  if done:
    return task.result(), False
  closed = asyncio.Event()
  with view.area:
    with ui.dialog() as card, ui.card().classes("items-center q-pa-lg").props('data-testid="opening"'):
      ui.spinner(size="lg").props('aria-label="opening"')
  card.on_value_change(lambda e: None if e.value else closed.set())
  card.open()
  waiting = asyncio.ensure_future(closed.wait())
  try:
    await asyncio.wait({task, waiting}, return_when=asyncio.FIRST_COMPLETED)
  finally:
    waiting.cancel()
    if not card.is_deleted:
      card.close()
      card.delete()
  if not task.done(): # (closed: it is not waited for)
    task.add_done_callback(lambda t: t.cancelled() or t.exception())
    return None, True
  return task.result(), False
