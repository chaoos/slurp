"""The app's side of the web UI, for the transfer wizard (New transfer, Edit…: its steps, its check, the path picker):
commands of WebCore (ui/webui.py), each an async method that runs its work on Textual's loop through self.call(...)
where it changes the app's shared state. What the wizard shares with a transfer's view is in webcore_transfers.py (the
check of a draft, its probes, its login, transfer_save). The wizard that opens says panel.need_endpoints(who) (web/
transfers.py): the endpoints are in the snapshot, and what the keyring has is read again, as for the terminal's."""


class TransferWizardCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""
