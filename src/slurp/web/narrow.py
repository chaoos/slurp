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

# the page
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

/* buttons and fields for a finger; 16px in a field (iOS zooms into a smaller one), in an editor while it takes text */
.nicegui-content .q-btn--dense, .q-dialog .q-btn--dense { min-width: 36px; min-height: 36px; }
.q-field__native, .q-field__input, .cm-editor:has(.cm-content[contenteditable="true"]) { font-size: 16px !important; }

[data-testid="overview"] { width: 100% !important; }
[data-testid="overview"] .q-btn { min-height: 40px; }
.nicegui-column:has(> [data-testid="overview"]) { padding: 0 !important; }
.nicegui-markdown :is(pre, table) { display: block; max-width: 100%; overflow-x: auto; }
"""

PARTS = [FRAME]
LAYERED = []

def css():
  """The stylesheet of a phone (and what a wide page hides of it)"""
  return (f"@media {WIDE} {{ .slurp-narrow {{ display: none !important; }} }}\n"
          f"@media {NARROW} {{\n.slurp-wide {{ display: none !important; }}\n{''.join(PARTS)}}}\n"
          f"@layer theme {{ @media {NARROW} {{{''.join(LAYERED)}}} }}\n")
