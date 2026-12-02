"""The categories window of a tab in a browser (the TUI's CategoriesScreen, ui/screens/categories.py; slurp/
categoryview.py says what it shows): the categories as a tree with their counts, and of the one chosen its numbers, its
notes, its jobs (asked of Slurm: core.category_jobs, only while shown), New, Rename, Delete, Reload, In the job list,
Categorize…, Take job out, Notes…, Rules… (web/category_rules.py), Hide. A subtab of the browser's per category, as
the terminal (decision L2.6 of M5): "categories" (all of them: the menu's Categories), "category <path>" (a job's
category link in web/jobview.py).

A STUB of the foundation: part A of M5's stage 2 fills it (open_categories's signature stays)."""


def open_categories(panel, path=""):
  """The categories window of the panel's tab (a TabPanel) in a subtab of this browser's, at the category path ("":
  all of them): one per path, as the terminal ("categories", "category <path>"), shown again if it is open"""
  from .tabs import not_there
  not_there("the categories window" + (f" at {path}" if path else ""))
