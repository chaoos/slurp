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

PARTS = [FRAME]
LAYERED = [FRAME_LAYERED]

def css():
  """The stylesheet of a phone (and what a wide page hides of it)"""
  return (f"@media {WIDE} {{ .slurp-narrow {{ display: none !important; }} }}\n"
          f"@media {NARROW} {{\n.slurp-wide {{ display: none !important; }}\n{''.join(PARTS)}}}\n"
          f"@layer theme {{ @media {NARROW} {{{''.join(LAYERED)}}} }}\n")
