"""The rule catalogue in a browser (the terminal's RuleCatalogueScreen, ui/screens/checks.py): every rule, the ones
that do not apply on the tab's cluster greyed out, the search, opened at a rule, in a subtab of the tab. (M5 stage 4,
part D fills this stub: its signature stays.)"""

from .tabs import not_there


def open_catalogue(panel, rule_id=""):
  """The catalogue of the panel's tab at a rule ("" the top): its subtab (one per tab; open already: shown and moved
  to the rule)"""
  not_there("Rule catalogue")
