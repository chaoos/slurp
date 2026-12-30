# One slurp, several views

`slurp` does not run slurp in the terminal itself: it starts a small
*session holder* that runs slurp in the background (like tmux), and this
terminal shows it. Running `slurp` again (in another terminal, or after the
first one was closed or its SSH connection dropped) attaches to the same
slurp instead of starting another one; slurp keeps running until you quit it
(`q`). This holds after your last logout too: systemd removes the runtime
directory where slurp listens (`$XDG_RUNTIME_DIR`), and the running slurp makes
its socket there again within seconds of your next login (on Linux at once, when
a new `slurp` looks for it). `--new` starts a
separate one, `--no-holder` runs directly in the terminal as before (ending
with it).

**This slurp in your browser** (in the menu, `W`) shows this same slurp in a browser, from
anywhere: it starts a web view on `127.0.0.1` (a random port; nothing listens before you ask, unless a
[phone](phone.md) is signed in) and makes a *web
link* through the relay, like the links for shells and drives (relay, password or key, logins, expiry, Revoke,
listed in the connection window). The link only forwards to the web view: no shell, no files. Each web link has
an access token of its own, in its URL. On your machine:

```bash
ssh -L 8000:127.0.0.1:<port> -J <name>@ssh-j.com slurp@slurp   # (the link window has the exact command)
```

It asks for the link's password, then says that the tunnel is open and
shows the URL (`http://localhost:8000/?token=…`). Keep that window open while
you use the browser: it carries the connection (Ctrl-C or `q` there closes
it). The page needs the URL with the token every time: `http://localhost:8000`
alone is refused, and nothing a browser kept from an earlier visit opens it.

The URL opens **slurp's web UI** ([The web UI](web-ui.md)): a web page of this slurp, with its tabs, their job lists
and jobs, cancelling, and shells on the cluster, beside the terminal: both work at the same time, and so do several
browsers, each with its own view (no lock screen). Whoever has the URL can do all of that, as you can in the terminal. With
`/terminal` in place of `/` (`http://localhost:8000/terminal?token=…`) it opens the **terminal page** instead: this
very screen in the browser (see below). The web UI needs the Python package `nicegui` (`pip install "slurp-ui[web]"`);
without it `W` says so, and the URL opens the terminal page, as before.

**Through Cloudflare** (the relay *Cloudflare* in the setup panel, for web links only) there is nothing to do on your
side: slurp runs Cloudflare's tunnel client, `cloudflared`, which gets a random public address
(`https://<words>.trycloudflare.com`, a free *quick tunnel*, no account), and the link window shows it with the token:
open it in any browser, anywhere. No ssh, no password, no helper. The address is the key (whoever has it gets this
slurp), so keep it to yourself, prefer a short expiry and revoke the link when done (and look at the [phones](phone.md)
it let in: they stay). Cloudflare ends the HTTPS, so unlike an SSH relay it can read what passes. A quick tunnel has no
uptime guarantee; when it is lost slurp opens a new one, at a new address. slurp shows the address once it is in DNS (a
browser that asks too early would keep "no such name" for minutes). The first time, slurp asks, then downloads
`cloudflared` (about 40 MB, from Cloudflare's releases on GitHub) into `~/.local/share/slurp/bin` (the link window shows
*downloading cloudflared* and *installing cloudflared*), unless one is on `PATH` or the config names one
(`"cloudflared": "/path/to/cloudflared"`). It uses HTTP/2 over TCP (port 7844), as QUIC (UDP) is often blocked: on Alps
(daint) it is. The web links remember their relay apart from shells and drives (`link_relay_web`).

**On the same machine** (the relay *same machine*, for web links only), when the browser runs on the machine slurp
runs on (your desktop or laptop): the link is the web view's own address, `http://localhost:<port>/?token=…`. No ssh,
no password, no relay, and nothing else listens. Made in the terminal, slurp opens it at once in a browser of the
desktop there (`xdg-open`, `open` on macOS; never a browser in the terminal: without a display it says so, and the
address is in the link window to copy); the link window's **Open** opens it again (in the web UI: in a new tab of that
browser). The address with its token is the key: whoever on that machine has it gets this slurp (localhost is the
whole machine's, other users' too), until you revoke the link or it expires (a [phone](phone.md) let in through it stays
signed in). Elsewhere, such as your own computer while slurp runs on a cluster, the address leads nowhere: take *direct*
or a relay.

**Through Tailscale** (the relay *Tailscale*), when the machine slurp runs on is in your tailnet (Tailscale installed
and logged in there; you install it, slurp does not, and without it the setup panel says how): the link window shows an
address in your tailnet with the token, to open in a browser on one of your devices in it. No ssh, no password, no
helper; only devices of your tailnet reach it (and those its access rules let in), and no third party sees what
passes. A web link takes one of three ways, the first that works unless you choose one (**Way** in the setup panel):

- **a Tailscale Service** (`https://<service>.<tailnet>.ts.net/`): one the machine may host (your tailnet's admin
  defined it and approved the machine) that has no configuration yet. slurp configures it for the link (`tailscale
  serve --service=svc:<name>`) and clears it when the link ends; a slurp that crashed clears it at its next start. A
  service with a configuration slurp did not make is never touched. Its address stays the same from link to link.
- **this machine's name** (`https://<machine>.<tailnet>.ts.net:<port>/`): `tailscale serve` in the foreground, at a
  free port, as long as the link lasts (Tailscale drops it when it ends, also if slurp is killed). It needs you to be
  Tailscale's operator on that machine (`sudo tailscale set --operator=$USER`) and HTTPS certificates in your tailnet.
- **this machine's tailnet address** (`http://<machine>.<tailnet>.ts.net:<port>/`): slurp listens on the machine's
  tailnet address and passes what comes to the web view. Nothing else is needed; plain HTTP, inside WireGuard.

The setup panel shows which ways work on the machine and why the others do not. As with Cloudflare, the address with
its token is the key: whoever in your tailnet has it gets this slurp, until you revoke the link or it expires (a
[phone](phone.md) let in through it stays signed in).

The terminal page is another view of the same slurp (textual-serve's page, a
terminal). **One view is active at a time**: its keys and mouse go to slurp,
and the screen takes its size. The others show a lock screen: who is active
(the terminal on which host, or which browser), since when, idle for how
long, its size, whether it is still connected, and the web links. **Take
over** (Enter, or a click) asks "are you sure?" and makes this view the
active one; the other one gets the lock screen, saying who took over.
**Watch** (`w`) shows the screen live and read only instead of the lock
screen, **Detach** (`d`) closes the view (slurp goes on). When the active view
goes away (a browser tab closed, a terminal gone), another one becomes active
by itself. Quitting asks when other views are attached, or the web UI is open in a browser, and closes them all.
When a web link ends, the title bar counts down to it (⏱, left of **?**; a click
opens the link): when its time limit ends (then it ends with its browsers: one that is
open loses slurp at once (the web UI says "Session ended."), a reload gets nothing), or when its relay
ends the tunnel (the free pinggy relay keeps one for an hour, then a new address).
Five minutes before, slurp warns: a time limit can be extended right there
(**Extend lifetime…**: 1 hour up to a week); the relay's hour cannot (a relay without one, Cloudflare or your own,
avoids it).

A web link that ends (revoked, or its time limit) ends for good: its open pages say "Session ended.", its token
opens nothing any more, by whatever way someone reaches the port on the machine slurp runs on (another user of a login node, an
`ssh -L` of one's own), and it cannot be extended any more (make a new one). A page of the web UI that loses slurp
without being told (its link got a new address, its connection is down) says at once that slurp is not reachable, and
after a minute what may be wrong.

When no web link is left (revoked, expired) and no [phone](phone.md) is signed in, the web view stops listening.
In the connection window's Links, the session of the browser you are on is
marked **◀ this view**. Disconnecting it, or revoking its link, warns first
that this ends the very view you are using. The web UI has the same in a page ([Links](web-ui.md#links)): the
countdown and the warning, a web link's setup and window, the list; there the link a page came through is marked
**◀ this page**, and a web link's row counts the pages of the web UI open through it.

`--serve` ([Browser access](../remote/browser.md)) is different: every browser tab gets its own new slurp.

## How a browser gets in

The web view is the session holder's (on `127.0.0.1`, reached through the web links). The web UI runs in the app (the
slurp that holds the tabs and their connections), on a Unix socket in a directory only you can enter
(`/tmp/slurp-<uid>`): nobody else on the machine connects to it, while a port of `127.0.0.1` is open to every user of
a login node. Only the holder does, and it passes a browser's requests on to it once they passed its checks (the web
UI's own code, the same for everyone, to anyone who reaches the holder):

- **The page needs the token of a live web link in its URL, every time.** The token is not passed on to the web UI,
  and the page it opens does not have it. A link's window in the web UI ([Links](web-ui.md#links)) shows a link's
  password and the token of a web link's URL as dots: they are no text in the page. Only **Copy** and **Open on my
  computer** send the real one to the browser that clicked: Copy for its clipboard, Open on my computer as the
  helper's link (a web link's has its token), which that browser hands to the slurp helper and shows nowhere. What
  they send travels the way the page does: through an SSH web link only that browser and slurp can read it; a page
  that came through a Cloudflare link says that Cloudflare carries what Copy and Open on my computer send, and can
  read it (it ends the HTTPS). A web link's token opens nothing once the link ended. (Before the first web link, or the
  phones' way in, is made, the web view's first token does; it is never shown.)
- **Then a ticket for this browser** (a cookie, `slurp_web_<port>`, over HTTPS `__Host-slurp_web`, with the port if it
  is not 443: HttpOnly, SameSite=Strict, no expiry date), for that link, shared by the browser's tabs. It is live until
  the page's socket opens (5 minutes at most: a slow relay), while one of its sockets is open, and 5 minutes after the
  last one closed: a page that was away (a locked phone, a computer that slept, a network that changed) goes on where it
  was. After that it opens nothing: a browser that comes back loads the page again, with the URL's token. The end of its
  link ends it at once, with the pages it opened, also those that are away.
- **A phone that is signed in** ([Open on a phone](phone.md)) needs no token in the URL: it has a key of its own, in a
  cookie (`__Host-slurp_phone`: HttpOnly, SameSite=Strict, HTTPS only, 400 days) that slurp gives it once its number was
  typed, and keeps as a hash. It is taken only at the phones' own address (the machine's name in the tailnet, its port,
  HTTPS), and opens the web UI, not the terminal page. With it the phone gets a ticket as above; all that follows holds
  for a phone as for a web link. Without a key that address answers with the page that shows a number and with what is
  the same for everyone (slurp's icons and fonts, what makes an app of it, the code of the web UI and of the terminal
  page), and with nothing else, unless the URL has the token of a live web link: with it slurp opens there as at the
  link's own address. An SSH link's token opens it there too, without the link's password. Only devices of your tailnet
  reach that address (and those its access rules let in).
- **The page's socket** (socket.io, a websocket only) needs the ticket and the page's own address (its Origin): a
  page of another site, or on another port of localhost, cannot use it (nor the terminal page's). The web UI's own
  code (NiceGUI's files, of its version) needs no ticket (those who have none get 40 files at a time, all together);
  files of a browser's (downloads, uploads) do. A socket that
  was still connecting when its link ended is not let through. A file downloaded from a directory (**Download**) is
  fetched with the ticket too (GET only), by a key made for the page that asked: once, within six minutes, through that
  page's web link. It is streamed from the cluster and kept nowhere on the way.
- **Only this slurp's addresses**: `localhost` and IP addresses (any port: a tunnel's local end), and the address of
  its Cloudflare and Tailscale links and of the phones. A page of another site whose name was pointed at `127.0.0.1`
  after it loaded (DNS rebinding) does not reach a web link's tunnel in your browser. This holds for the terminal page
  too: a name of your own for `localhost` (an `/etc/hosts` alias) does not open it.
- **Connections that say nothing take nobody's place.** Anyone who reaches the port can open them, so the web view has
  400 at a time at most (about 100 where a program may have only 256 open files, as in a Mac's Terminal). When all are
  taken, one goes that showed no token, ticket or key: the one that has been silent the longest (two, when slurp can open
  no more files). Pages, downloads and terminals stay. A connection that asks for nothing is closed after 100 seconds.
- Which link a request came through only the holder says (a browser cannot say it instead), and the web UI gets no
  cookies. HTTPS is what the holder sees: a Cloudflare link's address, or what cloudflared says (a phone's address is
  always HTTPS). Nothing of it is cached on the way (Cloudflare's edge), but NiceGUI's own code, privately.
- The web links' tokens come from the holder, which the app asks over a connection of its own (with a key the holder
  gives it as it starts): a slurp started in a shell of slurp cannot make, end or stop them. When that connection ends
  (the app is gone), the web view stops.

The terminal page (`/terminal`) keeps its own rules: a ticket per page load, good for its one connection. Its files
(its scripts, slurp's icons and its font, Roboto Mono, which comes with slurp) need none, and come from the holder
only: the page asks no one else for anything.

Whoever has a link's URL (and, for an SSH relay, its password) gets this slurp, with its shells: revoke ends the
access, and the web UI's own shells of the browsers that came through the link, not what else was started through it.
They can also let in a phone of your tailnet with it ([Open on a phone](phone.md)). That phone has a key of its own and
**stays signed in after the link ended**, revoked or by its time limit, until you **Remove** it: the question of
**Revoke** names the phones let in through the link, and **Phones signed in** says of each by which link, or by
which phone, it was let in.
