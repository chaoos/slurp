# The web UI

`W` (**This slurp in your browser**) and its web links open slurp as a **web page**: the same slurp as in the
terminal, with its tabs, their connections and their jobs, beside the terminal (both work at the same time), and in
any number of browsers, each with its own view. How a browser gets there (the links, the token, Cloudflare) is in
[One slurp, several views](web-access.md); the terminal page (this very screen in the browser) stays at `/terminal`.

The web UI needs the Python package `nicegui` (`pip install "slurp-ui[web]"`). It has no keys of its own: everything
the terminal reaches by a key is a button, a checkbox or a link there.

## Shared, and each browser's own

The tabs, their connections and logins, the job lists (one load per tab, for every view), the categories, notes and
the reasons kept for cancelling, and the settings are slurp's: a change in one browser shows in the others and in the
terminal. Each browser has its own view of them: the tab it shows (a new browser starts on the terminal's), the
subtabs it opened, and the job list's sort, filter, **Only problems**, marks and opened arrays.

Notifications go to the view that caused them; those nobody caused (an automatic reconnect, `connected to …`, a
web link's logins and losses, the warnings slurp's threads log) go to the terminal and to every browser that shows
their tab.

## Tabs and connecting

The app's tabs are in the header, with the dot of their connection (● connected, ◌ connecting or not answering, ○
not connected); next to them the shown tab's connection as the terminal's footer says it (`● SSH user@host · 21 ms`,
`connection lost (…), reconnecting in 5 s`). A tab without a session shows **Connect**. The login is the tab's one
login, the terminal's too: it shows in the browser that asked for it (or when it waits for input, as after an
automatic reconnect asking for a passphrase or a code), in a terminal at the login's size; type in it as in the
terminal's pane. **✕** gives up the connection, **Log in again** starts a new login after a failed one. A browser's
Connect does not take the terminal's pane: the terminal shows the login only once it waits for input.

## The job list

As in the terminal ([The job list](../guide/job-list.md)): the same columns, rows, states and texts, arrays as one
row (▸ lists the tasks under it, in this browser), the status line, **⟳ 0:42** counting down to the next refresh
(a click: automatic refreshing off or on, for every view), **Reload** (**Abort** while it loads), *finished since*
and whose jobs (both the tab's: they change the list of every view). In place of the keys: a click on a header
sorts by it, the filter field filters as `/` does (`cat:a/b`, `cat:-`), **Only problems**, the checkboxes mark rows
(the header's: all or none), **Categorize…** for the marked ones. A click on a row opens the job (or the array) in a
subtab of this browser's, next to **Jobs**; ✕ closes it.

## A job

The job window's sections, in its order ([The job window](../guide/job-window.md)): its details (a click on the
array opens it), its notes, the files of the job (a file opens at its end, read only; its window, with paging and
search, comes with Files), its steps (a click: all their fields), each loaded with the tab's connection; the view
counts down to its own next reload.
