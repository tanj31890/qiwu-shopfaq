"""Publish the existing verified-choice workflow with automatic suggestions disabled."""

from pathlib import Path
import sys

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(WORK/'v159-model'))
import route


def respond(turns, menu, roles):
    first = route.respond(turns,menu,roles)
    return {**first,'suggested_field':None}


def choose(turns, menu, roles, picked):
    return route.choose(turns,menu,roles,picked)
