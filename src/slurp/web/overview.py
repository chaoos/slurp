"""The overview of a tab in a browser (the terminal's OverviewScreen, ui/screens/overview.py): the first subtab of every
tab, always there; what the cluster is, its health, the SSH session, Jobs / Quota / Health, Connect, Disconnect, SSH
settings…, the site's pack and pages. (M5 stage 4, part A fills this stub: its signature stays.)"""

STUB = "The overview of the tab comes with M5's stage 4" # (the stub's words: part A's view replaces them)


class OverviewView:
  """The overview of the panel's tab, made in its box (web/view.py's TabPanel, its fixed subtab "overview"): told
  shown_changed(shown) each time it is shown or hidden, ended() when its panel goes"""

  def __init__(self, panel, box):
    from nicegui import ui
    from ..resources.icons import ICONS
    self.panel = panel
    with box:
      ui.label(STUB).classes("text-grey-7")
      ui.button(f"{ICONS['jobs'][0]} Jobs", on_click=lambda: panel.show_jobs()).props('no-caps data-testid="overview-jobs"')

  def shown_changed(self, shown):
    pass

  def row_changed(self, row):
    """The tab's row changed (its connection, its login: web/view.py's TabPanel.update)"""

  def ended(self):
    pass
