"""The fake core's part for the transfer wizard (nicekit.FakeCore): the app's own commands
(ui/webcore_transferwizard.py's TransferWizardCommands, as they are) over the stand-in app of fake_transfers.py: an
end that is this machine is listed, counted and written for real (a test's own folder); a tab's ClusterState is the
test's (core.add_tab). Each command is recorded in core.calls first (its name, its arguments)."""
import functools

from slurp.ui.webcore_transferwizard import TransferWizardCommands


def recorded(name):
  method = getattr(TransferWizardCommands, name)
  @functools.wraps(method)
  async def call(self, *args, **how): # (how: the abort of who asks: not recorded)
    self.calls.append((name, *args))
    return await method(self, *args, **how)
  return call


class FakeTransferWizardCommands(TransferWizardCommands):
  pass

for _name in ("wizard_resolve", "wizard_end", "wizard_test", "wizard_places", "wizard_accounts", "wizard_count", "wizard_list",
              "wizard_mkdir"):
  setattr(FakeTransferWizardCommands, _name, recorded(_name))
