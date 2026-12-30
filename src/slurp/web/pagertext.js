// The text of slurp's pager (web/pagertext.py, web/pager.py): read only, numbered from the first line shown (none:
// not known yet). Only the lines in sight are in the page (a window of a file is up to 4 MiB); the text comes in
// pieces by runMethod (load, append, prepend, dropTop, keepRows) as the server's copy changes, each numbered (gen);
// where one reads goes back as "view" (the rows in sight, at the top, at the end, with the number of the last piece it
// has), a click on a word as "word" (its line, as it is drawn, and the column).

const MAX_HEIGHT = 8000000; // px of the scrolled space at most (browsers cap an element's height): more lines are squeezed
const SELECTED = 2000; // rows at most that stay drawn because something is selected in them
const SLIP = 15; // px to the side from the lines' start, less than two letters: nobody meant them (near)
const SAFARI = navigator.vendor.startsWith("Apple");
const FINGER = window.matchMedia("(pointer: coarse)").matches; // (a phone, a tablet)
const MOUSE = window.matchMedia("(hover: hover)"); // (with one there is Shift too: it and a click select from where one clicked before)

function escape(text) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// (rows is in the flow, not positioned: in a drag past an edge a browser looks for the text next to the pointer, and leaves
// out what is positioned)
export default {
  template: `
    <div ref="box" class="slurp-pager" tabindex="0" @scroll="scrolled" @click="clicked" @keydown.end.exact.prevent="show('end')"
         style="overflow: auto; overflow-anchor: none; overscroll-behavior: contain; position: relative; font-family: monospace; font-size: 13px; outline: none">
      <div ref="space" style="position: relative; overflow: clip"><div ref="rows" style="width: max-content; min-width: 100%"></div></div>
    </div>`,
  props: {
    lineHeight: { type: Number, default: 18 },
  },
  mounted() {
    this.lines = [""];
    this.first = 1; // the number of the first line (null: not known yet)
    this.base = 1; // a line drawn is known by base + its row, by its number once there is one: so it keeps its element (put)
    this.gen = 0;
    this.mark = null; // {row, col, len}: a match (len 0: a line gone to)
    this.led = false; // one was brought to it, and has not scrolled since: it stays in sight (from)
    this.want = null; // where to scroll once the box has a size ("top", "end", {row, col, len})
    this.top = 0; // the row at the top of the box (with its fraction)
    this.end = false; // it is at its end, and stays there when its box gets another height (a text that fits its box: whether it was shown from its end)
    this.high = 0; // the box's height that top and end are of
    this.still = 0; // the scroll as it was set: another one is the user's
    this.across = 0; // (…sideways: the place…
    this.place = "start"; // …of the lines' start, of a "match", or one's "own": one has gone there to the side, far from the other two…
    this.back = "start"; // …from this one: there it is that place again)
    this.way = { x: 0, y: 0, aside: 0, along: 0, down: 0 }; // (where the text is, and how one has moved it to the side and up or down: went)
    this.old = null; // (the match's line, a progress bar, as it was before it began to be written anew: hold)
    this.widest = 0; // (the letters of the longest line…
    this.wide = 0; // …and the px of the widest one drawn: a letter may be wider than a column)
    this.sent = ""; // (what is in sight, as it was said last, or is in a moment: view, timer)
    this.observer = new ResizeObserver(() => { this.went(); this.settle(); });
    this.observer.observe(this.$refs.box);
    this.$emit("ready");
  },
  unmounted() {
    this.observer?.disconnect();
    clearTimeout(this.rest);
    clearTimeout(this.gone);
  },
  methods: {
    // ---- the text (each piece as the server's copy changes, in the same order)
    load(text, first, gen, where) {
      const box = this.$refs.box, left = box.scrollLeft, there = this.there(), { across, place } = this, elsewhere = where && where !== "keep";
      const keep = !elsewhere || (!where.len && (!there || place === "own"));
      this.lines = text.split("\n");
      this.first = first;
      this.base = first ?? 0;
      this.gen = gen;
      // (the line one was brought to stays in sight, also when a phone is turned later; not marked: it may be another one now)
      this.mark = where && typeof where === "object" ? where : !elsewhere && this.led && this.mark ? { row: this.mark.row, len: 0, unseen: true } : null;
      this.old = null;
      this.widest = this.wide = 0;
      this.end = this.mark ? false : null; // (null: kept where it was, as it comes out, settle)
      this.measure(this.lines);
      this.show(where || "keep");
      if (keep) {
        if (box.scrollLeft !== left) this.slide(left); // (sideways too: how wide its lines are is known once they are drawn. Else Safari would end a smooth scroll)
        [this.across, this.place] = [there ? box.scrollLeft : across, place];
        if (elsewhere || !(SAFARI && this.rest)) this.straight(elsewhere);
      }
    },
    append(text, gen, follow, anew) {
      // (follow: what was written to a followed file; the view at the end stays at the end. anew: the last line is written anew)
      this.look();
      this.gen = gen;
      this.end = follow && (this.end || (this.want === null && this.from(this.high) >= this.scrollRows(this.high) - 1)); // (as it was seen last: its box may be hidden now, or have another height)
      const parts = text.split("\n"), last = this.lines.length - 1, before = this.lines[last];
      parts[0] = this.lines[last] = (anew ? "" : before) + parts[0]; // (measured whole)
      for (let i = 1; i < parts.length; i++) this.lines.push(parts[i]);
      this.measure(parts);
      if (this.mark?.len && this.mark.row === last) this.hold(parts[0], before);
      this.show("keep");
    },
    hold(line, before) {
      // (a match in a progress bar: a program writes it in blocks, which end somewhere in the line. What is not written over yet is there still,
      // as in a terminal; for a while, as it may be gone)
      if (this.reaches(line)) this.old = null;
      else if (this.reaches(before)) {
        this.old = before;
        clearTimeout(this.gone);
        this.gone = setTimeout(() => { this.old = null; this.settle(); }, 2500);
      }
    },
    reaches(line) {
      // (as far as the match, and with more than blanks there; unless blanks were looked for)
      return line.length >= this.mark.col + this.mark.len && (this.mark.blank || line.slice(this.mark.col).trim() !== "");
    },
    text(row) {
      // (a line as it is drawn)
      const line = this.lines[row];
      return this.old && row === this.mark?.row && row === this.lines.length - 1 ? line + this.old.slice(line.length) : line;
    },
    prepend(text, first, gen) {
      // (the part before the text shown; the view stays on the same lines)
      this.look();
      this.gen = gen;
      const parts = text.split("\n");
      const added = parts.length - 1;
      parts[added] = this.lines[0] = parts[added] + this.lines[0];
      this.lines = parts.slice(0, added).concat(this.lines);
      this.base -= added;
      this.numbered(first);
      if (this.mark) this.mark.row += added;
      this.measure(parts);
      this.top += added;
      this.show("keep");
    },
    dropTop(rows, first, gen) {
      // (the first rows go; the view stays on the same lines)
      this.look();
      this.gen = gen;
      this.lines = this.lines.slice(rows);
      this.base += rows;
      this.numbered(first);
      if (this.mark) this.mark = this.mark.row >= rows ? { ...this.mark, row: this.mark.row - rows } : null;
      this.top = Math.max(0, this.top - rows);
      this.show("keep");
    },
    keepRows(rows, gen) {
      // (what follows the first rows goes: read again when needed)
      this.look();
      this.gen = gen;
      this.lines = this.lines.slice(0, rows);
      this.lines.push("");
      if (this.mark && this.mark.row > rows) this.mark = null;
      this.show("keep");
    },
    number(first) {
      this.look();
      this.numbered(first);
      this.show("keep");
    },
    numbered(first) {
      this.first = first;
      if (first === null) return;
      for (const e of this.$refs.rows.children) e.slurpKey += first - this.base;
      this.base = first;
    },
    show(where, gen = this.gen) {
      // where: "top", "end", "keep" (the same row at the top, or at the end still), {row, col, len} (that row centred, marked)
      this.gen = gen;
      if (where && typeof where === "object") this.mark = { ...where, blank: !this.lines[where.row]?.slice(where.col, where.col + where.len).trim() };
      if (where !== "keep") [this.want, this.end] = [where, where === "end"];
      this.settle();
    },
    // ---- drawing: the scroll maps to rows (squeezed when the lines would be too high for the browser)
    measure(lines) {
      for (const line of lines) {
        const n = line.length + 7 * (line.split("\t").length - 1);
        if (n > this.widest) this.widest = n;
      }
    },
    scrollRows(high = this.$refs.box.clientHeight) {
      // (the rows the scroll goes through: all but those in sight at the end)
      return Math.max(0, this.lines.length - high / this.lineHeight);
    },
    height() {
      return Math.min(this.lines.length * this.lineHeight, MAX_HEIGHT);
    },
    maxScroll() {
      // (of the space for the lines: the lines drawn, still where they were before a change, may reach past it)
      return Math.max(0, this.height() - this.$refs.box.clientHeight);
    },
    rowAt(scrollTop) {
      const max = this.maxScroll();
      return max > 0 ? (scrollTop / max) * this.scrollRows() : 0;
    },
    scrollTo(row) {
      const rows = this.scrollRows(), box = this.$refs.box;
      const y = rows > 0 ? (Math.min(Math.max(row, 0), rows) / rows) * this.maxScroll() : 0, was = box.scrollTop;
      if (Math.abs(was - y) >= 1) box.scrollTop = y; // (else a smooth scroll that is under way would end here)
      this.way.y += box.scrollTop - was; // (slurp moves it, not the user)
    },
    slide(x) {
      const box = this.$refs.box, was = box.scrollLeft;
      box.scrollLeft = x;
      this.way.x += box.scrollLeft - was;
    },
    size() {
      const box = this.$refs.box, x = box.scrollLeft, y = box.scrollTop;
      const digits = this.first === null ? 0 : String(this.first + this.lines.length).length;
      this.gutter = digits;
      this.$refs.space.style.height = `${this.height()}px`;
      this.$refs.space.style.width = `max(${this.widest + digits + 3}ch, ${this.wide}px)`;
      this.way.x += box.scrollLeft - x; // (the browser moves it, where the text is less wide now, or less long)
      this.way.y += box.scrollTop - y;
    },
    settle() {
      // (sizes, then the scroll asked for: once the box is shown, a hidden one has no height)
      const box = this.$refs.box, left = box.scrollLeft;
      this.size();
      const moved = box.scrollLeft !== left, there = this.there(); // (moved: by the browser, as the text is less wide now)
      if (this.first === 1) delete box.dataset.above;
      else box.dataset.above = "yes"; // (a finger that goes down at the top reads on there: it does not load the file anew, web/pull.py)
      const asked = this.want, want = asked ?? (this.end ? "end" : null);
      if (box.clientHeight > 0) {
        this.want = null;
        this.high = box.clientHeight;
        if (asked) this.led = typeof asked === "object";
        if (want === "top") this.top = 0;
        else if (want === "end") this.top = this.scrollRows();
        else if (want) this.top = this.middle(want.row, this.high);
        this.scrollTo(this.from(this.high));
        this.still = box.scrollTop;
        this.end ??= this.scrollRows() > 1 && this.top >= this.scrollRows() - 1;
      }
      this.draw();
      if (this.want) return;
      // (not a match that has gone up in a followed log, its line or the most of it: it may be drawn still, above the box)
      if (this.led && this.mark?.len && (asked || there) && !(this.end && this.mark.row + 0.5 <= this.top)) this.sideways(there, moved);
      else if (asked || !(SAFARI && this.rest)) this.straight(asked);
    },
    middle(row, high) {
      return Math.max(0, row - high / this.lineHeight / 2 + 0.5);
    },
    from(high) {
      // the row a box of this height is shown from: the top one; but what one was brought to is in the middle as long as it is
      // not in sight from there (there is less room, a phone's keyboard)
      const m = !this.end && this.led && this.mark;
      return m && (m.row < this.top || m.row + 1 > this.top + high / this.lineHeight) ? this.middle(m.row, high) : this.top;
    },
    sideways(there, moved) {
      // (a match beyond the box's edge, as lines are longer than a phone is wide: it is in the middle, or at the line's start if it is in sight
      // there. Again when a phone is turned, or the numbers come before the lines, until one scrolls sideways. In sight where one has scrolled
      // to: nothing moves)
      const box = this.$refs.box, left = box.scrollLeft, own = !moved && left >= SLIP && (this.place === "own" || !(there || this.near()));
      const mark = this.$refs.rows.querySelector("mark");
      if (mark && this.reaches(this.text(this.mark.row))) {
        const m = mark.getBoundingClientRect(), x = m.left - box.getBoundingClientRect().left - box.clientLeft; // (in the box)
        const from = mark.closest("[data-r]").querySelector(".n")?.offsetWidth ?? 0, to = box.clientWidth, start = x + left, out = x < from || x + m.width > to;
        if (start + m.width <= to && (out || !own)) this.slide(0);
        else if (out) this.slide(start - Math.max(from, (to - m.width) / 2));
      } else {
        this.straight(); // (a progress bar that is gone, or was not written to there for a while)
      }
      this.across = this.way.x = box.scrollLeft;
      this.way.aside = this.way.along = 0; // (what one had moved it by is in there: Next, while the text still glides)
      this.back = this.place = own && this.across === left ? "own" : this.across < SLIP ? "start" : "match";
    },
    there() {
      // whether it is sideways where a match was shown, not where one has scrolled to since. (That is less far right once the lines
      // are shorter or the box is wider: the browser has moved it)
      const box = this.$refs.box, x = box.scrollLeft, max = box.scrollWidth - box.clientWidth;
      if (box.clientWidth === 0 || Math.abs(x - Math.min(this.across, max)) > 1) return false;
      if (this.across > max) this.across = x; // (not one pixel after the other as a slow finger goes)
      return true;
    },
    near(place = this.place, across = Math.min(this.across, this.$refs.box.scrollWidth - this.$refs.box.clientWidth)) {
      // whether it is about there: what scrolls down seldom goes quite straight (two fingers on a touchpad), and one moves the text a bit to
      // read the rest of a match's long line
      const box = this.$refs.box, x = box.scrollLeft;
      return x < SLIP || Math.abs(x - across) < { start: SLIP, match: box.clientWidth / 2, own: 0 }[place];
    },
    straight(elsewhere) {
      // (back to where the lines start, once one leaves a match that was far right: they may all end before it, and nothing but
      // their numbers be in sight. Not from where one has moved the text to the side on purpose, unless nothing is there and one goes elsewhere or,
      // on a phone, has swiped there: once it rests)
      const box = this.$refs.box, swiped = FINGER && !this.rest && this.way.down > 0;
      if (!this.rest && box.clientHeight > 0) this.way.down = 0;
      if (!box.scrollLeft) return;
      this.there(); // (where the browser has moved it to)
      if (elsewhere ? this.near() || this.blank() : (this.near() || swiped) && this.blank()) {
        this.slide(0);
        [this.across, this.place] = [0, "start"];
      }
    },
    blank() {
      // (whether nothing but the numbers of the lines is in sight; a line at the box's edge counts from its half on. Not of a box that is hidden)
      const box = this.$refs.box, b = box.getBoundingClientRect(), top = b.top + box.clientTop;
      return box.clientHeight > 0 && ![...this.$refs.rows.children].some((e) => {
        const r = e.getBoundingClientRect(), middle = (r.top + r.bottom) / 2 - top, left = e.querySelector(".n")?.getBoundingClientRect().right ?? b.left;
        return middle > 0 && middle < box.clientHeight && e.querySelector(".t").getBoundingClientRect().right > left;
      });
    },
    look() {
      // where one has scrolled to. Not how the browser rounds, nor its own move: up to the end, when where one was is not there
      // any more (the box got higher: it may be lower again by now, a window that is dragged). One is there again once it is
      const box = this.$refs.box, y = box.scrollTop;
      const highest = box.clientHeight === this.high ? this.high : Math.max(box.clientHeight, window.screen.height);
      if (box.clientHeight === 0 || Math.abs(y - this.still) < 1 || (y < this.still && y >= this.height() - highest - 1)) return;
      this.still = y;
      this.led = false;
      this.top = this.rowAt(y);
      if (this.scrollRows() > 1) this.end = this.top >= this.scrollRows() - 1;
    },
    draw() {
      const box = this.$refs.box;
      const lh = this.lineHeight;
      if (box.clientHeight === 0) return; // (hidden: drawn once it is shown, settle)
      const at = this.rowAt(box.scrollTop);
      const selected = this.selected(); // (its lines stay drawn, those between too: to select, and copy, more than a screen)
      const from = Math.max(0, Math.min(Math.floor(at) - 20, selected[0]));
      const to = Math.min(this.lines.length, Math.max(Math.ceil(at + box.clientHeight / lh) + 20, selected[1] + 1));
      const made = [];
      for (let r = from; r < to; r++) {
        let text = this.text(r);
        const m = this.mark && this.mark.row === r && !this.mark.unseen ? this.mark : null;
        const ink = Math.max(text.trimEnd().length, m && this.reaches(text) ? m.col + m.len : 0), blanks = text.slice(ink);
        text = text.slice(0, ink); // (some programs fill each line with blanks: beyond its letters nothing is to be seen, blank)
        if (m && m.len > 0) {
          text = escape(text.slice(0, m.col)) + '<mark style="background: #ffd54f; color: #1d1d1f">' + escape(text.slice(m.col, m.col + m.len))
            + "</mark>" + escape(text.slice(m.col + m.len));
        } else {
          text = escape(text);
        }
        const end = blanks || (text ? "" : "<br>"); // (br: an empty line is one in what is copied, too)
        const n = this.first === null ? "" : `<span class="n" style="display: inline-block; position: sticky; left: 0; width: ${this.gutter + 1}ch; padding-right: 1ch; text-align: right; color: var(--s-muted, #9e9e9e); background: var(--slurp-pager-bg, #fff); -webkit-user-select: none; user-select: none">${this.first + r}</span>`;
        made.push([r, n, `<div style="height: ${lh}px; line-height: ${lh}px; white-space: pre; tab-size: 8${m && !m.len ? "; background: var(--s-warn-bg, #fff3c4)" : ""}"><span class="t">${text}</span>${end}</div>`]);
      }
      this.$refs.rows.style.transform = `translateY(${box.scrollTop - (at - from) * lh}px)`;
      this.put(made);
      if (this.$refs.rows.offsetWidth > this.$refs.space.offsetWidth) {
        this.wide = this.$refs.rows.offsetWidth;
        this.size();
      }
      this.report(at, Math.min(this.lines.length - 1, Math.floor(at + box.clientHeight / lh)));
    },
    put(made) {
      // (made: [[row, its number's html, its html], …]. A line that is the same as before stays the same element: what is
      // selected in it stays selected as one scrolls and as lines come, before it too, and as its number comes or gets wider)
      const rows = this.$refs.rows;
      const have = new Map([...rows.children].map((e) => [e.slurpKey, e]));
      let at = rows.firstChild;
      const drop = (until) => { while (at !== until) { const next = at.nextSibling; at.remove(); at = next; } };
      for (const [r, number, html] of made) {
        let e = have.get(this.base + r);
        if (e && e.slurpHtml === html) {
          drop(e);
          at = e.nextSibling;
        } else {
          const box = document.createElement("div");
          box.innerHTML = html;
          e = box.firstChild;
          e.slurpKey = this.base + r;
          e.slurpHtml = html;
          rows.insertBefore(e, at);
        }
        if ((e.slurpNumber ?? "") !== number) {
          e.querySelector(".n")?.remove();
          e.insertAdjacentHTML("afterbegin", number);
          e.slurpNumber = number;
        }
        e.dataset.r = r;
      }
      drop(null);
    },
    selected() {
      // -> the first and the last row with something selected, or the one clicked in (none: none; more than SELECTED rows: not
      // kept). An end that is not in a row (a drag past an edge, over what is beside the box): the first or the last one drawn
      const s = window.getSelection(), rows = this.$refs.rows, none = [Infinity, -1];
      if (!s || !s.rangeCount || (s.isCollapsed && !MOUSE.matches)) return none;
      const line = (node) => (rows.contains(node) ? (node.nodeType === 1 ? node : node.parentElement).closest("[data-r]") : null);
      const first = line(s.getRangeAt(0).startContainer), last = line(s.getRangeAt(s.rangeCount - 1).endContainer);
      if (!first && !last) return none;
      const a = (first || rows.firstChild).slurpKey - this.base, z = (last || rows.lastChild).slurpKey - this.base;
      return z < 0 || z - a > SELECTED || Math.min(Math.abs(a - this.top), Math.abs(z - this.top)) > SELECTED ? none : [a, z];
    },
    report(at, bottom) {
      // (each 150 ms while one scrolls, not only once it rests: what Next finds in a long swipe is searched from what is in sight. Not from
      // before the first line, where Safari's text is as it bounces at its top)
      const view = { gen: this.gen, top: Math.max(0, Math.floor(at)), bottom, at_top: at <= 1, at_end: at >= this.scrollRows() - 1 };
      const key = JSON.stringify(view);
      if (key === this.sent) return;
      [this.sent, this.view] = [key, view];
      this.timer ??= setTimeout(() => { this.timer = null; this.$emit("view", this.view); }, 150);
    },
    scrolled() {
      if (this.drawing) return;
      this.drawing = true;
      requestAnimationFrame(() => {
        this.drawing = false;
        this.look();
        const moved = this.went();
        if (this.$refs.box.clientHeight === this.high) this.draw();
        else this.settle();
        if (moved) { // (not by slurp: a log that is followed may never rest)
          clearTimeout(this.rest);
          this.rest = setTimeout(this.rests, 150);
        }
        if (!SAFARI) this.straight(); // (there only once it rests: a key's way, or a swipe's, would end with it)
      });
    },
    went(least = 24) {
      // -> whether one has moved the text since this was called last (slurp's own moves are in way already; in a box of another size the browser
      // has moved it). A finger that swipes up or down takes it to the side too, on an iPhone as far as it goes. That is no place one has
      // chosen: the match's goes along, or the lines' start. Where one moves it more to the side than up or down is one, a column of a table.
      // Each 24 px tell which it is, not each frame: no finger is quite steady
      if (!SAFARI && !FINGER) return false;
      const box = this.$refs.box, was = this.way;
      const way = (this.way = { ...was, x: box.scrollLeft, y: box.scrollTop, wide: box.clientWidth, high: box.clientHeight });
      if (way.wide !== was.wide || way.high !== was.high) return false;
      const inside = (x) => Math.max(0, Math.min(x, box.scrollWidth - box.clientWidth)); // (Safari's text goes beyond its edge as a finger pulls it, and back by itself)
      way.aside += inside(way.x) - inside(was.x);
      way.along += way.y - was.y;
      const down = Math.abs(way.along) - Math.abs(way.aside);
      if (Math.abs(way.along) + Math.abs(way.aside) >= least && way.high > 0) { // (hidden: nobody knows where it is)
        if (down > 0 && inside(way.x) - way.aside < SLIP) [this.across, this.place] = [inside(way.x), "start"];
        else if (down > 0) this.across += way.aside;
        else { // (one's own only as long as it is far from the last one: one reads on in a match's line, and comes back)
          if (this.place !== "own") this.back = this.place;
          this.place = this.near(this.back, this.across) ? this.back : "own";
        }
        way.down = Math.max(way.down, -96) + down; // (a flick to the side that the next swipe has stopped counts little)
        way.aside = way.along = 0;
      }
      return Math.abs(way.x - was.x) + Math.abs(way.y - was.y) >= 1; // (less: as the browser rounds)
    },
    rests() {
      this.rest = null;
      this.went(1);
      this.straight();
    },
    // ---- a click on a word (not one that selects: a double click, a drag)
    clicked(e) {
      if (e.detail > 1 || !window.getSelection().isCollapsed) return;
      const line = e.target.closest("[data-r]");
      const span = line && line.querySelector(".t");
      if (!span) return;
      let node, offset;
      if (document.caretPositionFromPoint) {
        const p = document.caretPositionFromPoint(e.clientX, e.clientY);
        if (p) [node, offset] = [p.offsetNode, p.offset];
      } else if (document.caretRangeFromPoint) {
        const r = document.caretRangeFromPoint(e.clientX, e.clientY);
        if (r) [node, offset] = [r.startContainer, r.startOffset];
      }
      if (!node || !span.contains(node)) return;
      let col = 0;
      const walk = document.createTreeWalker(span, NodeFilter.SHOW_TEXT);
      for (let t = walk.nextNode(); t; t = walk.nextNode()) {
        if (t === node) {
          col += offset;
          break;
        }
        col += t.textContent.length;
      }
      // (the text, not its row: slurp may have put lines before it that are on their way here)
      const from = Math.max(0, col - 5000); // (a line may have megabytes. An emoji that is cut in two cannot be sent)
      const text = span.textContent.slice(from, col + 5000).replace(/^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/g, " ");
      this.$emit("word", { line: text, col: col - from });
    },
  },
};
