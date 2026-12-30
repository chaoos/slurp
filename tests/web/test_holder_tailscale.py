"""The session holder and a web link through Tailscale (docs/remote/web-access.md): the address the app names (the
machine's name in the tailnet, a Tailscale Service's) is taken like a Cloudflare link's; one of plain HTTP (the
tailnet address: "https": false) gets the plain ticket, not the HTTPS one; an HTTPS one (tailscale serve) the
__Host- ticket; one machine's name may have both, at two ports. A holder in this process before the real web UI, a browser as plain requests."""
import pytest
from multidict import CIMultiDict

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


def test_two_links_of_one_name(check):
  """A web link by the machine's name (HTTPS, tailscale serve) and one by its tailnet address (plain HTTP) have the same
  name: each has its own port, and the plain one is not taken for HTTPS (its ticket would be a Secure cookie, which a
  browser drops over HTTP: the page loads, and never opens)"""
  async def scenario(front):
    h, base = front.holder, front.base
    async with browser() as s:
      https = (await front.command("web_link", link="NAME", host="box.tail1234.ts.net", port=8443))["token"]
      plain = (await front.command("web_link", link="ADDR", host="box.tail1234.ts.net", port=41234, https=False))["token"]
      async with s.get(base + f"/?token={plain}", headers={"Host": "box.tail1234.ts.net:41234"}) as r:
        cookie = r.headers.get("Set-Cookie", "")
        check("the plain one: a ticket the browser keeps", r.status == 200 and cookie.startswith("slurp_web_41234=") and "Secure" not in cookie, cookie)
      async with s.get(base + f"/?token={https}", headers={"Host": "box.tail1234.ts.net:8443"}) as r:
        cookie = r.headers.get("Set-Cookie", "")
        check("the one of HTTPS: HTTPS's ticket", r.status == 200 and cookie.startswith("__Host-slurp_web_8443=") and "Secure" in cookie, cookie)
      check("a page of the plain one, its Origin of http: of this address", h.same_origin(type("R", (), {
        "headers": {"Host": "box.tail1234.ts.net:41234", "Origin": "http://box.tail1234.ts.net:41234"}})()))
  with_front(scenario)


def test_two_links_open_in_one_browser(check):
  """Two web links at two HTTPS ports of the machine's name, open in one browser, keep a ticket each: with one name for
  both, the page opened last took the other's away, which was refused at its next connection"""
  async def scenario(front):
    base = front.base
    async with browser() as s:
      tickets = {}
      for link, port in (("A", 8443), ("B", 8444)):
        token = (await front.command("web_link", link=link, host="box.tail1234.ts.net", port=port))["token"]
        async with s.get(base + f"/?token={token}", headers={"Host": f"box.tail1234.ts.net:{port}"}) as r:
          name, _, value = r.headers.get("Set-Cookie", "").split(";")[0].partition("=")
          tickets[name] = value
      check("a ticket for each port", sorted(tickets) == ["__Host-slurp_web_8443", "__Host-slurp_web_8444"], sorted(tickets))
      cookies = "; ".join(f"{k}={v}" for k, v in tickets.items())
      for link, port in (("A", 8443), ("B", 8444)):
        host = f"box.tail1234.ts.net:{port}"
        ticket = front.holder.web_ticket(type("R", (), {"headers": CIMultiDict({"Host": host, "Cookie": cookies})})())
        check(f"the one at {port}: its own link's", ticket is not None and ticket.link == link, ticket and ticket.link)
  with_front(scenario)
