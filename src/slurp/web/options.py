"""Options in a browser (the TUI's OptionsScreen, ui/screens/options.py; slurp/optionsview.py says what it shows and
checks): slurp's work settings to change (decision R2 of M5), the terminal's look shown as the terminal's, what slurp
remembers with Forget, Save of what was changed in the dialog (ui/webcore_options.py); and what a page does when a view
saved Options (the topic "options"): an open dialog says that it changed, the page's windows that show findings check
again when the muted rules changed (as the terminal's after its Save).

A STUB of the foundation: part C of M5's stage 2 fills it (the signatures stay). The menu's Options calls
open_options; web/view.py calls options_changed at each "options" of the app, after it showed the notice."""


async def open_options(view):
  """Options in a dialog, until it is closed"""
  from .tabs import not_there
  not_there("Options")

def options_changed(view, data):
  """A view saved Options or muted a rule (the topic "options": {"keys", "by", "said", "page"}): what this page shows
  follows (in the page's context)"""
