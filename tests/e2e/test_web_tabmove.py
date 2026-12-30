"""Tabs moved with the mouse in a real browser (web/tabmove.py's MOVE_JS; Playwright: Chromium, and the others with
--browser): a tab dragged along its row goes where it is dropped (the mark shows where while it is dragged), a pinned
tab stays first and nothing goes before it, a click still chooses a tab and its ✕ still closes it, Esc gives up a
drag; the chosen tab stays in view. On a page of its own (tabmove_page.py); the page's side in the app's views: tests/web/test_tabmove.py."""
import os
import subprocess
import sys
import time
import urllib.request

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from linkkit import free_port  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture
def served():
  port = free_port()
  env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "..", "src"), os.environ.get("PYTHONPATH", "")]))
  env.pop("PYTEST_CURRENT_TEST", None) # (with it, NiceGUI's ui.run takes its port from its own test setup)
  proc = subprocess.Popen([sys.executable, os.path.join(HERE, "tabmove_page.py"), str(port)], env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
  try:
    for _ in range(200):
      try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)
        break
      except OSError:
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/"
  finally:
    proc.terminate()
    proc.wait(10)


def drag(page, name, onto, frac, before_drop=None):
  """Drag a tab onto another, at frac of its width; before_drop(): while it is dragged -> the page's order then"""
  a = page.locator(".q-tab", has_text=name).bounding_box()
  b = page.locator(".q-tab", has_text=onto).bounding_box()
  y = a["y"] + a["height"] / 2
  page.mouse.move(a["x"] + 15, y)
  page.mouse.down()
  page.mouse.move(b["x"] + b["width"] * frac, y, steps=10)
  seen = before_drop() if before_drop else None
  page.mouse.up()
  return seen

def order(page, was=None):
  if was is not None:
    page.wait_for_function("was => document.querySelector('#order').textContent !== was", arg=was, timeout=3000)
  return page.text_content("#order")


def test_tabs_move_with_the_mouse(served, page, check):
  page.goto(served)
  page.wait_for_function("document.querySelector('#order').textContent.length > 0")
  start = order(page)
  check("the row as made", start == "Transfers,alpha,beta,gamma,delta", start)
  marks = drag(page, "alpha", "gamma", 0.8, lambda: page.evaluate(
    "[...document.querySelectorAll('.slurp-dragging, .slurp-drop-before, .slurp-drop-after')].map(t => t.textContent.replace('close', '').trim() + ' ' + t.className.match(/slurp-(dragging|drop-\\w+)/)[0])"))
  check("while dragged: the tab follows, a mark where it goes", sorted(marks) == ["alpha slurp-dragging", "delta slurp-drop-before"], marks)
  check("dropped after gamma: it is there", order(page, start) == "Transfers,beta,gamma,alpha,delta", order(page))
  check("…the drag chose no tab", page.text_content("#said") == "", page.text_content("#said"))
  was = order(page)
  drag(page, "delta", "beta", 0.2)
  check("dropped before beta: it is there", order(page, was) == "Transfers,delta,beta,gamma,alpha", order(page))
  was = order(page)
  drag(page, "beta", "Transfers", 0.2)
  check("dropped before the pinned Transfers: it goes after it", order(page, was) == "Transfers,beta,delta,gamma,alpha", order(page))
  was = order(page)
  drag(page, "Transfers", "gamma", 0.8)
  page.wait_for_timeout(400)
  check("the pinned Transfers does not move", order(page) == was, order(page))
  page.locator(".q-tab", has_text="gamma").click()
  page.wait_for_timeout(300)
  check("a click still chooses a tab", page.text_content("#said") == "chose gamma", page.text_content("#said"))
  page.locator(".q-tab", has_text="alpha").locator(".q-btn").click()
  page.wait_for_timeout(300)
  check("…its ✕ still closes it (no drag)", page.text_content("#said") == "closed alpha" and order(page) == was, page.text_content("#said"))
  a = page.locator(".q-tab", has_text="gamma").bounding_box()
  page.mouse.move(a["x"] + 10, a["y"] + 10)
  page.mouse.down()
  page.mouse.move(a["x"] + 250, a["y"] + 10, steps=5)
  page.keyboard.press("Escape")
  page.mouse.up()
  page.wait_for_timeout(400)
  check("Esc while dragged: it stays where it was, no mark left", order(page) == was and page.locator(".slurp-dragging, .slurp-drop-before, .slurp-drop-after").count() == 0,
        order(page))


def test_a_drag_without_a_click(served, page, check):
  """A drag whose end brings no click (the pointer let go elsewhere, the tab redrawn under it) costs the next click nothing"""
  page.goto(served)
  page.wait_for_function("document.querySelector('#order').textContent.length > 0")
  start = order(page)
  page.evaluate("""() => {
    const [a, b] = ["alpha", "gamma"].map((name) => [...document.querySelectorAll(".q-tab")].find((t) => t.textContent.includes(name)));
    const at = (e) => { const r = e.getBoundingClientRect(); return {clientX: r.left + r.width * .8, clientY: r.top + 10}; };
    const send = (kind, target, more) => target.dispatchEvent(new PointerEvent(kind, {bubbles: true, cancelable: true, pointerType: "mouse", button: 0, ...more}));
    send("pointerdown", a, {buttons: 1, ...at(a)});
    send("pointermove", b, {buttons: 1, ...at(b)});
    send("pointerup", b, {buttons: 0, ...at(b)});
  }""")
  check("the drag moved the tab", order(page, start) == "Transfers,beta,gamma,alpha,delta", order(page))
  page.wait_for_timeout(100)
  page.locator(".q-tab", has_text="delta").click()
  page.wait_for_timeout(300)
  check("the next click counts", page.text_content("#said") == "chose delta", page.text_content("#said"))


def test_a_finger(served, page, check):
  """A finger swipes the row of tabs and moves none; a tap chooses; one in the middle of the chosen tab, near its ✕, does
  not close it (a browser gives such a tap to the small button), one on the ✕ does"""
  if page.context.browser.browser_type.name != "chromium":
    pytest.skip("touches are sent through Chromium's protocol")
  context = page.context.browser.new_context(viewport={"width": 390, "height": 700}, has_touch=True, is_mobile=True)
  phone = context.new_page()
  phone.goto(served)
  phone.wait_for_function("document.querySelector('#order').textContent.length > 0")
  start = order(phone)
  tab = lambda name: phone.locator(".q-tab", has_text=name)
  touch = context.new_cdp_session(phone)
  def finger(kind, *at):
    touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y} for x, y in at]})
  phone.add_style_tag(content=".q-tabs { max-width: 300px; }") # (narrower than its tabs)
  scrolled = lambda: phone.evaluate("document.querySelector('.q-tabs__content').scrollLeft")
  box = tab("beta").bounding_box()
  x, y = box["x"] + 20, box["y"] + box["height"] / 2
  finger("touchStart", (x, y))
  for step in range(1, 11):
    finger("touchMove", (x - 8 * step, y))
    phone.wait_for_timeout(16)
  finger("touchEnd")
  phone.wait_for_timeout(400)
  check("a swipe over the tabs moves the row, and no tab", scrolled() > 20 and order(phone) == start and phone.text_content("#said") == "",
        (scrolled(), order(phone), phone.text_content("#said")))
  tab("beta").locator(".q-btn").evaluate("e => e.click()")
  phone.wait_for_timeout(300)
  check("…a click on a ✕ after it that no finger makes (Enter of a tablet's keyboard) closes the tab", phone.text_content("#said") == "closed beta",
        phone.text_content("#said"))
  tab("beta").tap()
  phone.wait_for_timeout(300)
  check("the next tap chooses a tab", phone.text_content("#said") == "chose beta", phone.text_content("#said"))
  check("…on a phone only the chosen tab has its ✕", phone.locator(".q-tab .q-btn:visible").count() == 1)
  tab("beta").tap()
  phone.wait_for_timeout(300)
  check("a tap in the middle of the chosen tab does not close it", phone.text_content("#said") == "chose beta", phone.text_content("#said"))
  close = tab("beta").locator(".q-btn").bounding_box()
  phone.touchscreen.tap(close["x"] - 6, close["y"] + close["height"] / 2)
  phone.wait_for_timeout(300)
  check("…nor one beside the ✕", phone.text_content("#said") == "chose beta", phone.text_content("#said"))
  tab("beta").locator(".q-btn").tap()
  phone.wait_for_timeout(300)
  check("one on the ✕ does", phone.text_content("#said") == "closed beta", phone.text_content("#said"))
  context.close()


def test_the_chosen_tab_stays_in_view(served, page, check):
  """In a row narrower than its tabs, the chosen one with its ✕: when it is chosen, when it gets its icon and its whole name
  later, when the row gets narrower (a phone turned); a row that was scrolled stays where it is"""
  page.set_viewport_size({"width": 390, "height": 700})
  page.goto(served)
  page.wait_for_function("document.querySelector('#order').textContent.length > 0")
  page.add_style_tag(content=".q-tabs { max-width: 70vw; }")
  def out_of_view():
    """How far the chosen tab goes over its row's left and right edge"""
    page.wait_for_timeout(400)
    return page.evaluate("""() => {
      const tab = document.querySelector(".q-tab--active"), t = tab.getBoundingClientRect(), r = tab.parentElement.getBoundingClientRect();
      return [Math.max(0, r.left - t.left), Math.max(0, t.right - r.right)].map(Math.round);
    }""")
  page.locator(".q-tab", has_text="delta").click()
  check("a tab chosen", out_of_view() == [0, 0] and page.text_content("#said") == "chose delta", out_of_view())
  page.click("#fill")
  page.locator(".q-tab--active", has_text="and more").wait_for()
  check("…it gets its icon and its whole name", out_of_view() == [0, 0], out_of_view())
  page.set_viewport_size({"width": 340, "height": 700})
  check("…its row gets narrower", out_of_view() == [0, 0], out_of_view())
  page.evaluate("document.querySelector('.q-tabs__content').scrollLeft = 0")
  check("a row that was scrolled stays where it is", out_of_view()[1] > 100, out_of_view())
  page.locator(".q-tab", has_text="alpha").click()
  page.locator(".q-tab", has_text="delta").click()
  check("a tab chosen again", out_of_view() == [0, 0], out_of_view())
