"""The page on a phone: the same page, laid out for a narrow screen by its stylesheet alone (the server does not ask
what the browser is). NARROW is the one condition for it, in the stylesheet and in the scripts: a phone held upright, or
sideways (844x390, 932x430: wider than 700px, so low and without a mouse); a narrow window of a desktop browser too.

What the views do for it: they give their parts classes. slurp-wide / slurp-narrow: one of two twins of a control, shown
when wide or on a phone (each with a data-testid of its own; the twin comes after the wide one, or is an entry of a
menu). slurp-pre: text that keeps its spaces, wrapped on a phone. slurp-wrap: a row that does not wrap when wide. The
classes of tables, dialogs, views and terminals: at their part of the stylesheet below. FINGER is a phone with a finger on
it: there a view is pulled down to load it again (web/pull.py), and its Reload button is not seen. slurp-finger /
slurp-no-finger: words, or an entry of a menu, for there only, for elsewhere only.

CSS comes after every other rule of the page (theme.head()): it must win over them. Quasar's rules are in cascade
layers: theme.py says how to win over its !important ones (LAYERED); display: none of its class "hidden" (visible =
False) is one of them, so no rule here shows what a view hides."""

NARROW = "(max-width: 700px), (max-height: 500px) and (max-width: 950px) and (hover: none)"
FINGER = ", ".join(f"{part} and (pointer: coarse)" for part in NARROW.split(", ")) # (not a computer's narrow window)
WIDE, NO_FINGER = ("not (" + " or ".join(f"({part})" for part in which.split(", ")) + ")" for which in (NARROW, FINGER))

# the page, its header, the rows of tabs, what is said
FRAME = """
/* nothing makes the page wider than the screen: rows wrap, tables scroll in their own frame */
.nicegui-content :is(.nicegui-row, .nicegui-column, .nicegui-grid) { min-width: 0; max-width: 100%; }
.nicegui-content { overflow-wrap: anywhere; padding: 8px 10px; }
.nicegui-content .q-table__container { min-width: 0; max-width: 100%; }
.q-table, .q-tab, .q-btn { overflow-wrap: normal; }
@media (hover: none), (pointer: coarse) { html, body { overscroll-behavior-y: none; } } /* (a finger pulling down at the top would load the whole page
   anew: slurp loads the view, web/pull.py. Not in a desktop's narrow window: WebKit on Linux does not scroll such a page by the wheel at all) */
/* the grids of labels and values in one column, a label over its value */
.nicegui-grid { grid-template-columns: minmax(0, 1fr) !important; }
.nicegui-grid > .text-weight-bold { margin-top: 6px; }
.slurp-pre { white-space: pre-wrap; }
/* a path in one line that is too long for it: its end after a …, many begin alike (a subtab's; in the list of transfers). A line from right to left is cut
   at its left; the path in it, between U+2066 and U+2069, is one from left to right: no slash moves */
:is(.slurp-end, .slurp-row-line > .text-cyan-8) { min-width: 0; direction: rtl; text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
:is(.slurp-end, .slurp-row-line > .text-cyan-8)::before { content: "\\2066"; }
:is(.slurp-end, .slurp-row-line > .text-cyan-8)::after { content: "\\2069"; }
.slurp-wrap { flex-wrap: wrap !important; }

/* the header: ☰, the connection, the time a web link has left, the links; under them the tabs and +; the login's status
   page under these. The rest of it is in ☰ */
.slurp-header { display: grid !important; grid-template-columns: auto minmax(min(144px, 40vw), 1fr) auto auto 40px; gap: 2px 6px !important;
  padding: 4px 8px !important; } /* (144px: the connection's "no answer for 34 s"; the words of the links give way to it) */
.slurp-header > * { display: none; }
.slurp-header > [data-testid="menu"] { display: inline-flex; grid-area: 1 / 1; min-width: 40px; min-height: 40px; }
.slurp-header > .slurp-pill { display: flex; grid-area: 1 / 2; justify-self: start; min-width: 0; max-width: 100%; min-height: 32px; position: relative; }
/* (whose connection it is, and how it is, each a line that ends in … by itself: the whole in one line was cut before "connection lost") */
.slurp-header > .slurp-pill > [data-testid="connection"] { flex: 1 1 auto; min-width: 0; line-height: 15px; white-space: pre;
  overflow: hidden; text-overflow: ellipsis; }
.slurp-header > .slurp-pill > .slurp-dot:not(.none) + .slurp-dotted { text-indent: -.25em; } /* (the space after the ● that is not shown) */
.slurp-header > .slurp-pill > [data-testid="connection"]::after { content: ""; position: absolute; inset: 0; } /* (a tap anywhere on it is one on its words) */
.slurp-header > [data-testid="web-timer"] { display: inline-flex; grid-area: 1 / 3; min-height: 40px; white-space: nowrap; }
.slurp-header > [data-testid="links"] { display: inline-flex; grid-area: 1 / 4 / 2 / 6; min-width: 40px; max-width: 34vw; min-height: 40px; }
.slurp-header > [data-testid="links"] .q-btn__content { flex-wrap: nowrap; min-width: 0; }
.slurp-header > [data-testid="links"] .block { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 374px) { .slurp-header > [data-testid="links"] .q-icon { display: none; } } /* (its words say it) */
.slurp-header > .slurp-nav { display: flex; grid-area: 2 / 1 / 3 / 5; min-width: 0; margin: 0; }
.slurp-header > [data-testid="tab-add"] { display: inline-flex; grid-area: 2 / 5; min-width: 40px; min-height: 40px; }
.slurp-header > .slurp-status { display: block; grid-row: 3; grid-column: 1 / -1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.q-menu[data-testid="menu-list"] { max-height: calc(100dvh - 60px) !important; }

/* the rows of tabs: high enough for a finger; ✕ only in the chosen tab, away from its name (a finger near it: tabmove.py) */
.slurp-nav .q-tab { min-height: 40px; }
.slurp-subnav .q-tab { min-height: 44px; }
:is(.slurp-nav, .slurp-subnav) .q-tab .q-btn { display: none; }
:is(.slurp-nav, .slurp-subnav) .q-tab--active .q-btn { display: inline-flex; min-width: 32px; min-height: 32px; margin-left: 20px; opacity: 1; }
/* (the line under the chosen subtab is there at once: Quasar slides it over from the one before, and from one that was the last and is closed it kept
   the row as wide as it was for a third of a second: only then the next ✕ came to its place, away from under the finger) */
.slurp-subnav .q-tab__indicator { transform: none !important; }
.slurp-subnav .q-tab__label { max-width: 45vw; overflow: hidden; text-overflow: ellipsis; }
.slurp-end:empty, .q-tab:has(> .q-tab__content > .slurp-end:not(:empty)) .q-tab__label:not(.slurp-end) { display: none; }
.nicegui-row.slurp-subnav > .q-tabs { flex: 1 1 0; min-width: 0; }
.nicegui-row.slurp-subnav > .q-space { display: none; }
.nicegui-row.slurp-subnav > .slurp-narrow { min-width: 40px; min-height: 40px; }
/* (a desktop browser's narrow window: Quasar's arrows lie over a name or a ✕; the row scrolls by the wheel too) */
:is(.slurp-nav, .slurp-subnav) .q-tabs__arrow, :is(.slurp-nav, .slurp-subnav).q-tabs > .q-tabs__arrow { display: none; }

/* buttons and fields for a finger; 16px in a field (iOS zooms into a smaller one), in an editor while it takes text */
.nicegui-content .q-btn--dense, .q-dialog .q-btn--dense { min-width: 36px; min-height: 36px; }
.q-field__native, .q-field__input, .cm-editor:has(.cm-content[contenteditable="true"]) { font-size: 16px !important; }

[data-testid="overview"] { width: 100% !important; }
[data-testid="overview"] .q-btn { min-height: 40px; }
.nicegui-column:has(> [data-testid="overview"]) { padding: 0 !important; }
.nicegui-markdown :is(pre, table) { display: block; max-width: 100%; overflow-x: auto; }

/* what slurp says: at the top, one under another, clear of the dialogs' buttons; a tap takes it away (theme.py: TOAST_JS),
   but over an open dialog it goes through: to the dialog's "?"; and so does one in the moment it comes: the finger was on
   its way to what is under it */
.q-notifications { position: fixed; top: var(--slurp-top, 0px); left: 0; right: 0; display: flex; flex-direction: column; z-index: 9500; pointer-events: none; }
.q-notification.slurp-toast { pointer-events: auto; animation: slurp-said .5s step-end; }
@keyframes slurp-said { from { pointer-events: none; } }
.q-document--prevent-scroll .q-notification.slurp-toast { pointer-events: none; }
/* (one that goes stays where it is until it is gone: the second tap of two is on it too. Those under it move up, and take a tap
   where they were. In each of the lists: what was said on a phone held sideways, a wide page then, is in another) */
.q-notifications__list { display: block !important; }
.q-notification.slurp-toast { display: flex; width: fit-content; margin-left: auto; }
.q-notification[class*="-leave-active"] { right: 10px; bottom: auto; transition-duration: .5s; }
.q-notification[class*="-leave-to"] { transform: none; }
.q-notification[class*="-move"]::after { content: ""; position: absolute; inset: 100% 0 auto; height: 120px; }
.q-notification.slurp-toast .q-notification__message { max-height: 30dvh; overflow: hidden; }
#slurp-down { top: 9px; bottom: auto; } /* (slurp not reachable: over the header, which says it is) */
#slurp-ended button, #slurp-gone button { min-height: 44px; } /* ("Session ended.": Restart; slurp not reachable: Reload, Copy) */
#slurp-gone { padding: 16px; }
#slurp-gone textarea { font-size: 16px; }
"""

# the terminals (web/termkeys.py: their frame, the bar of keys, how they are over the keyboard)
TERMINALS = """
/* a shell: from edge to edge, as high as what is over it and its keys leave (--slurp-term-top: web/shells.py). svh: the
   browser's bars slide away and back, which is no new size for a shell */
.nicegui-content .slurp-term:has(> .slurp-shell) { width: calc(100% + 20px); margin: 0 -10px; }
.slurp-shell { height: max(200px, calc(100svh - var(--slurp-term-top, 11rem) - var(--slurp-keys, 0px) - 12px)); }
/* one that keeps its size (a tab's login): in a frame that scrolls, which has room on the screen with its keys; as wide as
   its card, which in a dialog is none of its own */
.slurp-term-fixed { max-width: 100%; max-height: calc(100svh - var(--slurp-keys, 0px) - 60px); overflow: auto; }
.slurp-term-fixed > .xterm { width: max-content; }
.slurp-login { padding: 6px 0 0; gap: 6px; }
.slurp-login > :not(.slurp-term) { padding-left: 10px; padding-right: 10px; }
.slurp-login > .row > .q-btn { flex-shrink: 0; }
.q-dialog .q-card .slurp-login { padding: 0; border: 0; box-shadow: none; }
.q-dialog .slurp-login > :not(.slurp-term) { padding-left: 0; padding-right: 0; }
/* one in a dialog (the SSH check, a transfer's login): the screen is theirs, the terminal has what the rest leaves */
.q-dialog__inner--minimized:has(> .q-card > .slurp-term) { padding: 0; }
.q-dialog .q-dialog__inner--minimized > .q-card:has(> .slurp-term) { width: 100% !important; max-width: 100% !important; flex-wrap: nowrap;
  height: var(--q-dialog-viewport-height, 100dvh) !important; max-height: none !important; border-radius: 0; overflow-x: hidden; }
.q-dialog__inner > .q-card > .slurp-term { flex: 1 1 0; min-height: 200px; width: 100vw; max-width: none; margin: 0 calc(50% - 50vw); }
.q-dialog__inner > .q-card > .slurp-term > :first-child { flex: 1 1 0; min-height: 0; }
"""

# (over Quasar's !important rules: in the layer "theme")
FRAME_LAYERED = """
.q-notifications__list { position: relative !important; top: auto !important; bottom: auto !important; align-items: stretch !important; margin: 0; }
.q-notification.slurp-toast { max-width: calc(100vw - 20px) !important; }
"""

# the dialogs
DIALOGS = """
/* a dialog whose buttons are in a row of their own (slurp-dialog-buttons), or that has its ✕ in its first row
   (slurp-dialog-top), is a sheet: from the bottom edge, as wide as the screen, as high as what is in it. Its buttons are
   always in view, what does not fit scrolls under them. The one part of it that scrolls when it has one
   (slurp-dialog-body): then its title and what is said over its buttons stay in view too; slurp-dialog-fill: that part
   takes all the room there is (a list of files, a window's text): the sheet fills the screen. The height is what the
   browser's bars and the keyboard leave (Quasar says it while an iPhone's keyboard shows) */
.q-dialog__inner--minimized:has(> .q-card > :is(.slurp-dialog-buttons, .slurp-dialog-top)) { padding: 0; align-items: flex-end; }
.q-dialog__inner--minimized > .q-card:has(> :is(.slurp-dialog-buttons, .slurp-dialog-top)) { width: 100% !important; min-width: 0;
  max-width: 100% !important; height: auto !important; max-height: var(--q-dialog-viewport-height, 100dvh) !important; flex-wrap: nowrap; gap: 8px;
  overflow: hidden auto; overflow-wrap: anywhere; border-width: 1px 0 0; border-radius: 12px 12px 0 0; padding: 14px 12px 0; }
.q-dialog__inner--minimized > .q-card:has(> .slurp-dialog-fill) { height: var(--q-dialog-viewport-height, 100dvh) !important; border-radius: 0; }
.q-card:has(> .slurp-dialog-top) { padding-bottom: 12px; }
.q-card:has(> :is(.slurp-dialog-buttons, .slurp-dialog-top)) > * { flex-shrink: 0; max-width: 100%; }
.q-dialog :is(.nicegui-row, .nicegui-column, .nicegui-grid, .q-table__container) { min-width: 0; max-width: 100%; }
.q-card > .slurp-dialog-body { flex: 0 1 auto !important; min-height: 0 !important; height: auto !important; max-height: none !important; overflow: auto;
  flex-wrap: nowrap; overscroll-behavior: contain; }
@media (max-height: 649px) { .q-card > .slurp-dialog-body { min-height: 8rem !important; overscroll-behavior-y: auto; } } /* (on a low screen the
   whole sheet scrolls before this is a strip, also from a finger on it, at its end; a higher one has the room, and no empty one under a list of one
   entry; not always over a table: its header and a row or two are seen on every screen) */
.q-card > .q-table__container.slurp-dialog-body:not(.slurp-dialog-fill) { flex-shrink: 0 !important; min-height: 0 !important; overscroll-behavior-y: auto; }
.q-card > .q-table__container.slurp-dialog-body:not(.slurp-dialog-fill):has(tbody > tr:nth-child(2)) { flex-shrink: 1 !important; min-height: 8rem !important; }
.q-dialog__inner--keyboard > .q-card > .slurp-dialog-body { overscroll-behavior-y: auto; } /* (an iPhone's keyboard does not make the screen lower) */
.q-card > .slurp-dialog-fill { flex: 1 1 0 !important; min-height: 9rem !important; }
.q-card > .slurp-contents.slurp-dialog-body { display: flex; flex-direction: column; gap: inherit; width: 100%; } /* (job_actions.middle()) */
.q-card > .slurp-dialog-body > * { flex-shrink: 0; }
.q-card > .q-scrollarea.slurp-dialog-body { overflow: clip; }
.q-card .q-scrollarea__content { padding: 4px 8px 8px 2px; }
.q-card > .q-table__container.slurp-dialog-body { overflow: hidden; }
.q-card > .slurp-dialog-body > .q-table__middle { flex: 0 1 auto; min-height: 0; height: auto !important; max-height: none !important; }
/* its last row: the buttons; a question's No and Cancel at the left; of a window with many (slurp-last: its Close) those
   that act side by side; what is ticked there in a row of its own */
.q-card > .slurp-dialog-buttons { position: sticky; bottom: 0; z-index: 2; background: var(--s-panel); margin: auto -12px 0; width: calc(100% + 24px);
  max-width: none; padding: 8px 12px; border-top: 1px solid var(--s-line); gap: 4px 6px; }
.q-card > .slurp-dialog-buttons .q-btn { min-height: 40px; max-width: 100%; overflow-wrap: anywhere; }
.slurp-dialog-buttons:has(> .slurp-last) { justify-content: flex-start; }
.slurp-dialog-buttons:has(> .slurp-last) > .q-space { display: none; }
.slurp-dialog-buttons > .slurp-last { margin-left: auto; }
.slurp-dialog-buttons > .q-checkbox { order: -1; width: 100%; }
/* what is said over them: a long error scrolls; under a list what is in it (its place in the list stays the same) */
.q-card > [data-testid$="-result"] { max-height: 22dvh; overflow: auto; }
.q-card > [data-testid$="-status"] { max-height: 4.6em; overflow: auto; }
.q-card > .slurp-dialog-note { height: max(5em, 16dvh) !important; overflow: auto !important; }
/* its ? in the corner: room beside its title */
.q-card > .q-btn[data-testid^="help-"] { min-width: 36px; min-height: 36px; }
.q-card:has(> .q-btn[data-testid^="help-"]) > :is(.text-weight-bold, .font-bold, [data-testid$="-title"]):first-of-type,
.q-dialog [data-testid="drive-title"] { padding-right: 36px; }
/* the lists of files: Up, the path, Reload in one row (slurp-icon: of a button its icon alone; its word is its aria-label
   too); the marks a finger's size: beside one a tap opens the folder, and the marks are gone */
.q-dialog .slurp-icon .q-icon { margin: 0; }
.q-dialog tbody:not(.q-virtual-scroll__padding) .q-table--col-auto-width { width: 48px; min-width: 48px; padding: 0; }
.q-dialog .q-table--col-auto-width > :is(.q-checkbox, .q-radio) { width: 100%; min-height: 36px; justify-content: center; }
/* a field and its button in one row: the field gives way, not the button's words (NiceGUI's .col-grow never shrinks) */
.q-dialog .no-wrap:not(.slurp-wrap) > .col-grow { flex: 1 1 0; min-width: 0; }
.q-dialog .no-wrap > .q-btn { flex-shrink: 0; }
/* what one chooses from, for a finger; a table of a text scrolls in its frame: its words stay whole */
.q-dialog :is(.q-radio, .q-checkbox, .q-toggle) { min-height: 36px; }
.q-dialog .nicegui-code-copy { min-width: 36px; min-height: 36px; }
.q-dialog .nicegui-markdown table { overflow-wrap: break-word; }
.q-dialog .q-item { min-height: 40px; }
/* the setup of the helper: each system's text scrolls in its panel, its buttons are under it */
.q-dialog .slurp-dialog-panel { height: max(12rem, calc(100dvh - 300px)) !important; }
"""

# (Quasar's class "block" is display: block !important)
DIALOGS_LAYERED = """
.q-dialog .slurp-icon .block { display: none !important; }
"""

# the tables. slurp-rows: a table whose rows are two lines (its columns' classes: row_classes). A row is a box that wraps:
# its marks' column at the left over its height, then the title and the state, under them the rest, what is empty left
# out. The header stays, one row of words that a finger swipes: a tap on one sorts. (:where(): it counts for nothing, so
# a rule of one class of a cell wins over the general one)
TABLES = """
.slurp-rows .q-table__middle { max-height: calc(100dvh - 100px) !important; overflow-x: hidden; }
.slurp-rows :is(.q-table, thead, tbody) { display: block; width: 100%; }
.slurp-rows .q-virtual-scroll__padding :is(tr, td) { display: block; }
.slurp-rows thead tr:not(.q-table__progress) { display: flex; height: 40px; overflow-x: auto; scrollbar-width: none; border-bottom: 1px solid var(--s-line); }
.slurp-rows thead tr:not(.q-table__progress) > th { flex: none; display: flex; align-items: center; height: 40px; border: 0; }
.slurp-rows thead tr:not(.q-table__progress) > th.slurp-row-more { display: none; }
.slurp-rows thead tr:not(.q-table__progress) > th:is(.q-table--col-auto-width, .slurp-row-mark) { width: 46px; justify-content: center; padding: 0; }
.slurp-rows thead tr.q-table__progress, .slurp-rows thead tr.q-table__progress > th { display: block; height: 0; min-height: 0; padding: 0; }
.slurp-rows :where(tbody:not(.q-virtual-scroll__padding)) > tr { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 8px; position: relative;
  height: auto; min-height: 44px; padding: 8px 10px; border-bottom: 1px solid var(--s-line); }
.slurp-rows :where(tbody:not(.q-virtual-scroll__padding)) > tr::after { content: ""; order: 3; flex: 0 0 100%; height: 0; } /* (here the first line ends) */
.slurp-rows :where(tbody:not(.q-virtual-scroll__padding) > tr) > td { display: block; order: 4; height: auto; padding: 0; border: 0; min-width: 0; max-width: 100%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.slurp-rows :where(tbody:not(.q-virtual-scroll__padding)) > tr > td:is(:empty, .slurp-row-more) { display: none; } /* (not the empty cell that holds the place of the rows not drawn) */
.slurp-rows .slurp-row-title { order: 1; flex: 1 1 0; font-size: 14px; font-weight: 600; }
.slurp-rows .slurp-row-state { order: 2; max-width: 62%; white-space: normal; text-align: right; }
.slurp-rows .slurp-row-state .slurp-badge { display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; vertical-align: bottom; }
.slurp-rows .slurp-row-state .slurp-badge .q-icon { margin-right: 4px; vertical-align: -3px; }
.slurp-rows .slurp-row-state .slurp-badge + .slurp-badge { margin-left: 4px; }
.slurp-rows .slurp-row-act { order: 5; margin-left: auto; overflow: visible; }
.slurp-rows .slurp-row-line { flex: 1 0 100%; display: flex; align-items: baseline; white-space: pre; }
.slurp-rows tbody > tr > td.slurp-row-wrap { white-space: pre-wrap; overflow-wrap: anywhere; }
.slurp-rows .slurp-row-last { order: 6; flex: 1 0 100%; }
.slurp-rows tbody > tr > td.slurp-row-kept { display: block; min-height: 20px; } /* (what it sorts by comes later: its line is there already) */
/* (what gives way: it takes what the others of its line leave, at most its own width, so it pushes nothing to a third
   line; of a path the end stays longest; of a time and its limit the time) */
.slurp-rows .slurp-row-soft { display: flex; flex: 100 1 0; min-width: 40px; max-width: max-content; }
.slurp-rows .slurp-row-tail { flex: 200 1 0; min-width: 84px; max-width: max-content; }
.slurp-rows .slurp-row-soft > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.slurp-rows .slurp-row-soft > span:not(:last-child) { flex-shrink: 1000; }
.slurp-rows .slurp-row-soft.slurp-row-first { flex-grow: 9999; }
.slurp-rows td:has(> .q-linear-progress) { flex: 1 1 28px; max-width: 64px; } /* (a bar: what the texts leave) */
.slurp-rows td > .q-linear-progress { width: 100% !important; }
/* (a value that says little by itself: its column's header before it) */
.slurp-rows td.slurp-row-label::before { content: var(--label) " "; position: static; background: none; color: var(--s-muted); font-size: 11.5px; }
/* (a title that is a link, where a tap beside it chooses the row: it reaches up to the row's edge, not down: a touch
   screen gives a tap up to 10px beside a link to the link, so the line under it would be the link's too) */
.slurp-rows tbody > tr > td.slurp-row-title:has(> [role="link"]) { padding: 10px 0 2px; margin: -10px 0 -2px; }
.slurp-rows .slurp-row-title > [role="link"] { padding: 10px 0 2px; }
/* the marks' column: a finger's size, over the row's height */
.slurp-rows tbody > tr:has(> :is(.q-table--col-auto-width, .slurp-row-mark)) { padding-left: 46px; }
.slurp-rows tbody > tr > td:is(.q-table--col-auto-width:first-child, .slurp-row-mark) { display: flex; align-items: center; justify-content: center; position: absolute; inset: 0 auto 0 0; width: 44px; }
.slurp-rows tbody > tr > td.q-table--col-auto-width > :is(.q-checkbox, .q-radio) { width: 100%; height: 100%; justify-content: center; }
.slurp-rows .slurp-mark { box-sizing: border-box; width: 20px; height: 20px; border: 2px solid; border-radius: 3px; }
.slurp-rows span.slurp-mark { color: var(--s-muted); }
/* the row under a finger, the marked ones: the whole row (Quasar draws them cell by cell) */
.slurp-rows tbody > tr > td:not(.slurp-row-label)::before, .slurp-rows tbody > tr > td::after { content: none; }
.slurp-rows tbody > tr:is(.selected, :has(> .bg-blue-1)) { background: var(--s-info-bg); }
.slurp-rows tbody > tr.cursor-pointer:active { background: var(--s-code); }
.slurp-rows tbody tr:hover > td { background: transparent; }

/* the job list: ▸ of an array for a finger; over the list the filter, the rest of what says which jobs are listed is folded */
.slurp-rows td:has(.slurp-toggle) { overflow: visible; }
.slurp-rows .slurp-toggle { display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 36px; margin: -8px 0 -8px -12px; padding: 0; font-size: 16px;
  position: relative; z-index: 1; }
.slurp-controls > .q-space { display: none; }
.slurp-controls > .slurp-filter { order: 2; flex: 1 1 calc(100% - 56px); width: auto; }
.slurp-controls > .slurp-narrow { order: 2; width: 40px; height: 40px; }
.slurp-controls > .slurp-fold { order: 3; }
.slurp-controls:not(.slurp-open) > .slurp-fold:not(.q-chip--selected) { display: none; }
.slurp-controls > [data-testid^="help-"] { margin-left: auto; }
.slurp-controls > .slurp-loads { order: 0; flex: 1 1 0; min-width: 0; width: auto; height: auto; font-size: 12.5px; line-height: 17px;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.slurp-controls > .slurp-loads:empty, .slurp-controls:has(> .slurp-loads:not(:empty)) > .slurp-countdown { display: none; } /* (either is in the other's place) */
.slurp-controls + .nicegui-row > :empty { display: none; }

/* a directory's listing: a long name wraps (at any letter, else its icon has a line of its own), what a file has at its end
   stays at the right while a finger swipes the rest; the widths: name, size and time fit beside it on a screen of 390px */
.slurp-listing .q-table__middle { max-height: calc(100dvh - 100px) !important; }
.slurp-listing :is(th, td) { padding-left: 6px; padding-right: 6px; }
.slurp-listing :is(th, td):first-child { padding-left: 10px; }
.slurp-listing td.slurp-listing-name { white-space: normal; word-break: break-all; min-width: 34vw; max-width: 60vw; }
.slurp-listing td.slurp-listing-end:has(.q-btn) { position: sticky; right: 0; padding: 0 2px; background: var(--s-panel);
  border-left: 1px solid var(--s-line); }

/* what stays a table: a row that a tap opens or marks, of a finger's height (a table of values only stays as it is: more of
   it is on the screen) */
.q-table--dense:not(.slurp-rows) :is(tbody > tr.cursor-pointer > td, thead th:is(.sortable, .cursor-pointer)) { height: 40px; }
"""

# (over Quasar's !important rules, and slurp's own of that layer)
TABLES_LAYERED = """
.slurp-rows .q-virtual-scroll__padding tr { height: auto !important; }
.slurp-rows tbody > tr > td.bg-blue-1 { background: transparent !important; }
"""

# the views
VIEWS = """
/* a bar of controls (over a list, a script, a run), its ? at the right. slurp-group: some of them in one line, its field as
   wide as the others leave (when wide it is not there: css()); slurp-full: one on a line of its own (slurp-under: under the
   others); slurp-loose: a row in a bar whose controls flow with the others. A directory's: Back, its path; its places and
   Shell here under them */
.slurp-bar { flex-wrap: wrap !important; gap: 4px; }
.slurp-group { display: flex; align-items: center; gap: 4px; flex: 1 1 340px; min-width: 0; }
:is(.slurp-bar, .slurp-group) > .q-field { flex: 1 1 0; width: auto; min-width: 0; }
.slurp-group > .q-btn { flex: none; white-space: nowrap; }
.slurp-group > .q-checkbox { flex: none; min-height: 36px; margin-right: 6px; }
.slurp-lone { flex: none; } /* (the last group of a bar with nothing but the ? in it: at the end of the first line, not on one of its own) */
.slurp-group:has(~ .slurp-lone) { flex-basis: calc(100% - 48px); }
.slurp-group ~ .slurp-group:has(~ .slurp-lone) { order: 1; flex-basis: 100%; }
:is(.slurp-bar, .slurp-wrap) > :is(.slurp-full, .slurp-under) { flex: 1 1 100%; }
.slurp-bar > .slurp-under { order: 1; }
:is(.slurp-bar, .slurp-group) > [data-testid^="help-"] { margin-left: auto; }
.slurp-loose { display: contents; }
.slurp-path-bar { flex-wrap: wrap !important; gap: 4px; }
.slurp-path-bar > .slurp-path { flex: 1 1 calc(100% - 80px); min-width: 0; }
.slurp-path-bar > .slurp-places { order: 1; flex: 1 1 40%; flex-wrap: wrap; }
.slurp-path-bar > .slurp-places ~ .q-btn { order: 1; }

/* a view that is one text or one list (web/viewbox.py): as high as the screen leaves under its top; of it only slurp-grow
   scrolls (a list: up to that height). slurp-line: a path, a state: one line that a finger swipes */
.slurp-fill { display: flex; flex-flow: column nowrap; height: calc(100dvh - var(--slurp-fill-top, 140px) - 10px); min-height: 320px; }
.slurp-fill > * { flex-shrink: 0; }
.slurp-grow { flex: 1 1 0 !important; height: auto !important; min-height: 0; overscroll-behavior: contain; }
.q-table__container.slurp-grow { display: flex; flex-direction: column; flex: 0 1 auto !important; }
.slurp-grow > .q-table__middle { flex: 0 1 auto; min-height: 0; max-height: none !important; overscroll-behavior: contain; }
.slurp-line { width: 100%; overflow-x: auto; white-space: nowrap; word-break: normal !important; overflow-wrap: normal; scrollbar-width: none; }

/* a list and what its entries lead to (web/panes.py): the list, or the document, or both, the list then as high as it is, up
   to 55%; each scrolls in itself; an entry is of a finger's size */
html { scroll-padding-top: var(--slurp-header, 84px); } /* (a heading gone to is not under the header, where the page scrolls too) */
.slurp-two { flex-direction: column; gap: 8px; }
.slurp-two > * { width: 100% !important; max-width: none !important; max-height: none !important; flex: 1 1 0; min-height: 0; overscroll-behavior: contain; }
.slurp-two:not(.slurp-two-at-doc, .slurp-two-both) > .slurp-two-doc, .slurp-two-at-doc > .slurp-two-list, .slurp-two-list:empty { display: none !important; }
.slurp-two-note:has(+ .slurp-two-at-doc) { display: none; }
.slurp-two-both > .slurp-two-list { flex: 0 0 auto; max-height: 55% !important; }
.slurp-two-doc { overflow: auto; }
/* (a screen that is lower than such a view may be, a phone held sideways: the page scrolls too. A finger at the end of what scrolls in it goes on with
   the page, else its last lines stay under the screen's edge. !important: over the style of web/pagertext.js) */
@media (max-height: 520px) { :is(.slurp-grow, .slurp-grow > .q-table__middle, .slurp-two > *) { overscroll-behavior-y: auto !important; } }
.slurp-two-doc > * { flex-shrink: 0; max-height: none !important; } /* (the parts of an HDF5 item scroll as one, but its table) */
.slurp-two-list > .cursor-pointer { padding-top: 9px; padding-bottom: 9px; }
.nicegui-markdown table { overflow-wrap: break-word; } /* (its columns are as wide as their words: it scrolls in its frame) */

/* the categories: the tree, and under it what is known of the one chosen, which a tap in the tree changes: in sight, so
   both are lower than the screen; a tree's items and its arrows are of a finger's size (an HDF5 file's too) */
.slurp-split { flex-direction: column; gap: 8px; }
.slurp-split > * { width: 100% !important; min-width: 0 !important; flex: none !important; }
[data-testid="categories-tree"] { max-height: 30dvh !important; }
[data-testid="categories-jobs"] .q-table__middle { max-height: 60dvh !important; }
.q-tree__node-header { min-height: 40px; padding-top: 8px; padding-bottom: 8px; }
.q-tree__arrow { font-size: 22px; padding: 8px; margin: -8px -4px -8px -8px; }

/* a script: its bar in one line (its words alone), under the header while one edits; its lines wrap: one longer than the
   screen is read as a whole */
.slurp-script-bar { gap: 4px; }
.slurp-script-bar > .q-btn { min-height: 40px; }
.slurp-script-bar > .q-btn:not(.q-btn--round) .q-icon { display: none; }
.slurp-script-bar > [data-testid="script-more"] { margin-left: auto; min-width: 36px; }
.slurp-script-bar.slurp-editing { position: sticky; top: var(--slurp-header, 84px); z-index: 5; margin: -4px 0; padding: 4px 0; background: var(--s-bg); }
.slurp-script-text, .slurp-script-text .cm-editor { height: auto !important; min-height: 0; max-height: 60dvh; }
.cm-content { white-space: break-spaces !important; overflow-wrap: anywhere !important; flex-shrink: 1 !important; min-width: 0; }
.cm-tooltip { padding: 6px 10px; font-size: 13px; overflow-wrap: anywhere; } /* (a line's findings: a tap on it) */
@media (hover: none) { .cm-editor:has(.cm-content[contenteditable="true"]) .cm-tooltip { display: none; } } /* (it would stay over what one types) */

/* a job, a run of a transfer: what can be done with it, a label beside its value (one over the other took twice the
   height), a file's path under what it is, a plot under its numbers, the presets (a tap runs one at once) of a finger's
   size; the map of a placement scrolls sideways: its lines are to be compared */
.slurp-job-bar .q-btn { min-height: 40px; }
.slurp-job-bar > .slurp-reload { width: 7.5rem; } /* (its words grow while it loads: each minute, the page would jump by a line) */
.slurp-reload .q-btn__content { flex-wrap: nowrap; justify-content: start; }
.nicegui-grid.slurp-facts { grid-template-columns: minmax(0, 7rem) minmax(0, 1fr) !important; column-gap: 10px; row-gap: 3px; }
.slurp-facts > .text-weight-bold { margin-top: 0; }
.slurp-facts > .nicegui-row { display: block; } /* (the parts of a value flow as one text: no line begins with a comma) */
.slurp-facts > .nicegui-row > :not(.slurp-badge) { display: inline; }
.slurp-file { width: 100%; flex-wrap: wrap !important; row-gap: 0; padding: 7px 0; border-bottom: 1px solid var(--s-line); }
.slurp-file > .slurp-file-path { order: 1; flex: 1 1 100%; }
.slurp-plot { flex-wrap: wrap !important; }
.slurp-plot > .slurp-plot-text { flex: 1 1 calc(100% - 4rem); columns: 3; column-gap: 8px; orphans: 1; widows: 1; white-space: pre-line; } /* (its three lines side by side) */
.slurp-plot > .nicegui-echart { order: 1; flex: 1 1 100%; }
.slurp-plot:has(> .nicegui-echart.hidden) > .slurp-plot-text { display: none; }
.slurp-presets { gap: 4px; }
.slurp-presets .q-btn { min-width: 44px; min-height: 40px; }
.slurp-map { overflow-x: auto; flex-shrink: 0; }
.slurp-map, .slurp-map > * { white-space: pre !important; } /* (each core of it is an element: between two it is the box's that counts) */

/* an array: its buttons over what is known of it, in two lines; its ids (each opens its task) with room for a finger */
.slurp-array-top { flex-wrap: wrap !important; }
.slurp-array-top > .q-space { display: none; }
.slurp-array-top > .slurp-facts { width: 100%; }
.slurp-array-top > .slurp-array-buttons { order: -1; width: 100%; flex-flow: row wrap; align-items: center; gap: 8px 4px; }
.slurp-array-buttons .q-btn { flex: none; min-height: 40px; }
.slurp-array-buttons > .slurp-loose > :is(.slurp-countdown, [data-testid^="help-"]) { order: 1; }
.slurp-array-buttons > .slurp-loose > .slurp-countdown { margin-left: auto; }
.slurp-array-buttons > .slurp-array-cancel { order: 2; }
.slurp-ids { line-height: 40px; }
.slurp-ids u { padding: 10px 6px; }

/* a transfer: what can be done with it under its name, over its ends and its picture; what is needed less (Copy as a
   command, Delete) in a line of its own */
.slurp-transfer > .slurp-transfer-head { order: -2; }
.slurp-transfer > .slurp-transfer-bar { order: -1; gap: 6px; }
.slurp-transfer-bar > .q-btn { min-height: 40px; }
.slurp-transfer-bar > .q-space { display: none; }
.slurp-transfer-bar > .slurp-late { order: 1; }
.slurp-transfer-bar > :is(.slurp-countdown, [data-testid^="help-"]) { margin-left: auto; }
"""

# Open on a phone (web/phones.py)
PHONES = """
/* the phones signed in first: this screen cannot scan its own code. Name and Remove in one row, whatever the name's length */
.slurp-phones > .slurp-phones-list { order: -1; border-bottom: 1px solid var(--s-line); padding-bottom: 8px; }
.slurp-phones .nicegui-row > .nicegui-column { flex: 1 1 0; }
"""

# with a finger (FINGER): what a pull turns to (web/pull.py) is not seen, but there for a screen reader, which cannot pull; the job list's
# Abort is seen, beside the ?, where it moves nothing as it comes and goes
FINGERS = """.slurp-no-finger { display: none !important; }
.q-btn.slurp-pulled:not(.slurp-aborts) { display: inline-flex !important; position: absolute; width: 1px; height: 1px; min-width: 0; min-height: 0;
  margin: 0; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.slurp-controls > :is(.slurp-aborts, [data-testid^="help-"]) { order: 1; } /* (Abort comes where nothing was: at the right) */
@media (max-width: 340px) { .slurp-aborts .block { font-size: 0; } .slurp-aborts .on-left { margin: 0; } }
.q-dialog__inner > .q-card:has(.slurp-pulls) { min-height: min(240px, var(--q-dialog-viewport-height, 100dvh)); } /* (one with a line in it: a finger has its
  way in it all the same) */
.slurp-bar:has(> .slurp-pulled):not(:has(> .slurp-narrow:not(.hidden))) > .slurp-line { flex: 99 1 0; width: auto; min-width: 0; } /* (the ? beside it, not in a
  line of its own; with Contents there are two) */
"""

PARTS = [FRAME, PHONES, TABLES, VIEWS, DIALOGS, TERMINALS]
LAYERED = [FRAME_LAYERED, TABLES_LAYERED, DIALOGS_LAYERED]

def css():
  """The stylesheet of a phone, and what of it a wide page hides or takes as if it were not there"""
  return (f"@media {WIDE} {{ .slurp-narrow {{ display: none !important; }} :is(.slurp-group, .slurp-contents) {{ display: contents; }} }}\n"
          f"@media {NARROW} {{\n.slurp-wide {{ display: none !important; }}\n{''.join(PARTS)}}}\n"
          f"@media {NO_FINGER} {{ .slurp-finger {{ display: none !important; }} }}\n"
          f"@media {FINGER} {{\n{FINGERS}}}\n"
          f"@layer theme {{ @media {NARROW} {{{''.join(LAYERED)}}} }}\n")


def row_classes(columns, title, state=None, act=None, more=(), shown=None, lines=(), last=(), soft=(), tail=(), labels=(), wrap=(), mark=None):
  """The columns of a table (ui.table's, unchanged but for their cells' classes) whose rows are two lines on a phone (its
  class slurp-rows; TABLES says how each class looks; a wide page does not show them) -> new columns. By their names:
  title and state are the first line, act (a button) is at the end of the second; lines: each on a line of its own, last:
  the same, after all others; soft: shortened before a third line is needed, tail: so too, but its beginning (84px) stays;
  wrap: shown whole, on as many lines as it takes; labels: the column's header stands before the value; mark: what says that the row is
  marked (a table's own column for it needs no name here). more: left out on a phone, but the one the table is sorted by
  (shown): that one with its header (shown None, the browser sorts: their headers are left out too)"""
  kinds = {title: "slurp-row-title", state: "slurp-row-state", act: "slurp-row-act", mark: "slurp-row-mark"}
  flags = (("slurp-row-line", lines), ("slurp-row-last", last), ("slurp-row-soft", soft), ("slurp-row-tail", tail), ("slurp-row-wrap", wrap))
  def one(c):
    name = c["name"]
    left_out, sorted_by = name in more and name != shown, name in more and name == shown
    named = name in labels or sorted_by and name not in last
    classes = [kinds.get(name), left_out and "slurp-row-more", sorted_by and name in last and "slurp-row-kept", *(flag for flag, names in flags if name in names),
               named and "slurp-row-label"]
    head = "slurp-row-mark" if name == mark else "slurp-row-more" if left_out and shown is None else ""
    new = {**c, "classes": " ".join(filter(None, classes)), "headerClasses": head}
    if named: # (a string of CSS: no quote, no backslash in it)
      new["style"] = "--label: '%s'" % "".join(ch for ch in c["label"] if ch not in "'\\▲▼").strip()
    return new
  return [one(c) for c in columns]

def row_height(table, narrow, wide=28):
  """What a table with virtual scroll takes for the height of a row it has not drawn yet (wide: Quasar's for a dense
  table), on a phone and else: far from the real one, the place jumps while one scrolls. The browser asks again when
  the page turns narrow or wide (theme.py VIRTUAL_JS). A phone draws two screens of rows before and after the one shown, not
  one: Quasar draws the next ones when the scrolling pauses, a finger's fling goes further than a wheel's turn -> the table"""
  on_a_phone = lambda a, b: f"window.matchMedia('{NARROW}').matches ? {a} : {b}"
  table.props[":virtual-scroll-item-size"] = on_a_phone(narrow, wide)
  for side in ("before", "after"): table.props[f":virtual-scroll-slice-ratio-{side}"] = on_a_phone(2, 1)
  return table
