"""A browser closes a tab while slurp's terminal has a window of it open (against the real app, as
test_web_core_tabs.py): the terminal's connection window of that tab, the check over it (its command ends) and the
tab's SSH settings form close with the tab; a window of another tab stays. Reconnect, Disconnect and a drive of a tab
that is closed do nothing: no login starts for a tab no view has any more."""
import asyncio

from test_web_core_tabs import NOWHERE, home, said, until, values, web_runs  # noqa: F401 (home: a fixture)

from slurp.ui.app import Slurp
from slurp.ui.screens.connection import ConnectionScreen
from slurp.ui.screens.dialogs import AddClusterScreen, SshCheckScreen


def test_a_tab_closed_from_a_browser_takes_its_windows_in_the_terminal(check, home):  # noqa: F811
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
        core, pushed, server = web_runs(app)
        first = app.clusters[0]
        await core.tab_add(values(**NOWHERE, name="nowhere"), by="w1")
        await core.tab_add(values(**NOWHERE, name="second"), by="w1")
        remote, second = app.clusters[1:]
        app.select_cluster(1)
        await until(pilot, lambda: app.cluster is remote)
        app.action_connection()
        opened = await until(pilot, lambda: isinstance(app.screen, ConnectionScreen))
        checking = SshCheckScreen(remote.destination, remote.ssh)
        checking.args = ["sleep", "30"] # (a check that waits, as one that asks for a passphrase)
        app.push_screen(checking)
        running = await until(pilot, lambda: app.screen is checking and checking.session is not None and checking.session.fd is not None)
        check("the terminal shows the tab's connection window, its check over it", opened and running, app.screen_stack)
        session = checking.session
        check("✕ of the tab in a browser: closed", await core.tab_close(remote.uid, by="w1") == "" and remote not in app.clusters)
        gone = await until(pilot, lambda: not any(isinstance(s, (ConnectionScreen, SshCheckScreen)) for s in app.screen_stack), 3)
        check("…the terminal's connection window of it and the check over it close with it", gone, app.screen_stack)
        check("…the check's command ends", await until(pilot, lambda: session.done, 3))
        # ---- what a window left open would have done: nothing for a tab that is closed
        login = remote.login_terminal
        app.reconnect(remote)
        app.disconnect(remote, tell=True)
        app.action_cluster_drive(remote)
        app.mount_drive(remote, "/nowhere", False)
        await pilot.pause(0.2)
        check("Reconnect of a closed tab: no login starts", remote.login_terminal is login and (remote.connection is None or not remote.connection.wanted),
              (remote.login_terminal, remote.connection and remote.connection.wanted))
        check("…Disconnect and a drive: nothing said to anyone, no drive", not [d for d in said(pushed, "notice") if d[0] == "nowhere"]
              and not isinstance(app.screen, ConnectionScreen) and (remote.drive is None or remote.drive.proc is None and remote.drive.state == "unmounted"),
              (said(pushed, "notice"), remote.drive and (remote.drive.state, remote.drive.proc)))
        # ---- the tab's SSH settings form; a window of another tab stays
        app.edit_ssh_settings(second)
        await until(pilot, lambda: isinstance(app.screen, AddClusterScreen))
        check("…the terminal shows another tab's SSH settings", isinstance(app.screen, AddClusterScreen) and app.screen.cluster is second)
        await core.tab_close(remote.uid, by="w1") # (closed already: nothing)
        await pilot.pause(0.2)
        check("…a tab closed already: its form stays", isinstance(app.screen, AddClusterScreen) and app.screen.cluster is second)
        check("✕ of that tab in a browser: its form in the terminal closes with it", await core.tab_close(second.uid, by="w1") == ""
              and await until(pilot, lambda: not isinstance(app.screen, AddClusterScreen), 3), app.screen_stack)
        app.select_cluster(0)
        await until(pilot, lambda: app.cluster is first)
        app.action_connection()
        await until(pilot, lambda: isinstance(app.screen, ConnectionScreen))
        await core.tab_add(values(**NOWHERE, name="third"), by="w1")
        await core.tab_close(app.clusters[-1].uid, by="w1")
        await pilot.pause(0.2)
        check("a tab closed while the terminal shows the window of another: it stays", isinstance(app.screen, ConnectionScreen) and app.screen.cluster is first,
              app.screen_stack)
      finally:
        for cluster in [*app.clusters, *(c for c in (locals().get("remote"), locals().get("second")) if c is not None)]:
          if cluster.connection is not None:
            cluster.connection.wanted = False
            cluster.connection.close()
  asyncio.run(main())
