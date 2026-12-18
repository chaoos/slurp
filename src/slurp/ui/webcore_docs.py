"""The app's side of the web UI, for the documents (web/guides.py, web/catalogue.py, web/about.py) and the updates
(web/update.py): commands of WebCore (ui/webui.py).

The guides and the rule catalogue take the facts of a tab's cluster (checks.gather_facts: cached per tab, asked in a
worker bound to the tab's connection, never on a loop). About's facts are slurp's and the machine's (about.about_facts:
git, cloudflared and the session holder asked, in a thread): nothing in them is a secret. A newer slurp is the app's
(new_version, the config's update_skip): published to every page on the topic "update" (update_snapshot) when it is
found or skipped; Check for updates from a page asks PyPI in a thread; Skip this version from a page is logged with who
did it and told to the terminal."""

import asyncio

from .. import update
from ..state import log


def update_snapshot(app):
  """(on Textual's loop) {"version": the newer slurp known (None: none), "current": this one's, "how": how it was
  installed, "command": the command that updates it}"""
  how, command = update.how_to_update()
  return {"version": app.new_version, "current": update.current(), "how": how, "command": command}


class DocCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""

  async def tab_facts(self, uid, ask=True):
    """The facts of the tab's cluster for the guides and the catalogue -> {"name": the tab's, "where": the name its
    facts are kept under (its destination, "Local"), "facts": checks.Facts (read only) or None (not known: ask False, or
    the cluster could not be asked)}; ask: asked of the cluster when not kept (a worker bound to the tab's connection);
    None: the tab is closed"""
    from ..checks import engine as checks
    cluster = self.cluster(uid)
    if cluster is None:
      return None
    where = cluster.destination or "Local"
    facts = checks.cached_facts(where)
    offline = cluster.destination and (cluster.connection is None or not cluster.connection.ready)
    if facts is None and ask and not offline:
      def gather():
        try:
          return checks.gather_facts()
        except Exception as e:
          log.debug(f"facts for the guides: {e!r}")
          return None
      answer = await self.in_tab_worker(uid, gather, f"facts {uid}", "the facts of the cluster")
      facts = answer["result"] if answer and answer["done"] else None
    return {"name": cluster.name, "where": where, "facts": facts}

  async def about(self, uid=None):
    """About slurp, its facts (about.about_facts: in a thread): the tab the page shows (uid) as "active tab", the view
    as the web UI's"""
    from .. import about
    cluster = self.cluster(uid) if uid is not None else None
    return await asyncio.to_thread(about.about_facts, about.WEB_VIEW, cluster, False)

  async def update_info(self):
    """A newer slurp, as the app knows it now (update_snapshot)"""
    return await self.call(update_snapshot, self.app)

  async def update_check(self):
    """Check for updates from a page: PyPI asked now (in a thread) -> {"version": PyPI's newest (None: no answer),
    "newer": it is newer than this one (then known to the app: every page's ⬆), "said": what the page says when it
    is not (update.NO_ANSWER, update.newest_text), "severity"}"""
    version = await asyncio.to_thread(update.latest_version, 10, None, True)
    def found():
      if version and update.newer(version, update.current()):
        self.app.new_version = version
        self.app.update_changed()
        return True
      return False
    newer = await self.call(found)
    said = "" if newer else update.NO_ANSWER if not version else update.newest_text(version)
    return {"version": version, "newer": newer, "said": said, "severity": "warning" if not version else "information"}

  async def update_skip(self, version, by="", page=None):
    """Skip this version from a page (by: its web link; page: its client id): no reminder of it until a newer one (the
    config's update_skip), logged with who did it, told to the terminal and to every other page ("update")"""
    await self.call(self.app.skip_version, str(version), by or "", page)
