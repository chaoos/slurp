"""What of an endpoint goes to a browser carries no password written into a URL (endpointview.without_password,
public), and the web UI's forms can tell such a URL (has_userinfo)"""
from slurp import endpointview as EV


def test_a_password_in_a_url_is_masked(check):
  for text, want in (
      ("https://me:s3cret@cloud.example.org/remote.php/dav", "https://me:***@cloud.example.org/remote.php/dav"),
      ("https://:s3cret@host/", "https://:***@host/"),
      ("https://me:p@ss:word@host:8443/x", "https://me:***@host:8443/x"), # (an @ in the password: to the last one before the path)
      ("couldn't list http://me:s3cret@a.example/x: 401; tried https://you:other@b.example too", "couldn't list http://me:***@a.example/x: 401; tried https://you:***@b.example too"),
      ("https://me@host/dav", "https://me@host/dav"), # (a user alone is no secret)
      ("https://host:8443/a@b", "https://host:8443/a@b"), # (a port, an @ in the path)
      ("https://host/x?to=a:b@c", "https://host/x?to=a:b@c"),
      ("//server/share as me", "//server/share as me"), ("eu-central-1 · bucket/prefix", "eu-central-1 · bucket/prefix"), ("", "")):
    check(f"{text[:40]!r}", EV.without_password(text) == want, EV.without_password(text))
  check("what is no text stays", EV.without_password(None) is None and EV.without_password(5) == 5)
  settings = {"url": "https://me:s3cret@host/dav", "vendor": "nextcloud", "user": "me", "more": ["https://a:b@c/", 5], "deep": {"endpoint": "http://k:v@minio:9000"}}
  shown = EV.public(settings)
  check("settings as they go to a browser: every text of them, a copy", shown == {"url": "https://me:***@host/dav", "vendor": "nextcloud", "user": "me",
        "more": ["https://a:***@c/", 5], "deep": {"endpoint": "http://k:***@minio:9000"}} and settings["url"] == "https://me:s3cret@host/dav"
        and shown["more"] is not settings["more"], shown)
  check("a URL that names a user or a password before its host (the web's forms refuse it)", EV.has_userinfo("https://me:s3cret@host/dav")
        and EV.has_userinfo(" https://me@host") and not EV.has_userinfo("https://host/a@b") and not EV.has_userinfo("https://host:8443/")
        and not EV.has_userinfo("") and not EV.has_userinfo(None))
