"""What a command in a pseudo terminal needs (the shells of the terminal pane and of a browser, the app under the session
holder, a shared terminal); light: the session holder imports it. CTTY: a python -c that makes the pty on its stdin the
controlling terminal of the command it runs"""

import os
import termios

CTTY = "import fcntl, os, sys, termios; fcntl.ioctl(0, termios.TIOCSCTTY, 0); os.execvp(sys.argv[1], sys.argv[1:])"

IUTF8 = 0x4000 # (of Linux and of macOS; Python's termios has a name for it from 3.13 on)

def openpty():
  """os.openpty() for one that is typed in: a program that leaves the line to the terminal (read, cat, a passphrase) loses a
  whole letter to a backspace, not the last byte of it; ssh tells the other side -> (master, slave)"""
  master, slave = os.openpty()
  try:
    mode = termios.tcgetattr(slave)
    mode[0] |= IUTF8
    termios.tcsetattr(slave, termios.TCSANOW, mode)
  except termios.error: # (a system without it)
    pass
  return master, slave
