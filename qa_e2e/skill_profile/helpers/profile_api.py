from urllib.parse import urlencode
import pytest

BASE='/adaptive/skills'
def query(skill='mate_1',scope='first_move',difficulty=1,**extra):
    return urlencode(dict(skill_id=skill,scope=scope,difficulty=difficulty,**extra))

def get(t,skill='mate_1',scope='first_move',difficulty=1,**extra):
    d=t.api(BASE+'/profile?'+query(skill,scope,difficulty,**extra));assert d['model_version']=='0.6.2.1'
    assert len(d['profile'])==1
    return d['profile'][0]

def equal(actual,expected):
    if isinstance(expected,(int,float)): return isinstance(actual,(int,float)) and actual==pytest.approx(expected,abs=1e-9,rel=0)
    return actual==expected
