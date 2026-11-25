"""Cancelling in a browser: a job (from its view) or an array (all of it, or its pending tasks; from the array view),
with the TUI's choices and its "why?" (slurp/cancel.py: the reasons, kept with the job as the TUI keeps them)."""


async def cancel_job(view):
  """Cancel job (the job view's button): asks, then cancels the job and keeps why"""
  from nicegui import ui
  ui.notify("Cancel job: next", type="info")
