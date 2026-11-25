"""The wizard that sets up a transfer as data, for both frontends (the TUI: TransferWizard and PickPathsScreen in
ui/screens/transfers.py; the web UI: web/transferwizard.py and web/pathpick.py): what its steps offer, ask and refuse,
as functions of plain values (each frontend reads its own controls). What it shares with the list and a transfer's view
is in transferview.py. No Textual, no Rich."""
