"""The app's side of the web UI, for the endpoints (the Endpoints subtab, an endpoint's window, its forms, the Globus
login): commands of WebCore (ui/webui.py), each an async method that runs its work on Textual's loop through
self.call(...) where it changes the app's shared state. What the pages read of the endpoints is in the transfers'
snapshot (webcore_transfers.py: "endpoints", "kinds").

What was read from the keyring is kept (transfer/secrets.py: kept): a command that connects or tests an endpoint calls
secrets.forget() first, on Textual's loop, as the terminal's connect_endpoint and test_endpoint do; a window or a form
that opens: panel.need_endpoints(who) of its page (web/transfers.py: it reads again)."""


class EndpointCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""
