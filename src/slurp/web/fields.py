"""The fields of a phone's page (web/narrow.py: on a phone only): what the browser does for them, beside the stylesheet (JS).

The field one types in stays in sight in its dialog. There the buttons are at the bottom edge, over what scrolls under them (a
sheet), and a phone's keyboard leaves little over them, held sideways one line; the browser brings a field into view, but does
not know of the buttons, and an iPhone's keyboard comes after that (Quasar makes the dialog lower then).

A path's field (class slurp-path) shows the path's end while nobody types in it: many begin alike, the end says which one it
is. A browser shows a text from its start, and again once the field is left; nothing says that slurp put another one into it."""

from .narrow import NARROW

# (of a script's editor the line with the caret; not a terminal: web/termkeys.py)
JS = """<script>
(() => {
  const narrow = matchMedia("NARROW"), view = window.visualViewport;
  function show() {
    const e = document.activeElement;
    const card = narrow.matches && (!view || Math.abs(view.scale - 1) < .01) && e?.matches("input, textarea, [contenteditable=true]") && !e.closest(".xterm")
      && e.closest(".q-dialog__inner > .q-card"); // (not while two fingers zoom)
    if (!card) return;
    const buttons = card.querySelector(":scope > .slurp-dialog-buttons");
    card.style.scrollPaddingBottom = buttons ? `${buttons.offsetHeight + 8}px` : "";
    const at = e.isContentEditable && getSelection().focusNode, line = at && (at.nodeType === 1 ? at : at.parentElement).closest(".cm-line");
    (line || e).scrollIntoView({block: "nearest"});
  }
  function ends() { // (once for each path, until its field was typed in or out of sight: a finger may have moved it since)
    if (narrow.matches) for (const e of document.querySelectorAll(".slurp-path input")) {
      const now = e.clientWidth && e !== document.activeElement ? `${e.clientWidth} ${e.scrollWidth} ${e.value}` : null;
      if (now && e.slurpEnd !== now) e.scrollLeft = e.scrollWidth;
      e.slurpEnd = now;
    }
  }
  const later = () => requestAnimationFrame(show); // (Quasar's part of it is done, and the tap that gave the focus)
  document.addEventListener("focusin", later);
  window.addEventListener("resize", later);
  view?.addEventListener("resize", later);
  document.addEventListener("focusout", (e) => { e.target.slurpEnd = null; requestAnimationFrame(ends); });
  setInterval(ends, 300);
})();
</script>""".replace("NARROW", NARROW)
