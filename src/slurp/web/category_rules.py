"""The rules of a tab's categories in a browser (the TUI's RulesScreen, RuleFormScreen and ApplyRuleScreen,
ui/screens/category_rules.py; slurp/categoryview.py says what they show): the rules with what each matches in the job
list now, New…, Edit…, Delete, On / off, Apply now… (its two choices); the form of a rule with what it matches as it
is typed. Opened by Rules… of the categories window (web/categories.py).

A STUB of the foundation: part B of M5's stage 2 fills it (open_rules's signature stays)."""


async def open_rules(view, uid, category=""):
  """The rules of the tab's categories in a dialog, until it is closed (category: the one chosen in the categories
  window: a new rule goes into it)"""
  from .tabs import not_there
  not_there("the rules of the categories")
