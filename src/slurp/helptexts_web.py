"""The web UI's wording of the help of each view (helptexts.py: the terminal's, VIEW_HELP), of what is true everywhere
and of About slurp: controls and clicks, never keys; the web's layout (the header, its ☰ Menu, the subtabs with ✕,
the ? of each view), never the terminal's (the pane on the right, the footer). Each text is a draft for Roman
(tasks/m5-maps/HELP-DRAFTS.md). A view without an entry here shows the terminal's text, marked as not yet reworded."""

WEB_HELP = { # view key (helptexts.VIEW_HELP's, or helptexts.WEB_VIEWS') -> (title, Markdown)
  "ArrayScreen": ("Array window", """
One job array as a whole.
It refreshes by itself every 60 s (`"refresh_seconds"` in the config): **⟳ 0:42** beside Reload counts down to it; a
click there switches automatic refreshing off (**⟳ off**) and on again, for the job list, the job window and the array
window (kept). **Reload** reloads at once.

- **Overview:** what it is, how many tasks in which state, node hours, queue waits and run times.
- **By state:** the task ids of every state (ended ones also by exit code, pending ones by reason), compressed for
  copying (Copy); a click on an id opens that task's job window, in a subtab of its own.
- **Tasks:** every task with its progress bar; a click on a header sorts, a click on a task opens it (in a subtab).
- **Cancel** the whole array or only its pending tasks (after asking). **Reload** reloads.
"""), # (the array view's own help since M3, as it was; the rest: M5's stage 4, part D)
}
WEB_EVERYWHERE = "" # (the terminal's: helptexts.EVERYWHERE)
WEB_ABOUT = "" # (the terminal's: about.ABOUT)
