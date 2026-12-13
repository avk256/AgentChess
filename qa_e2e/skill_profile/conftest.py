import os,uuid
from pathlib import Path
import pytest
from .helpers.task_selector import Catalogue
from .helpers.reporting import Check,render
from .helpers.isolation import verify_copy
from .prepare_catalogue import save_manifest
from ..pages.trainer import Trainer

@pytest.fixture(scope='session')
def sp_report_dir():
    folder=Path(os.environ.get('QA_SP_REPORT','reports/skill_profile'))/uuid.uuid4().hex[:12]
    folder.mkdir(parents=True);yield folder;render(folder)
    print(f'\nSkill profile report: {folder}')

@pytest.fixture(scope='session')
def catalogue(qa_url,qa_db,sp_report_dir):
    verify_copy(qa_db)
    c=Catalogue(qa_db);save_manifest(c,sp_report_dir)
    return c

@pytest.fixture
def sp(page,qa_url,qa_db,catalogue,request,sp_report_dir):
    # Version and dependency checks before registration; caller must start the QA server against QA_DB.
    r=page.request.get(qa_url+'/api/health');assert r.ok
    h=r.json();assert h['version']=='0.6.2.1' and h['python_chess'],h
    t=Trainer(page,qa_url,qa_db);t.open();t.register();t.tracking(True)
    d=t.api('/adaptive/skills/profile?skill_id=mate_1&difficulty=1&scope=first_move')
    assert d['source_watermark']['attempt_count']==0
    assert {k:d['parameters'][k] for k in ('alpha','beta','k','minimum','high_sample','medium','high')}==dict(alpha=2,beta=2,k=10,minimum=10,high_sample=30,medium=.6,high=.8)
    return t,catalogue,Check(t,request,sp_report_dir)
