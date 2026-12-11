"""The session holder and a web link through Tailscale (docs/remote/web-access.md): the address the app names (the
machine's name in the tailnet, a Tailscale Service's) is taken like a Cloudflare link's; one of plain HTTP (the
tailnet address: "https": false) gets the plain ticket, not the HTTPS one; an HTTPS one (tailscale serve) the
__Host- ticket. A holder in this process before the real web UI, a browser as plain requests."""
import pytest

from nicekit import browser, with_front

pytest.importorskip("nicegui")


def test_a_tailscale_links_address(check):
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      plain = {"Host": "box.tail1234.ts.net:41234"}
      async with s.get(base + f"/?token={h.web_token}", headers=plain) as r:
        check("a tailnet name before a link named it: refused", r.status == 421, r.status)
      token = (await front.command("web_link", link="TS", host="box.tail1234.ts.net", https=False))["token"]
      async with s.get(base + f"/?token={token}", headers=plain) as r:
        cookie = r.headers.get("Set-Cookie", "")
        check("the tailnet address (plain HTTP): taken; its ticket a plain one (the port's), not HTTPS's", r.status == 200
              and cookie.startswith("slurp_web_41234=") and "Secure" not in cookie, (r.status, cookie))
      check("…the holder knows it is plain HTTP", not h.https(type("R", (), {"headers": plain})())
            and h.allowed_host(plain["Host"]) and not h.cloudflare_host(plain["Host"]))
      token = (await front.command("web_link", link="SV", host="slurp.tail1234.ts.net"))["token"]
      served = {"Host": "slurp.tail1234.ts.net", "X-Forwarded-Proto": "https"}
      async with s.get(base + f"/?token={token}", headers=served) as r:
        cookie = r.headers.get("Set-Cookie", "")
        check("a Tailscale Service (tailscale serve, HTTPS): taken; the __Host- ticket", r.status == 200
              and cookie.startswith("__Host-slurp_web=") and "Secure" in cookie, (r.status, cookie))
  with_front(scenario)
