
import os, sys


class Setup:
    def __init__(self, hidden=False):
        self.Hidden = hidden

    def RestartScript(self):
        os.execl(sys.executable, sys.executable, *sys.argv)

