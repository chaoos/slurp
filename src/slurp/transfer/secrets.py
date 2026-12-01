"""Secrets of endpoints (keys, passwords, tokens): only in the OS keyring (Secret Service, Keychain, Windows Credential
Manager), never in a file of slurp, a log, a command line or a message.

Each is under the service "slurp", as "endpoint:<id>:<name>"; the Globus login (one per user, for every collection) as
"globus:refresh_token". Without a working keyring the kinds that need secrets cannot be made (available() says why).

What the views show of it every second (is a secret there? is there a Globus login?) is read once and kept (kept):
each read is a round trip to the keyring's service, and a locked keyring may block. An answer made while the keyring
refused a read (a locked one) is kept only for a few seconds: unlocked, it is seen without a Reload."""

import time

SERVICE = "slurp"
NO_KEYRING = "needs a keyring (Secret Service, Keychain or Windows Credential Manager): there is none on the machine slurp runs on"

def _keyring():
  try:
    import keyring
  except ImportError:
    return None
  return keyring

def available():
  """(True, "") where a keyring works; else (False, why)"""
  keyring = _keyring()
  if keyring is None:
    return False, NO_KEYRING + " (the Python package keyring is not installed: pip install \"slurp[transfers]\")"
  try:
    backend = keyring.get_keyring()
  except Exception as e: # (a broken backend configuration)
    return False, f"{NO_KEYRING} ({e})"
  name = f"{type(backend).__module__}.{type(backend).__name__}"
  if name.startswith(("keyring.backends.fail", "keyring.backends.null")) or getattr(backend, "priority", 1) <= 0:
    return False, NO_KEYRING
  return True, ""

# ---- what was read of it, kept until it may no longer hold
changes = 0  # counts when it may no longer hold: slurp wrote to the keyring (put, delete), a Reload (forget), another keyring
_seen = None # (the keyring it was read from)
refused = 0  # counts the reads the keyring refused (get: locked, broken): an answer made of one is no "not there"
REFUSED_FOR = 5 # seconds such an answer is kept (not every second: a locked keyring may ask the user, or block)

def forget():
  """What was read from the keyring is read again when it is asked for next (Reload; slurp wrote to it: before the
  write and after it, a write from a thread takes a while and the views read meanwhile)"""
  global changes
  changes += 1

def generation():
  global changes, _seen
  keyring = _keyring()
  try:
    backend = keyring.get_keyring() if keyring is not None else None
  except Exception:
    backend = None
  if backend is not _seen:
    _seen, changes = backend, changes + 1
  return changes

def kept(holder, name, ask):
  """ask()'s answer (what the keyring has), kept in holder (a dict) under name until it may no longer hold (one made
  while the keyring refused a read: for a few seconds)"""
  now = generation()
  found = holder.get(name)
  if found is not None and found[0] == now and (found[2] is None or time.monotonic() < found[2]):
    return found[1]
  before = refused
  value = ask()
  holder[name] = (now, value, None if refused == before else time.monotonic() + REFUSED_FOR)
  return value

def user(eid, name):
  return f"endpoint:{eid}:{name}"

def read(username):
  """A secret, and whether the keyring could be read -> (it, "": None: not there, or no keyring), or (None, the kind
  of the keyring's refusal: locked, broken: whether it is there is not known)"""
  keyring = _keyring()
  if keyring is None:
    return None, ""
  try:
    return keyring.get_password(SERVICE, username), ""
  except Exception as e: # (a locked or broken keyring; the reason's words are not the secret's business)
    global refused
    refused += 1
    return None, type(e).__name__

def get(username):
  """A secret (None: not there, no keyring, or a keyring that refused the read: as if it were not there; read says
  which)"""
  return read(username)[0]

def put(username, value):
  """Store a secret (raises RuntimeError with the reason if the keyring refuses)"""
  ok, why = available()
  if not ok:
    raise RuntimeError(why)
  forget()
  try:
    _keyring().set_password(SERVICE, username, value)
  except Exception as e:
    raise RuntimeError(f"the keyring refused it: {type(e).__name__}") from None
  finally:
    forget() # (also after: what a view read while it was written is of before)

def delete(username):
  keyring = _keyring()
  if keyring is None:
    return
  forget()
  try:
    keyring.delete_password(SERVICE, username)
  except Exception: # (not there)
    pass
  finally:
    forget() # (also after: as put)

def missing(definition):
  """The names of the secrets an endpoint needs that the keyring does not have"""
  return [n for n in definition.secrets if get(user(definition.id, n)) is None]
