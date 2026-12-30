"""A cluster for tests of what slurp keeps there: its commands run here, with its home in a folder of the test"""
import os
import subprocess

from slurp.cluster import remote


class Cluster(remote.RemoteSSH):
  """down: what the next command gets instead of an answer. first: a folder whose programs are found before the others"""
  ready = True # (False: it cannot be reached)

  def __init__(self, home, name="daint", first=None):
    self.home, self.destination, self.first, self.down = str(home), name, first, None

  def request(self, requests, *args, **how):
    answers = []
    for argv, _, _, *given in requests:
      if self.down:
        answers.append(self.down)
        self.down = None
        continue
      env = dict(os.environ, d=self.home, PATH=f"{self.first}:{os.environ['PATH']}" if self.first else os.environ["PATH"])
      result = subprocess.run([str(a) for a in argv], input="".join(given).encode(), capture_output=True, env=env)
      answers.append((result.returncode, result.stdout, result.stderr))
    return answers
