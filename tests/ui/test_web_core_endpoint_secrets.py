"""A browser's Save of an endpoint that is refused at the store, after its keys were written (its name was taken
meanwhile, by another view): the secrets of the endpoint edited are as they were before (the new ones stayed, the old
ones were gone, with the old settings); of one added: none stays; of one deleted meanwhile: none stays"""
import asyncio
import types

from slurp.transfer import endpoints as E, secrets as S
from slurp.ui.app import Slurp


def test_a_save_refused_at_the_store_puts_the_secrets_back(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        app.webui.server = types.SimpleNamespace(running=True, pages={"p1": ""}, keep_fresh=lambda: None, socket_ok=lambda: True,
                                                 push=lambda uid, topic, data=None: None)
        core = app.webui.core
        core.loop = asyncio.get_running_loop()
        m = app.transfers
        s3 = {"provider": "Ceph", "endpoint": "https://s3.example.org", "bucket": "runs"}
        eid, why = await core.endpoint_save("s3", "runs", s3, {"access_key": "old-ak", "secret_key": "old-sk"})
        check("an endpoint, saved with its keys", why == "" and S.get(S.user(eid, "access_key")) == "old-ak")
        real = E.save_with_secrets
        meanwhile = []
        def then(store, definition, keys): # (its keys are written; before its definition is stored, on the app's loop:)
          undo = real(store, definition, keys)
          meanwhile.pop()()
          return undo
        monkeypatch.setattr(E, "save_with_secrets", then)
        # (another view takes the name meanwhile)
        meanwhile.append(lambda: m.endpoint_store.defs.append(E.EndpointDef("x1", "taken", "s3", {"bucket": "x"}, [])))
        answer = await core.endpoint_save("s3", "taken", {**s3, "bucket": "other"}, {"access_key": "new-ak", "session_token": "new-tok"}, eid)
        d = m.endpoint_store.get(eid)
        check("Edit… refused at the store (its name taken meanwhile): why, its settings as they were", answer == (None, "an endpoint is called taken already")
              and d.name == "runs" and d.settings["bucket"] == "runs", (answer, d))
        check("…its secrets too: the one replaced is the old one again, the one added is gone", S.get(S.user(eid, "access_key")) == "old-ak"
              and S.get(S.user(eid, "secret_key")) == "old-sk" and S.get(S.user(eid, "session_token")) is None,
              [S.get(S.user(eid, k)) for k in ("access_key", "secret_key", "session_token")])
        meanwhile.append(lambda: m.endpoint_store.defs.append(E.EndpointDef("x2", "also taken", "s3", {"bucket": "x"}, [])))
        answer = await core.endpoint_save("s3", "also taken", s3, {"access_key": "add-ak", "secret_key": "add-sk"})
        ring = __import__("keyring").get_keyring()
        check("Add refused at the store: none of its keys stays", answer == (None, "an endpoint is called also taken already")
              and "add-ak" not in ring.secrets.values() and "add-sk" not in ring.secrets.values(), ring.secrets)
        def deleted():
          m.endpoint_store.defs[:] = [x for x in m.endpoint_store.defs if x.id != eid]
        meanwhile.append(deleted)
        answer = await core.endpoint_save("s3", "runs", s3, {"access_key": "late-ak"}, eid)
        check("Edit… of one deleted meanwhile: said, the key typed does not stay", answer == (None, "it was deleted meanwhile (elsewhere): its settings are not saved")
              and "late-ak" not in ring.secrets.values(), (answer, ring.secrets))
      finally:
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())
