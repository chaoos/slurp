"""The page's terminals (ui.xterm: a shell, a tab's login, the SSH check, a transfer's login) under a finger. A phone's
keyboard has no Esc, Tab, Ctrl nor arrows, covers half of the page, and xterm.js takes nothing of a finger but a tap. So
here: a bar of keys under the terminal, the next key with Ctrl, a finger that scrolls, the terminal over what the
keyboard leaves of the page, a smaller font, Paste and (in a shell) Copy.

terminal() makes a terminal with all of it, in a frame of its own (.slurp-term: the terminal, the bar under it); focus()
gives it the keys, which a touch screen does by a tap alone (the keyboard would come up by itself); fitted() is the size
of one that takes what its place has. The bar is there where the pointer is a finger, at every width (a tablet too); a
mouse sees nothing of this. How it is laid out on a phone: web/narrow.py's TERMINALS.

It is done in the browser (window.slurpKeys): a key of the bar is a key press for xterm.js, which makes the bytes of it
(vim's arrows are others than the prompt's), and what is typed goes the same way as from a real keyboard. Only Android's
keyboards press hardly a key, they change the field that xterm.js reads: what changed there is what is sent, at once. What is
pasted may be a password: it goes from the browser's clipboard (or the dialog's field) into the terminal, and is never the
value of an element of the page, nor logged."""

from .narrow import NARROW
from .theme import TERMINAL_DARK_BG
from .toast import toast

FONT = 12       # px of a terminal's font on a phone: 52 columns instead of 41 in 390px
KEYBOARD = 120  # px the page gets lower by at least when a phone's keyboard comes up (more than the browser's own bars)
SIZE_WAIT = 2.0 # seconds the browser is waited for to say a terminal's size (then it gets the one it is made for)

# the keys of the bar: two rows of seven, ↑ over ↓ (a wide screen has one row: ONE_ROW); its key, what is on it, its
# name where that is a sign or short
KEYS = [("esc", "Esc", "Escape"), ("|", "|", ""), ("/", "/", ""), ("-", "-", ""), ("up", "↑", "up"), ("~", "~", ""), ("paste", "Paste", "paste"),
        ("tab", "Tab", "Tab"), ("ctrl", "Ctrl", "Control, for the next key"), ("^c", "^C", "Control C"), ("left", "←", "left"),
        ("down", "↓", "down"), ("right", "→", "right"), ("copy", "Copy", "copy the screen")]
ONE_ROW = ["esc", "tab", "ctrl", "^c", "|", "/", "-", "~", "left", "down", "up", "right", "paste", "copy"]

CSS = """
.slurp-term { display: contents; } /* (with a mouse: the terminal alone, where it was made) */
.slurp-shell { height: calc(100vh - 12rem); } /* (what the page leaves it: it is fitted to its place) */
.slurp-keys { display: none; }
@media (pointer: coarse) {
  .slurp-term { --slurp-keys: 84px; display: flex; flex-direction: column; width: 100%; min-width: 0; }
  .slurp-shell { height: calc(100svh - 12rem - var(--slurp-keys)); }
  .slurp-term > :first-child { background: #000; } /* (its last line seldom ends where its place does) */
  .body--dark .slurp-term > :first-child { background: DARK; }
  .slurp-term > :first-child:not(.slurp-term-fixed) { overflow: hidden; overflow: clip; } /* (it has 80 columns until it is fitted) */
  .slurp-term .xterm { touch-action: manipulation; }
  .slurp-term .xterm-helper-textarea { font-size: 16px !important; /* (iOS zooms into a field with a smaller one) */
    min-width: 1px; min-height: 1px; } /* (it has no size until something is shown: Chrome's caret stays at its start then) */
  .slurp-term-fixed { max-width: 100%; overflow: auto; } /* (one that keeps its size) */
  .slurp-term-fixed > .xterm { width: max-content; }
  .slurp-keys { display: grid; flex: none; grid-template-columns: repeat(7, 1fr); grid-auto-rows: 36px; gap: 4px; padding: 4px;
    width: 100%; background: var(--s-panel); touch-action: none; }
  .slurp-keys button { font: 500 15px/1 system-ui, sans-serif; color: var(--s-fg); background: var(--s-code); border: 1px solid var(--s-line);
    border-radius: 6px; padding: 0; min-width: 0; white-space: nowrap; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
  .slurp-keys button.down { background: var(--s-line); } /* (not :active: Safari has none under a finger) */
  .slurp-keys button[aria-pressed="true"] { background: var(--s-accent); color: var(--s-accent-fg); border-color: var(--s-accent); }
  .slurp-keys:not(:has([data-key="copy"])) [data-key="paste"] { grid-row: span 2; }
  /* while the keyboard is there: the terminal and its keys over all of the page that it leaves (under dialogs); a tab's
     login with its title and its notes */
  body.slurp-keyboard :is(.slurp-term, .slurp-login):focus-within { position: fixed; z-index: 5000; top: var(--slurp-top, 0px); left: 0;
    width: 100%; max-width: none; height: var(--slurp-vh, 100dvh); min-height: 0; margin: 0; display: flex; flex-direction: column; flex-wrap: nowrap;
    background: var(--s-bg); }
  body.slurp-keyboard .slurp-login:focus-within { padding: 0; gap: 0; border: 0; border-radius: 0; }
  body.slurp-keyboard .slurp-login:focus-within > :not(.slurp-term) { padding: 2px 10px; }
  body.slurp-keyboard .slurp-login:focus-within .slurp-term { position: static; flex: 1 1 0; min-height: 0; }
  body.slurp-keyboard .slurp-term:focus-within > :first-child { flex: 1 1 0; height: auto; min-height: 0; max-height: none; }
}
@media (pointer: coarse) and (min-width: 701px) {
  .slurp-term { --slurp-keys: 44px; }
  .slurp-keys { grid-template-columns: none; grid-auto-columns: 1fr; grid-auto-flow: column; }
  .slurp-keys [data-key="paste"] { grid-row: auto !important; }
ORDER}
""".replace("DARK", TERMINAL_DARK_BG).replace("ORDER", "".join(f'  .slurp-keys [data-key="{key}"] {{ order: {i}; }}\n' for i, key in enumerate(ONE_ROW)))

# slurpKeys (dressed, fitted: also what web/theme.py's and web/shells.py's scripts call):
KEYS_JS = """<script>
window.slurpKeys = (() => {
  const NARROW = matchMedia("%(narrow)s"), FINGER = matchMedia("(pointer: coarse)");
  const component = (id) => { const c = getElement(Number(id)); return c && c.terminal ? c : null; };
  const terminal = (id) => component(id)?.terminal;
  const HOSTS = ".slurp-term > :first-child"; // (the terminals' elements)

  // ---- Ctrl for the next key: held for a terminal until something is typed there
  const armed = new Set();
  function arm(id, on) {
    id = Number(id);
    on ? armed.add(id) : armed.delete(id);
    document.querySelector(`.slurp-keys[data-term="${id}"] [data-key="ctrl"]`)?.setAttribute("aria-pressed", String(on));
  }
  const control = (c) => {
    if (c === " ") return String.fromCharCode(0);
    if (c === "?") return String.fromCharCode(127);
    if (c === "/") return String.fromCharCode(31); // (undo, as with a real keyboard)
    const code = c.toUpperCase().charCodeAt(0);
    return code >= 64 && code <= 95 ? String.fromCharCode(code - 64) : c;
  };
  // what a terminal sends: with Ctrl held one character is that key with Ctrl; more than one is no key (a word that was slid,
  // dictated or suggested): as it is, its first letter with Ctrl could be an Enter. What begins with ESC is an arrow or the
  // terminal's own answer: Ctrl stays
  function typed(id, d) {
    if (!armed.has(id) || typeof d !== "string" || !d || d.charCodeAt(0) === 27) return d;
    arm(id, false);
    return [...d].length > 1 ? d : control(d);
  }
  document.addEventListener("paste", (e) => { // (nor is what the browser itself pastes)
    const host = e.target.closest?.(HOSTS);
    if (host) arm(host.id.slice(3), false); // ("ng-12")
  }, true);

  // ---- a word a phone's keyboard still composes (Android: every word, until a space; that is sent already: below)
  let composing = null; // the field it is composed in
  document.addEventListener("compositionstart", (e) => { composing = e.target; }, true);
  document.addEventListener("compositionend", () => { composing = null; }, true);
  function anew(t) { // the composition ends here: the keyboard begins a new word
    t.textarea.blur();
    t.focus();
    composing = null;
  }
  function press(t, key, keyCode, ctrlKey) {
    t.textarea.dispatchEvent(new KeyboardEvent("keydown", {key, keyCode, which: keyCode, ctrlKey, bubbles: true, cancelable: true}));
    // (and up again: while a key is down xterm.js drops what comes without one, as an iPhone's word that was slid, dictated or
    // suggested. Shift's: with any other it takes the focus, and the keyboard would open)
    t.textarea.dispatchEvent(new KeyboardEvent("keyup", {key: "Shift", keyCode: 16, which: 16, bubbles: true}));
  }
  function settle(t) { // it is sent as it is
    if (!composing || composing !== t.textarea) return;
    press(t, "NumLock", 144, false); // (a key that sends nothing: xterm.js sends the word before any key)
    anew(t);
  }
  document.addEventListener("input", (e) => {
    const host = e.target.closest?.(HOSTS), id = host && Number(host.id.slice(3));
    if (!host || !armed.has(id) || !e.data || e.inputType !== "insertCompositionText") return; // (not Android's: it stops below)
    if ([...e.data].length > 1) { arm(id, false); return; } // (a word that was slid: it is composed as ever)
    const t = terminal(id); // (Ctrl, then a letter that is only composed: no word, it is taken now that it is in the field)
    anew(t);
    t.input(e.data);
  });

  // ---- Android's keyboards: hardly a key (each is 229), they change the terminal's field. They compose a word there, take one
  // back for a backspace, correct it, put another in its place. xterm.js sends a word once it is over (a q in less would
  // wait for a space), shows it over the screen until then, and loses what is changed in one that is taken back (its issues
  // 3600, 4173). So it hears nothing of this. What a change did to the field's text is what is sent, at once: a DEL for each
  // character that went, then what came
  const ANDROID = /Android|Linux|CrOS/.test(navigator.userAgent) && !navigator.vendor.startsWith("Apple"); // (Linux: Android that asks for a computer's page)
  const android = (field) => ANDROID && FINGER.matches && !!field.matches?.(".xterm-helper-textarea") && !!field.closest(HOSTS);
  // (always before what is typed: where nothing is, some keyboards do nothing for a backspace)
  const SPARE = "\\n".repeat(8);
  // the field's text as the last change left it (with another, xterm.js has been there: it empties the field after an Enter,
  // a ^C, a paste, and puts there what is selected on the screen, for a mouse's menu); the key that is down is one for the
  // field; xterm.js took a key press for the change; AltGr or a dead key was pressed, xterm.js lets the next key pass; the key that
  // is down found a caret that was moved from the text's end; it found letters selected; the caret rests elsewhere than at that end
  let ours = "", soft = false, pressed = false, dead = false, moved = false, chosen = false, away = false, resting = 0;
  let theirs = ""; // the same as the shell has it: what is typed at a caret that was moved comes at its end
  const lines = (text) => text.search(/[^\\n]|$/); // (those at its start)
  const bare = (text) => text.slice(lines(text)); // (how many of them there are only the field knows)
  const few = (field) => { // (or the caret is among them)
    const at = field.selectionEnd, there = lines(field.value);
    return at < there || at === there && at < SPARE.length / 2;
  };
  function fill(field) {
    ours = theirs = field.value = SPARE;
    field.setSelectionRange(SPARE.length, SPARE.length);
  }
  const here = (field) => field === document.activeElement && android(field);
  const spare = (field) => { if (here(field) && few(field)) fill(field); };
  // the program's cursor went elsewhere by a key, a tap that it got (vim), a finger that scrolled in it: what is in the field
  // is no longer what stands before it, a word there is over
  function past(t) {
    if (!here(t.textarea)) return;
    if (composing === t.textarea) anew(t);
    else fill(t.textarea);
  }
  // (a shell takes a letter away with all that has no place of its own: its marks, a joiner, a syllable's vowel, a flag's letters)
  const cells = (text) => text.match(/\\n|[^][\\p{Mn}\\p{Me}\\u1160-\\u11FF\\u200B-\\u200F\\u2060\\uFEFF\\u{E0020}-\\u{E007F}]*/gu) ?? [];
  function changed(t, id, e) {
    const now = t.textarea.value;
    if (now === ours) return; // (Firefox says so once more as a composed word is over)
    const word = e.data && now.endsWith(e.data) && ours.startsWith(now.slice(0, -e.data.length)); // (the last one, still composed)
    let went = cells(ours), came = cells(now), same = 0, behind = 0;
    const least = Math.min(went.length, came.length), most = word ? 0 : Math.min(least, cells(now.slice(t.textarea.selectionEnd)).length);
    while (behind < most && went.at(-1 - behind) === came.at(-1 - behind)) behind++; // (first: what came may begin as this does)
    while (same < least - behind && went[same] === came[same]) same++;
    went = went.slice(same);
    came = came.slice(same);
    // (what is behind the caret, which a finger on the space bar moved: the shell's is where it was, what is typed or erased
    // here is there; but where a word was corrected, what is behind it is typed anew. Chosen, not composed: a suggestion for it)
    const there = moved && (!chosen || e.inputType === "insertCompositionText") && (went.length === behind || came.length === behind);
    if (there || bare(theirs) !== bare(ours) || [...went, ...came].includes("\\n")) {
      went.length -= behind;
      came.length -= behind;
    }
    if (went.length && came[0]?.startsWith(went[0])) came[0] = came[0].slice(went.shift().length); // (a mark for a letter that is there: it alone)
    const undo = /^history/.test(e.inputType);
    if (undo) came = came.slice(Math.max(lines(now) - same, 0)); // (one of the spare lines may be back, that is no Enter)
    const spares = Math.min(Math.max(lines(ours) - same, 0), went.length), text = came.join("");
    const gone = went.length - spares || Math.min(spares, 1); // (of the spare lines one: what is before them only the shell knows)
    theirs = cells(theirs).slice(0, -gone || undefined).join("") + text;
    if (!gone && !text) return;
    const key = armed.has(id) && gone + came.length === 1, pasted = (undo || came.length > 1) && text.includes("\\n"); // (from the keyboard's clipboard)
    if (pasted) arm(id, false);
    const [from, to] = pasted && t.modes.bracketedPasteMode ? ["\\x1b[200~", "\\x1b[201~"] : ["", ""];
    t.input("\\x7f".repeat(gone) + from + text.replaceAll("\\n", "\\r") + to);
    if (!key) return;
    ours = now; // (Firefox says so once more)
    anew(t); // (a key with Ctrl is no letter of a word)
  }
  const hear = (kinds, what) => {
    for (const kind of kinds) document.addEventListener(kind, (e) => {
      const id = android(e.target) && Number(e.target.closest(HOSTS).id.slice(3)), t = id && terminal(id);
      if (t) what(e, e.target, t, id);
    }, true); // (before xterm.js, which hears nothing of an event that stops here)
  };
  hear(["focusin"], (e, field) => { if (!field.value) fill(field); });
  hear(["compositionstart", "compositionupdate", "compositionend"], (e) => e.stopPropagation());
  hear(["keydown"], (e, field) => {
    // a key may be the keyboard's way to change the field too: a backspace (Samsung's), a digit, in Firefox a word of one
    // letter that is over (it is selected, the key puts it there again). A key of a real keyboard has a code
    const back = e.keyCode === 8, over = field.selectionStart < field.selectionEnd;
    soft = e.keyCode === 229 || e.isTrusted && !e.ctrlKey && !e.altKey && !e.metaKey && (back || e.key.length === 1 && (!e.code || over));
    pressed = false;
    if (/^(Dead|AltGraph)$/.test(e.key)) dead = true;
    if (!soft) return;
    if (dead && back) dead = false; // (it passes this one, not the Enter after it)
    else e.stopPropagation();
    if (field.value !== ours || few(field)) fill(field); // (now: the timers wait while the page is busy)
    // (Firefox selects first what the keyboard is about to change: a word further back that it puts right, the letter that a
    // backspace takes, the word at the caret for a letter more in it. So there it counts where the caret was before)
    const letters = cells(field.value.slice(field.selectionStart, field.selectionEnd)).length;
    chosen = letters > 1;
    moved = letters ? away : field.selectionEnd < field.value.length;
  });
  document.addEventListener("selectionchange", () => { // (the keyboard's own steps follow one another faster)
    clearTimeout(resting);
    resting = setTimeout(() => { const f = document.activeElement; away = here(f) && f.selectionEnd < f.value.length; }, 50);
  }, true);
  hear(["keypress"], (e) => {
    if (soft) e.stopPropagation();
    else pressed = true; // (a real key, of a keyboard at a tablet)
  });
  hear(["beforeinput"], (e, field) => { // (a menu's Cut: what xterm.js has put there, all of it selected, is none of the shell's line)
    if (field.value !== ours) ours = theirs = field.value.slice(0, field.selectionStart);
  });
  hear(["input"], (e, field, t, id) => {
    e.stopPropagation();
    if (!pressed && e.inputType !== "insertFromPaste") changed(t, id, e);
    else if (bare(theirs) === bare(ours)) theirs = field.value; // (xterm.js sent it)
    pressed = moved = false;
    ours = field.value;
    setTimeout(() => spare(field));
  });
  document.addEventListener("contextmenu", () => setTimeout(() => spare(document.activeElement)), true); // (a finger that rests: xterm.js empties it)

  // ---- the bar
  // (the characters' codes are not their own: xterm.js drops those under 48)
  const CODES = {esc: ["Escape", 27], tab: ["Tab", 9], left: ["ArrowLeft", 37], up: ["ArrowUp", 38], right: ["ArrowRight", 39], down: ["ArrowDown", 40],
                 "^c": ["c", 67], "|": ["|", 220], "/": ["/", 191], "-": ["-", 189], "~": ["~", 192]};
  const ARROWS = ["left", "up", "right", "down"];
  function key(id, name, ctrl) {
    const t = terminal(id);
    if (!t) return release();
    settle(t);
    const [k, code] = CODES[name];
    press(t, k, code, ctrl || name === "^c");
  }
  let held = 0, down = null; // (an arrow held down goes on: its timer; the key under the finger)
  const release = () => { clearTimeout(held); held = 0; down?.classList.remove("down"); down = null; };
  document.addEventListener("pointerdown", (e) => {
    const bar = e.target.closest?.(".slurp-keys"), button = e.target.closest?.("[data-key]");
    if (!bar) return;
    e.preventDefault(); // (the terminal keeps the focus, and with it the keyboard stays)
    release();
    down = button;
    down?.classList.add("down");
    const id = Number(bar.dataset.term), name = button?.dataset.key;
    if (name === "ctrl") {
      const t = terminal(id);
      if (t) {
        settle(t);
        if (!android(t.textarea)) t.textarea.value = ""; // (all of it is sent; the letter's anew() would empty it, which xterm.js takes for a backspace)
      }
      arm(id, !armed.has(id));
    }
    if (!(name in CODES)) return; // (Paste, Copy: a click, the clipboard needs one)
    const arrow = ARROWS.includes(name), ctrl = arrow && armed.has(id); // (Ctrl and an arrow: a word further)
    if (arrow || name === "esc" || name === "^c") arm(id, false);
    key(id, name, ctrl);
    if (!arrow) return;
    const again = () => { key(id, name, ctrl); if (held) held = setTimeout(again, 60); };
    held = setTimeout(again, 400);
  });
  for (const over of ["pointerup", "pointercancel"]) document.addEventListener(over, release, true);
  window.addEventListener("blur", release);
  for (const kind of ["mousedown", "contextmenu"]) // (a browser that focuses by the mouse's events; a finger that rests on a key)
    document.addEventListener(kind, (e) => { if (e.target.closest?.(".slurp-keys")) e.preventDefault(); });

  // ---- Paste: the clipboard into the terminal; "ask": the browser does not let the page read it (its dialog takes the
  // focus; back() gives it to the terminal again if it had it: so the keyboard is there again); "nothing": no text is on it
  let had = 0;
  function back(id) {
    if (had === id) terminal(id)?.focus();
    had = 0;
  }
  async function paste(id, emit) {
    had = document.activeElement === terminal(id)?.textarea ? id : 0;
    let text = null; // (stays so: it could not be read)
    try { text = await navigator.clipboard.readText(); } catch (e) {}
    if (!put(id, text)) emit({result: text === null ? "ask" : "nothing"});
  }
  function put(id, text) {
    const t = terminal(id);
    if (!t || !text) return false;
    arm(id, false);
    settle(t);
    t.paste(text);
    spare(t.textarea);
    return true;
  }

  // ---- a finger scrolls: the lines above the screen; in a full-screen program it is the mouse wheel. What it does is
  // decided by how it begins: sideways, or past the end of the lines: it moves the page (or the terminal's frame)
  function finger(t, host) {
    let at = null;
    const wheel = () => t.buffer.active.type === "alternate" || t.modes.mouseTrackingMode !== "none";
    function pages(dx, dy) { // whether the browser scrolls
      if (Math.abs(dx) > Math.abs(dy)) return true;
      const b = t.buffer.active, up = dy > 0; // (the finger goes down: what is above)
      if (host.classList.contains("slurp-term-fixed") && (up ? host.scrollTop > 0 : host.scrollTop + host.clientHeight < host.scrollHeight - 1)) return true;
      if (document.body.classList.contains("slurp-keyboard") || wheel()) return false;
      return up ? b.viewportY === 0 : b.viewportY === b.baseY;
    }
    host.addEventListener("touchstart", (e) => {
      at = e.touches.length === 1 ? {x: e.touches[0].clientX, y: e.touches[0].clientY, rest: 0} : null;
    }, {passive: true});
    host.addEventListener("touchmove", (e) => {
      if (!at || e.touches.length !== 1) { at = null; return; }
      const {clientX: x, clientY: y} = e.touches[0];
      if (at.page === undefined && x === at.x && y === at.y) return; // (it did not move yet)
      if (at.page === undefined) at.page = pages(x - at.x, y - at.y);
      if (at.page) return;
      e.preventDefault();
      const screen = host.querySelector(".xterm-screen"), row = screen.clientHeight / t.rows;
      at.rest += at.y - y;
      at.y = y;
      const n = Math.trunc(at.rest / row);
      if (!n) return;
      at.rest -= n * row;
      if (!wheel()) { t.scrollLines(n); return; }
      for (let i = 0; i < Math.abs(n); i++)
        screen.dispatchEvent(new WheelEvent("wheel", {deltaMode: 1, deltaY: Math.sign(n), clientX: x, clientY: y, bubbles: true, cancelable: true}));
      past(t);
    }, {passive: false});
  }

  // ---- a terminal of the page: its font, the finger; one that keeps its size (.slurp-term-fixed) shows the line of its
  // cursor: from its start (what a login asks), and up to the cursor once what is typed there is shown
  function dress(c) {
    const t = c.terminal, host = c.$el;
    if (!t.slurpFont) {
      t.slurpFont = t.options.fontSize;
      if (ANDROID) {
        t.textarea.setAttribute("autocomplete", "off"); // (Chrome asks the keyboard for no suggestions then; a passphrase is typed here too)
        t.onKey(() => past(t)); // (xterm.js sends it)
        host.addEventListener("mousedown", () => { if (t.modes.mouseTrackingMode !== "none") past(t); });
      }
      finger(t, host);
      if (host.classList.contains("slurp-term-fixed")) {
        const line = () => t.buffer.active.baseY + t.buffer.active.cursorY;
        let shown = -1, typed = -1;
        const show = () => {
          if (line() !== shown) host.scrollLeft = 0;
          shown = line();
          cursor(t, host, typed === shown);
        };
        t.onData(() => { typed = line(); });
        t.onCursorMove(show);
        t.slurpSeen = new ResizeObserver(show);
        t.slurpSeen.observe(host);
      }
    }
    const font = NARROW.matches ? %(font)d : t.slurpFont;
    if (t.options.fontSize !== font && host.offsetWidth > 0) t.options.fontSize = font; // (xterm.js measures it now: not where it is hidden)
  }
  function cursor(t, host, column) {
    if (host.scrollHeight <= host.clientHeight + 1 && host.scrollWidth <= host.clientWidth + 1) return;
    const screen = host.querySelector(".xterm-screen"), b = t.buffer.active;
    const w = screen.clientWidth / t.cols, h = screen.clientHeight / t.rows;
    const x = (b.cursorX + 1) * w, y = (b.baseY - b.viewportY + b.cursorY) * h;
    if (y < host.scrollTop) host.scrollTop = y;
    else if (y + h > host.scrollTop + host.clientHeight) host.scrollTop = y + h - host.clientHeight;
    if (!column) return;
    if (x <= host.clientWidth) host.scrollLeft = 0;
    else if (x < host.scrollLeft || x > host.scrollLeft + host.clientWidth) host.scrollLeft = x - host.clientWidth / 2;
  }

  // ---- the keys to a terminal, once the page shows it (a few frames, until xterm.js is there); not by a finger: the
  // keyboard comes when one taps
  function focus(id) {
    if (FINGER.matches) return;
    let tries = 0;
    const go = () => {
      const t = terminal(id), host = document.getElementById("ng-" + id);
      if (t && host && host.offsetParent !== null) t.focus();
      else if (++tries < 60) requestAnimationFrame(go);
    };
    go();
  }

  // (nothing more is typed there: the keyboard goes, what it covers is needed now)
  function rest(id) { if (FINGER.matches) terminal(id)?.blur(); }

  // ---- a terminal in a dialog: as wide as its place, cols at most; where its place has a height of its own (on a phone;
  // over the keyboard) also as high, else rows. Its size, once its place has one (the same in two frames), then again
  // whenever that changes (the event "resize" says so)
  function fit(c, cols, rows) {
    dress(c);
    const size = c.fit_addon.proposeDimensions();
    if (!size || !(size.cols > 0)) return null;
    const high = NARROW.matches || getComputedStyle(c.$el.parentElement).position === "fixed";
    c.terminal.resize(Math.min(cols, size.cols), high ? Math.max(4, size.rows) : rows);
    return [c.terminal.cols, c.terminal.rows];
  }
  async function fitted(id, cols, rows) {
    for (let i = 0, was = ""; i < 100; i++) {
      const c = component(id), now = c ? c.$el.clientWidth + "x" + (NARROW.matches ? c.$el.clientHeight : "") : "";
      const size = c && c.$el.clientWidth > 0 && now === was ? fit(c, cols, rows) : null;
      if (size) {
        if (!c.terminal.slurpFit) {
          c.terminal.slurpFit = () => { if (c.$el.clientWidth > 0) fit(c, cols, rows); };
          c.terminal.slurpPlace = new ResizeObserver(() => requestAnimationFrame(c.terminal.slurpFit));
          c.terminal.slurpPlace.observe(c.$el);
        }
        return size;
      }
      was = now;
      await new Promise(requestAnimationFrame);
    }
    return null;
  }
  NARROW.addEventListener("change", () => {
    for (const host of document.querySelectorAll(HOSTS)) {
      const c = component(host.id.slice(3));
      if (c) { dress(c); c.terminal.slurpFit?.(); }
    }
  });

  // ---- the keyboard: what is seen of the page gets lower than it was at this width, while a field has the focus (without one
  // a page that gets lower is only lower: beside another app, in a smaller window). A phone turned while the keyboard is
  // there keeps it: how high the page is without is not known then, only that a keyboard leaves less than 65%% of a screen,
  // the browser's bars more. Closed by the phone's own key (Android), it leaves the focus where it was, and then any tap,
  // also one on a key of the bar, would open it again: the terminal gives the focus up a moment later (not at once: a
  // phone that is turned closes and opens it)
  const highest = {};
  let up = false, closed = 0;
  function look() {
    const seen = window.visualViewport;
    if (!FINGER.matches || Math.abs(seen.scale - 1) > .01) return; // (zoomed in: a part of the page)
    const w = Math.round(seen.width), h = seen.height;
    const s = [screen.width, screen.height], side = Math.abs(w - s[0]) < Math.abs(w - s[1]) ? s[1] : s[0]; // (iOS: as held upright)
    const typing = document.activeElement?.matches("input, textarea, [contenteditable]");
    const known = !typing || w in highest || !up || h >= .65 * side;
    if (known) highest[w] = typing ? Math.max(highest[w] ?? 0, h) : h;
    const was = up;
    up = !known || highest[w] - h > %(keyboard)d;
    if (up) { clearTimeout(closed); closed = 0; }
    else if (was) closed = setTimeout(() => { if (document.activeElement?.closest(HOSTS)) document.activeElement.blur(); }, 1000);
    document.documentElement.style.setProperty("--slurp-vh", h + "px");
    document.documentElement.style.setProperty("--slurp-top", seen.offsetTop + "px");
    document.body.classList.toggle("slurp-keyboard", up);
  }
  if (window.visualViewport) {
    for (const kind of ["resize", "scroll"]) window.visualViewport.addEventListener(kind, () => { if (document.body) look(); });
    document.addEventListener("focusout", () => setTimeout(look, 500)); // (the keyboard is gone then)
    document.addEventListener("DOMContentLoaded", look);
  }

  return {typed, paste, put, back, dress, focus, rest, fitted};
})();
</script>""" % {"narrow": NARROW, "font": FONT, "keyboard": KEYBOARD}


def terminal(options, on_data, copy=None, **k):
  """A terminal of the page with the bar of keys under it -> the ui.xterm (options, k: its own). on_data(e): what is typed
  in it. copy: (the script of its Copy, handler): the script, a click's handler, with ID for the terminal's, emits what
  became of it, for handler(result); None: no Copy"""
  from nicegui import ui
  from nicegui.events import XtermDataEventArguments, handle_event
  with ui.element("div").classes("slurp-term"):
    term = ui.xterm(options, **k)
    # (as on_data of ui.xterm, but through the browser's Ctrl)
    term.on("data", lambda e: handle_event(on_data, XtermDataEventArguments(sender=term, client=term.client, data=e.args)),
            js_handler=f"(d) => {{ if (d) emit(window.slurpKeys.typed({term.id}, d)); }}")
    script, copied = copy or ("null", None)
    async def clicked(e):
      result = e.args[0] if isinstance(e.args, list) and len(e.args) == 1 else e.args
      if isinstance(result, dict) and result.get("result") == "ask":
        paste_dialog(term)
      elif isinstance(result, dict) and result.get("result") == "nothing":
        toast("there is no text on the clipboard", type="warning")
      elif isinstance(result, dict) and copied is not None:
        copied(result)
    ui.html(bar(copy is not None), sanitize=False).classes("slurp-keys").props(f'data-term="{term.id}" data-testid="keys"') \
      .on("click", clicked, js_handler="""(e) => {
        const key = e.target.closest("[data-key]")?.dataset.key;
        if (key === "paste") window.slurpKeys.paste(ID, emit);
        if (key === "copy") (COPY)(e);
      }""".replace("COPY", script).replace("ID", str(term.id)))
  return term

def bar(copy):
  """The keys (fixed HTML: they are the browser's alone)"""
  return "".join(f'<button type="button" tabindex="-1" data-key="{key}"' + (f' aria-label="{name}"' if name else "")
                 + (' aria-pressed="false"' if key == "ctrl" else "") + f">{text}</button>" for key, text, name in KEYS if copy or key != "copy")

def focus(term):
  """The keys go to the terminal at once, once the page shows it; on a touch screen only by a tap"""
  term.client.run_javascript(f"window.slurpKeys.focus({term.id})")

def rest(term):
  """What ran in the terminal ended: on a touch screen the keyboard goes (the buttons are under it)"""
  term.client.run_javascript(f"window.slurpKeys.rest({term.id})")

async def fitted(term, cols, rows):
  """The size of a terminal in its place (at most cols columns; rows, on a phone what its place has), once the page shows
  it -> (columns, rows); no answer in time: as asked for. It follows its place from then on (its event "resize")"""
  from ..shells import Pty
  try:
    size = await term.client.run_javascript(f"return window.slurpKeys.fitted({term.id}, {cols}, {rows})", timeout=SIZE_WAIT)
  except Exception: # (TimeoutError; its page went)
    size = None
  return (Pty.bounded(*size) if isinstance(size, list) and len(size) == 2 else None) or (cols, rows)

def paste_dialog(term):
  """Paste where the browser does not let the page read the clipboard: a field to paste into. What is in it goes to the
  terminal in the browser alone (it may be a password): the server hears only that it was done"""
  from nicegui import ui
  from . import theme
  from .job_actions import asking
  # (allow-focus-outside: the terminal gets the focus back while the dialog is still there: within the tap, else an iPhone
  # opens no keyboard)
  with asking().props("allow-focus-outside") as dialog, ui.card().classes("gap-2").style("width: min(560px, 96vw)").props('data-testid="paste"'):
    ui.label("Paste into the terminal").classes("text-weight-bold")
    ui.label("your browser did not let slurp read the clipboard: paste it here").classes("text-grey-7")
    field = ui.element("textarea").props(f'rows=4 autocomplete=off aria-label="Paste into the terminal" {theme.LITERAL}') \
      .classes("w-full q-pa-sm rounded-borders").style("font: 16px monospace; color: inherit; background: var(--s-code); border: 1px solid var(--s-line)")
    with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
      ui.button("Cancel").props("flat no-caps").on("click", dialog.close, js_handler=f"() => {{ window.slurpKeys.back({term.id}); emit(); }}")
      ui.button("Paste").props("no-caps").on("click", dialog.close, js_handler=f"""() => {{
        const field = document.getElementById("{field.html_id}");
        if (!window.slurpKeys.put({term.id}, field.value)) {{ field.focus(); return; }}
        field.value = "";
        window.slurpKeys.back({term.id});
        emit();
      }}""")
  dialog.on_value_change(lambda e: e.value or dialog.is_deleted or dialog.delete())
  dialog.open()
  return dialog
