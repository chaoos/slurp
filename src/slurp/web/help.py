"""The ? of every view of the web UI (the terminal's ? of each window, ViewHelpScreen; decision R4 of M5): a button in
the view (help_button: in its bar; help_corner: in a dialog's top right corner) that shows that view's help in a dialog
that only shows (Close, Esc, a click beside it close it): the web's wording of the view's text (slurp/helptexts.py's
web_help: controls and clicks, never keys; the web's layout), else the terminal's, marked as not yet reworded; then
what is true everywhere; Guides and Rule catalogue, as the terminal's. The view keys are the terminal's (VIEW_HELP:
its classes' names: "MainScreen" the job list, "JobScreen" a job, …), or the web's own (helptexts.WEB_VIEWS).

Rendered as ui.markdown does it (sanitized in the browser); its links: a web address in a new browser tab, rule:R01 the
rule catalogue at that rule, guides:<heading> the guides there (slurp's own links kept as #rule:… : the sanitizer drops a
scheme it does not know), #… a heading of it; none takes slurp's page away."""

from . import theme
from .. import helptexts

TIP = "about this view: what it shows, what it can do" # (the terminal's, without its keys)
# a click on a link: a web address in a new browser tab, #rule:… and #guides:… to slurp, #… the heading of that name
LINK = """(e) => { const a = e.target.closest('a'); if (!a) return; e.preventDefault();
  const href = a.getAttribute('href') || '';
  if (/^https?:/i.test(href)) { window.open(a.href, '_blank', 'noopener'); return; }
  if (/^#?(rule|guides):/.test(href)) { emit(href); return; }
  if (href.startsWith('#')) {
    const slug = (t) => t.trim().toLowerCase().replace(/[^\\w\\- ]+/g, '').replace(/ /g, '-');
    const name = slug(decodeURIComponent(href.slice(1)));
    const h = [...e.currentTarget.querySelectorAll('h1, h2, h3, h4')].find((h) => slug(h.textContent) === name);
    if (h) h.scrollIntoView({block: 'start'}); } }"""


def help_markdown(key):
  """(title, the help of the view as a page shows it: Markdown)"""
  title, text, reworded = helptexts.web_help(key)
  everywhere, everywhere_reworded = helptexts.web_everywhere()
  out = [f"# {title}", "", text or "_No description yet._", ""]
  if text and not reworded:
    out += [f"_{helptexts.NOT_REWORDED}_", ""]
  out += ["## Everywhere", "", everywhere, ""]
  if not everywhere_reworded:
    out += [f"_{helptexts.NOT_REWORDED}_", ""]
  return title, "\n".join(out)

def help_button(key, corner=False):
  """The ? of a view (key: its help's, helptexts), where it is built; corner: in the top right corner of its dialog's
  card -> the button. (Quasar's button itself, its tooltip the browser's: it is no part of the view's text and
  controls, which its tests read)"""
  from nicegui import background_tasks, context, ui
  client = context.client
  button = ui.element("q-btn").props(f'icon=sym_o_help flat dense round size=sm no-caps aria-label="help" data-testid="help-{key}" title="{TIP}"')
  button.on("click", lambda: background_tasks.create(open_help(key, client), name="help", context=client))
  if corner:
    button.style("position: absolute; top: 4px; right: 4px; z-index: 1")
  return button

def help_corner(key):
  """The ? of a dialog, in its card's top right corner"""
  return help_button(key, corner=True)

async def open_help(key, client=None):
  """The help of a view, in a dialog that only shows"""
  from nicegui import context, ui
  from .guides import own_links
  view = getattr(client or context.client, "slurp_view", None) # (the page's BrowserView)
  title, markdown = help_markdown(key)
  markdown = own_links(markdown)
  with ui.dialog() as dialog, ui.card().style("width: min(110ch, 96vw); max-width: 96vw").props(f'data-testid="help-dialog-{key}"'):
    doc = ui.markdown(markdown).classes("w-full slurp-dialog-body").style("max-height: 70dvh; overflow: auto")
    doc.on("click", lambda e: rule_clicked(view, dialog, e.args), js_handler=LINK)
    with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
      if view is not None:
        ui.button("Guides", icon=theme.icon("docs"), on_click=lambda: (dialog.close(), guides(view))).props("no-caps flat")
        ui.button("Rule catalogue", icon=theme.icon("rules"), on_click=lambda: (dialog.close(), catalogue(view, ""))).props("no-caps flat")
      ui.button("Close", on_click=dialog.close).props("no-caps")
  dialog.open()
  await dialog
  dialog.delete()

def rule_clicked(view, dialog, href):
  """A link of a help to slurp: rule:R01 the rule catalogue at that rule, guides:<heading> the guides there (the dialog
  closes, as the terminal's)"""
  from .guides import target
  kind, arg = target(href)
  if kind in ("rule", "guides") and view is not None:
    dialog.close()
    if kind == "rule":
      catalogue(view, arg)
    else:
      guides(view, arg)

def guides(view, anchor=""):
  """Guides: the guides of the tab shown (web/guides.py), at a heading"""
  from .guides import open_guides
  from .menu import shown_panel
  panel = shown_panel(view)
  if panel is not None:
    open_guides(panel, anchor)

def catalogue(view, rule_id):
  """Rule catalogue: the catalogue of the tab shown, at a rule (web/catalogue.py)"""
  from .catalogue import open_catalogue
  from .menu import shown_panel
  panel = shown_panel(view)
  if panel is not None:
    open_catalogue(panel, rule_id)
