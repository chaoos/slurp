"""The fake core's part for the endpoints (nicekit.FakeCore): the app's own commands (ui/webcore_endpoints.py's
EndpointCommands, as they are) over the stand-in app of fake_transfers.py (a real manager, the endpoints' store in the
test's XDG directories, the tests' keyring in memory). What it asks of the app that the stand-in has not: recorded
(core.calls) or a test's knob (core.cloudflare: the ids of the web links that go through Cloudflare)."""
from slurp.ui.webcore_endpoints import EndpointCommands


class FakeEndpointCommands(EndpointCommands):
  cloudflare = frozenset() # the web links that go through Cloudflare (a page of the simulated browser: the link "")

  def disconnect_tab(self, cluster, by=""):
    self.calls.append(("disconnect", cluster.uid))
    self.disconnected_by = by
    cluster.connection = None

  def cloudflare_links(self):
    return set(self.cloudflare)
