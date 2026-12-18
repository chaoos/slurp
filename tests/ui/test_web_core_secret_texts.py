"""A password written into an endpoint's URL (https://me:secret@host: an endpoint made in the terminal) never goes to
a browser: not in Copy as a command (the terminal's own has it as it is stored), not in what the path picker is told
when a folder cannot be listed or made, not in what a transfer says (its message, its log, its files' errors, why its
check failed)"""
import asyncio
import types

from slurp.transfer import endpoints as E, model as M, rclone as RC
from slurp.ui.app import Slurp

URL = "https://me:s3cret@cloud.example.org/dav"


def test_a_password_in_a_url_stays_in_the_app(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.3)
        app.webui.server = types.SimpleNamespace(running=True, pages={"p1": ""}, keep_fresh=lambda: None, socket_ok=lambda: True,
                                                 push=lambda uid, topic, data=None: None)
        core = app.webui.core
        core.loop = asyncio.get_running_loop()
        m = app.transfers
        m.endpoint_store.add(E.EndpointDef("d1", "cloud", "webdav", {"url": URL, "vendor": "other"}, ["password"]))
        ref = M.tab_ref(app.clusters[0])
        t = M.Transfer(M.new_id(), "to the cloud", {"endpoint": "local", "tab": ref, "paths": ["/data/run"]},
                       {"endpoint": "d1", "name": "cloud", "path": "/in"}, route="rclone-here")
        m.add(t)
        own = m.command_text(t)
        text, why = await core.transfer_command(t.id)
        check("the terminal's Copy as a command: the URL as it is stored", URL in own, own)
        check("a browser's: the same command, the password of the URL masked", why == "" and "s3cret" not in text
              and text == own.replace("me:s3cret@", "me:***@") and "https://me:***@cloud.example.org/dav" in text, text)
        def fails(t):
          raise RuntimeError(f"cannot reach {URL}")
        monkeypatch.setattr(m, "command_text", fails)
        check("…also in why there is none", await core.transfer_command(t.id) ==
              (None, "the command of the transfer failed: cannot reach https://me:***@cloud.example.org/dav"))
        # ---- the path picker
        monkeypatch.setattr(RC, "Endpoint", lambda d: types.SimpleNamespace(env={}, path=lambda p: "x:" + p))
        def refuses(*a):
          raise RC.RcloneError(f"couldn't list {URL}: 401")
        monkeypatch.setattr(RC, "lsjson", refuses)
        monkeypatch.setattr(RC, "make_folder", refuses)
        listed, made = await core.wizard_list("d1", "/in"), await core.wizard_mkdir("d1", "/in/new")
        check("a folder that cannot be listed or made: what rclone said, without the password", "s3cret" not in repr((listed, made))
              and listed == (None, None, "couldn't list https://me:***@cloud.example.org/dav: 401") and made[0] == listed[2], (listed, made))
        monkeypatch.setattr(RC, "make_folder", lambda e, p: f"made at {URL}")
        check("…a note of a folder made too", await core.wizard_mkdir("d1", "/in/new") == ("", "made at https://me:***@cloud.example.org/dav"))
        # ---- what a transfer says
        t.message = f"failed: {URL} said 401"
        t.event(f"rclone: {URL}: 401")
        t.errors = [f"{URL}/a.h5: denied"]
        t.plan = {"done": True, "error": f"cannot list {URL}", "steps": {}, "routes": {}}
        m.changed(t, save=False)
        await pilot.pause(0.2)
        copy = core.transfers()["transfers"][t.id]["t"]
        check("a transfer's copy for the browsers: its message, log, errors and its check's error without the password",
              "s3cret" not in repr((copy.message, copy.log, copy.errors, copy.plan)) and copy.message == "failed: https://me:***@cloud.example.org/dav said 401"
              and copy.log[-1][1] == "rclone: https://me:***@cloud.example.org/dav: 401" and copy.log[-1][0] == t.log[-1][0]
              and copy.errors == ["https://me:***@cloud.example.org/dav/a.h5: denied"]
              and copy.plan["error"] == "cannot list https://me:***@cloud.example.org/dav", (copy.message, copy.log, copy.errors, copy.plan))
        check("…the transfer itself is as it was", URL in t.message and URL in t.log[-1][1] and URL in t.errors[0] and URL in t.plan["error"])
      finally:
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())
