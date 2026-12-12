"""Locate the two donated source packs (kept outside the repo)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import util


def vanilla(*p):
    return os.path.join(util.VANILLA, *p)


def clientpvp(*p):
    return os.path.join(util.CPVP, *p)


def noble(*p):
    return os.path.join(util.NOBLE, *p)


def have(p):
    return os.path.exists(p)
