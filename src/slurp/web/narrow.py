"""The page on a phone: the same page, laid out for a narrow screen by its stylesheet alone (the server does not ask
what the browser is). NARROW is the one condition for it, in the stylesheet and in the scripts: a phone held upright, or
sideways (844x390, 932x430: wider than 700px, so low and without a mouse); a narrow window of a desktop browser too.

What the views do for it: they give their parts classes. slurp-wide / slurp-narrow: one of two twins of a control, shown
when wide or on a phone (each with a data-testid of its own; the twin comes after the wide one, or is an entry of a
menu). slurp-pre: text that keeps its spaces, wrapped on a phone. slurp-wrap: a row that does not wrap when wide. The
classes of tables, dialogs, views and terminals: at their part of the stylesheet below.

CSS comes after every other rule of the page (theme.head()): it must win over them. Quasar's rules are in cascade
layers: theme.py says how to win over its !important ones (LAYERED); display: none of its class "hidden" (visible =
False) is one of them, so no rule here shows what a view hides."""

NARROW = "(max-width: 700px), (max-height: 500px) and (max-width: 950px) and (hover: none)"
WIDE = "not (" + " or ".join(f"({part})" for part in NARROW.split(", ")) + ")"

# the page, its header, the rows of tabs, what is said
FRAME = """
/* nothing makes the page wider than the screen: rows wrap, tables scroll in their own frame */
.nicegui-content :is(.nicegui-row, .nicegui-column, .nicegui-grid) { min-width: 0; max-width: 100%; }
.nicegui-content { overflow-wrap: anywhere; padding: 8px 10px; }
.nicegui-content .q-table__container { min-width: 0; max-width: 100%; }
.q-table, .q-tab, .q-btn { overflow-wrap: normal; }
html, body { overscroll-behavior-y: none; } /* (pulling down at the top would reload the page) */
/* the grids of labels and values in one column, a label over its value */
.nicegui-grid { grid-template-columns: minmax(0, 1fr) !important; }
.nicegui-grid > .text-weight-bold { margin-top: 6px; }
.slurp-pre { white-space: pre-wrap; }
.slurp-wrap { flex-wrap: wrap !important; }

/* the header: ☰, the connection, the time a web link has left, the links; under them the tabs and +; the login's status
   page under these. The rest of it is in ☰ */
.slurp-header { display: grid !important; grid-template-columns: auto minmax(0, 1fr) auto auto 40px; gap: 2px 6px !important;
  padding: 4px 8px !important; }
.slurp-header > * { display: none; }
.slurp-header > [data-testid="menu"] { display: inline-flex; grid-area: 1 / 1; min-width: 40px; min-height: 40px; }
.slurp-header > .slurp-pill { display: flex; grid-area: 1 / 2; justify-self: start; min-width: 0; max-width: 100%; min-height: 32px; }
.slurp-header > .slurp-pill > [data-testid="connection"] { flex: 1 1 auto; min-width: 0; line-height: 32px; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.slurp-header > [data-testid="web-timer"] { display: inline-flex; grid-area: 1 / 3; min-height: 40px; }
.slurp-header > [data-testid="links"] { display: inline-flex; grid-area: 1 / 4 / 2 / 6; max-width: 34vw; min-height: 40px; }
.slurp-header > [data-testid="links"] .q-btn__content { flex-wrap: nowrap; min-width: 0; }
.slurp-header > [data-testid="links"] .block { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.slurp-header > .slurp-nav { display: flex; grid-area: 2 / 1 / 3 / 5; min-width: 0; margin: 0; }
.slurp-header > [data-testid="tab-add"] { display: inline-flex; grid-area: 2 / 5; min-width: 40px; min-height: 40px; }
.slurp-header > .slurp-status { display: block; grid-row: 3; grid-column: 1 / -1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.q-menu[data-testid="menu-list"] { max-height: calc(100dvh - 60px) !important; }

/* the rows of tabs: high enough for a finger; ✕ only in the chosen tab, away from its name (a finger near it: tabmove.py) */
.slurp-nav .q-tab { min-height: 40px; }
.slurp-subnav .q-tab { min-height: 44px; }
:is(.slurp-nav, .slurp-subnav) .q-tab .q-btn { display: none; }
:is(.slurp-nav, .slurp-subnav) .q-tab--active .q-btn { display: inline-flex; min-width: 32px; min-height: 32px; margin-left: 20px; opacity: 1; }
.slurp-subnav .q-tab__label { max-width: 45vw; overflow: hidden; text-overflow: ellipsis; }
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

/* what slurp says: at the top, one under another, clear of the dialogs' buttons; a tap goes through it */
.q-notifications { position: fixed; top: 0; left: 0; right: 0; display: flex; flex-direction: column; z-index: 9500; pointer-events: none; }
.q-notification.slurp-toast { overflow-wrap: anywhere; pointer-events: none; }
.q-notification.slurp-toast .q-notification__message { max-height: 30dvh; overflow: hidden; }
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
@media (max-height: 649px) { .q-card > .slurp-dialog-body { min-height: 8rem !important; } } /* (on a low screen the whole sheet
   scrolls before this is a strip; a higher one has the room, and no empty one under a list of one entry) */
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

PARTS = [FRAME, DIALOGS]
LAYERED = [FRAME_LAYERED, DIALOGS_LAYERED]

def css():
  """The stylesheet of a phone, and what of it a wide page hides or takes as if it were not there"""
  return (f"@media {WIDE} {{ .slurp-narrow {{ display: none !important; }} .slurp-contents {{ display: contents; }} }}\n"
          f"@media {NARROW} {{\n.slurp-wide {{ display: none !important; }}\n{''.join(PARTS)}}}\n"
          f"@layer theme {{ @media {NARROW} {{{''.join(LAYERED)}}} }}\n")
