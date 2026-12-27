# slurp on your phone

**Open on a phone…** (in the ☰ menu, in the terminal and in the web UI) lets your phone in to this slurp: the
[web UI](web-ui.md), [laid out for its screen](web-ui.md#on-a-phone), with the tabs, jobs, files and shells of the slurp
that runs on your computer or login node. The way there is [Tailscale](https://tailscale.com), your own private network
(your *tailnet*, as Tailscale calls it): nothing of slurp is reachable from the internet. A phone let in once stays
signed in: it opens slurp by its address, without a link or a password.

## What it needs

Once:

- **On the machine slurp runs on**: Tailscale, installed and logged in (`sudo tailscale up`), and the web UI's package
  (`pip install "slurp-ui[web]"`). slurp installs and configures nothing of Tailscale itself.
- **You as Tailscale's operator there**, on a Mac too: `sudo tailscale set --operator=$USER`, so that slurp may use
  `tailscale serve` without root. (On a Mac the command may be in the app only:
  `/Applications/Tailscale.app/Contents/MacOS/Tailscale` in place of `tailscale`.)
- **MagicDNS and HTTPS certificates in your tailnet**: in Tailscale's admin console under *DNS*. The certificates make
  the names of the machine and of your tailnet public: each is written to public logs (certificate transparency), where
  anyone can read that `<machine>.<tailnet>.ts.net` exists. They cannot reach it. If the machine's name says too much,
  rename it in Tailscale first.
- **On the phone**: the Tailscale app, logged in to the same tailnet and switched on.

If something of Tailscale is missing on the machine, the window says what, and has the command to copy where one is all
it takes. A slurp started with `--no-holder` or `--serve`, or inside a shell of slurp, lets no phone in.

## Let a phone in

1. **Open on a phone…**, in the terminal (24 lines high, for the QR code) or in a browser that has the web UI open.
2. Scan the QR code with the phone's camera and open the link; then tap **Open slurp** there. The phone shows a number
   of four digits.
3. Type the number in the window. The phone opens slurp.

The first time it can take some seconds: Tailscale gets the certificate then. On an iPhone take the Camera app, not the
Code Scanner of the Control Centre: that one opens the link in a window of its own, which forgets the phone when it is
closed.

A code is good for two minutes and for one phone, and lets nobody in by itself: whoever stands behind you can scan it
too. Only the number does. So type only the number that your own phone shows; after three wrong ones the phones that
wait begin again. The number is good for two minutes too. **Copy link** copies what the code says, to send it to the
phone.

**Without the camera**: open the address under the code (`https://<machine>.<tailnet>.ts.net:8500`) in the phone's
browser. It shows its number at once.

You can also let in a second phone from the first one, or from any browser on a [web link](web-access.md): whoever has
such a link can do that too. slurp keeps by whom each was let in (**Phones signed in** says it). When a phone is let in
or removed, the terminal and every browser that shows slurp say so for ten seconds.

## Afterwards

Open the address again (make a bookmark of it): the phone is signed in, also after slurp was quit and started again.
While a phone is signed in, slurp opens its way in by itself when it starts, and a page left open on the phone comes
back by itself. A phone that does not open slurp for 400 days must be let in again (its browser forgets its key then),
and so must one whose browser data you delete, or a private window you close. slurp itself ends no key: **Remove** the
old entry.

Lock the phone, or go to another app, and come back within 5 minutes: the page goes on where it was. Later slurp loads
it anew, still signed in: the tabs are there, but not the subtabs you opened, what you typed in forms, nor its shells,
unless *Browser shells* in Options keeps them. Edits of a script that you did not save are shown first, to copy
([A page that was away](web-ui.md#a-page-that-was-away)). A phone may also throw a page away, to save memory. Then slurp
opens anew as soon as you are back, with its shells, but such edits are gone: save a script before you leave the page.

Only one slurp on a machine lets phones in: the first one. When it ends, another one that runs there takes over.

## An icon on the home screen

With an icon slurp opens as an app, in a window of its own, without the browser's bars:

- **iPhone, iPad**: open slurp in Safari, then **Share**, **Add to Home Screen**. The icon's window does not share
  Safari's sign-in: opened the first time it shows a number, to type in **Open on a phone…** once more. It has its own
  entry there (*iPhone, Home Screen*).
- **Android**: in Chrome, **⋮**, **Add to Home screen**. It is signed in already.

While slurp cannot be reached, that window (and a tab of the phone's browser) shows *slurp is not reachable*, with what
to look at, and opens slurp by itself once it answers. One that has shown neither slurp nor a number yet shows the
browser's own error.

## What a phone can do

All that you can do in the web UI: cancel jobs, submit scripts, open files, use a shell on the cluster, make links, let
in other phones. There is no phone that may only look. So lock your phone, and remove one you no longer have.

Who else can come in:

- Anyone in your tailnet who reaches the machine (your tailnet's access rules decide that) sees the page that shows a
  number, and may ask for one. No more, until you type it. If several people share the tailnet, look at the name in the
  window (*iPhone, Safari scanned it*), and type no number that somebody else tells you.
- Nobody from the internet: slurp answers nothing that comes through Tailscale's Funnel.
- **Another service of the same machine**, served by `tailscale serve` at the same name with another port, gets the
  phone's key when you open it on that phone: browsers tell sites apart by their port, but not their cookies. Whoever
  runs that service could open slurp with it. So let no phone in on a machine where somebody you do not trust runs one.
  (A [Tailscale Service](web-access.md) has a name of its own, and does not get it.)

## Remove a phone

**Phones signed in**, in the same window, says of each phone since when it is signed in, when it was seen last, and by
whom it was let in (nothing is said of one let in at slurp's terminal). **Remove** signs it out at once: its pages say
"Session ended.", its downloads and its shells end, its key opens nothing any more. The question names what else to look
at if you lost the phone:

- the phones that were let in through it (they stay signed in: remove them too);
- the links that were made on it and are still open (revoke them in [Links](web-ui.md#links));
- other entries that may be the same phone: each of its browsers signs in for itself.

What it started goes on: jobs, and the transfers of this slurp.

The other way round, a phone that was let in through a web link stays signed in when that link ends. **Revoke** of the
link names such phones; when its time runs out, nothing does: look here for *let in by web link …*, and for the phones
that those let in.

## What is kept, and where

| | |
|---|---|
| The phone's key | on the phone, in a cookie that no page can read (`__Host-slurp_phone`), for 400 days since it opened slurp last |
| The phones signed in | `~/.local/state/slurp/phones-<machine>.json`: name, when and by whom let in, seen last, a hash of the key |
| The port of their address | `"phone_port"` in `~/.config/slurp/config.json`, so that the address stays |
| Who was let in and removed | `~/.local/state/slurp/links.log` |

Nobody can sign in with what is in these files. The phones and the port are kept for each machine by its name (a Mac's:
by its hardware's id, as its name changes with the network), as login nodes often share a home. If the machine gets
another name, let the phones in again.

## When slurp listens

- **No phone signed in**: nothing listens and nothing is asked of Tailscale, until you open the window; then until two
  and a half minutes after you closed it.
- **While a phone is signed in**: from slurp's start to its end. The web view listens on `127.0.0.1` at a random port,
  as for a [web link](web-access.md#how-a-browser-gets-in), and `tailscale serve`, a process of slurp's, passes on to it
  what comes to the machine's name at a port from 8500 to 8519. It ends with slurp, also if slurp is killed; Tailscale
  keeps no configuration of it. The [URL of a web link](web-access.md#how-a-browser-gets-in) opens slurp at this address
  too, while that link is open.

To have nothing listen again, remove the phones.

**Another port**: the port of the address stays the same as long as it is free. If another program has taken it with
`tailscale serve`, that program answers there, and gets the key of each phone that opens slurp's address or has a page
of slurp's open (see [What a phone can do](#what-a-phone-can-do)). slurp tries again, each minute at least, and the
window says why; after three tries it has **Another port**, which takes the next free one. The phones stay signed in,
but must open the new address; delete the old bookmark, it leads to that program. An icon on the home screen must be
made again; on an iPhone it then asks for a number once more.

## If it does not open

- *slurp is not reachable*, no such address, or a page that does not come: slurp does not run on the computer (start it:
  its way in is open some seconds later), Tailscale is switched off on the phone (a VPN of another app switches it off)
  or on the computer, or the computer sleeps. If no phone is signed in any more, nothing answers either: open the window
  **Open on a phone…** on the computer first.
- *Your computer answers, but slurp is not ready yet*, or *502 Bad Gateway*: slurp has just started there. Wait some
  seconds; if it stays so, look at **Open on a phone…** on the computer.
- The phone asks for a number again: it was removed, or its browser's data were deleted.

slurp sends no notifications to a phone: what happens is shown when you open it.
