"""The endpoints as data, for both frontends (the TUI: EndpointsScreen and NewEndpointScreen in
ui/screens/transfers.py, ui/screens/endpoint.py, rclone_form.py and globus.py; the web UI: web/endpoints.py and
web/endpoint_forms.py): their list, an endpoint's window, the forms of the kinds and the Globus login, what their
actions ask and refuse. An endpoint's state with its mark is in transferview.py (the transfers show it too). No
Textual, no Rich."""

import re


# ---- what of an endpoint goes to a browser (the foundation's part of this module: the app's snapshot is made with
# it, ui/webcore_transfers.py; the list, the window and the forms follow below)
USERINFO = re.compile(r"(\b[A-Za-z][A-Za-z0-9+.-]*://[^/?#@\s:]*:)[^/?#\s]*@") # (scheme://user:password@, to the last @ before the path)

def without_password(text):
  """A text with the password of a URL's user part masked (https://me:secret@host/dav -> https://me:***@host/dav),
  in every URL in it: an address, a setting or a message that goes to a browser carries none"""
  return USERINFO.sub(r"\1***@", text) if isinstance(text, str) else text

def has_userinfo(url):
  """Does a URL name a user or a password before its host (https://me:secret@host, https://me@host)? The web UI's
  forms refuse such a URL: the user and the password have their own fields, and the password goes to the keyring"""
  return bool(re.match(r"\s*[A-Za-z][A-Za-z0-9+.-]*://[^/?#]*@", url or ""))

def public(value):
  """Settings (or any plain data of an endpoint) as they go to a browser: each text without_password, a copy"""
  if isinstance(value, dict):
    return {key: public(v) for key, v in value.items()}
  if isinstance(value, (list, tuple)):
    return type(value)(public(v) for v in value)
  return without_password(value)
