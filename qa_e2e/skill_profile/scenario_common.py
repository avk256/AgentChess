"""SP_E2E_01–33. Every test gets a fresh account; no fabricated attempts."""


import csv,io,json,os,sqlite3,uuid


from pathlib import Path


from datetime import datetime,timedelta,timezone


import pytest


from playwright.sync_api import expect


from .helpers.reference_model import Evidence,profile


from .helpers.chess_actions import play


from .helpers.database_inspector import attempts


from .helpers.profile_api import get,query,equal,BASE


from .helpers.profile_page import ProfilePage


from .helpers.user_factory import new_user


from ..pages.trainer import rows


FIXTURES=Path(__file__).resolve().parent/'fixtures'


def fixture(name):return json.loads((FIXTURES/name).read_text(encoding='utf-8'))


def ev(task,y=1,w=1):return Evidence(task['task_fingerprint'],y,w)


def diag(t):return t.api(BASE+'/diagnostics?limit=100')


def check_diag(t,total,included,**reasons):
    d=diag(t);assert (d['total'],d['included'],d['excluded'])==(total,included,total-included),d
    assert d['reasons']==reasons,d
    assert len(d['items'])==total
    return d


def tactical(c,topic,difficulty=None):return c.one(topic=topic,mate=None,difficulty=difficulty,scope='first_move',eligible=True)

