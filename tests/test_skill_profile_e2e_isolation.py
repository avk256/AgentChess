import sqlite3,importlib.util,json
from pathlib import Path
import pytest
from qa_e2e.skill_profile.helpers.isolation import verify_copy

spec=importlib.util.spec_from_file_location('prepare_qa',Path(__file__).resolve().parents[1]/'scripts/prepare_skill_profile_qa.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def test_isolated_copy(tmp_path,monkeypatch):
    src=tmp_path/'source.sqlite3';dst=tmp_path/'qa'/'agentchess.sqlite3'
    with sqlite3.connect(src) as c:
        for t in ('skills','task_skills','attempt_skill_snapshots','task_attempts','exercise_fingerprints'):
            c.execute(f'CREATE TABLE {t}(id INTEGER PRIMARY KEY)')
        c.execute('INSERT INTO task_attempts VALUES(1)')
    before=src.read_bytes();module.prepare(src,dst)
    monkeypatch.setenv('QA_CONFIRM','isolated-copy');monkeypatch.setenv('QA_DB',str(dst))
    verify_copy(dst)
    assert src.read_bytes()==before
    with sqlite3.connect(dst) as c:c.execute('INSERT INTO task_attempts VALUES(2)')
    with sqlite3.connect(src) as c:assert c.execute('SELECT count(*) FROM task_attempts').fetchone()[0]==1
    with pytest.raises(ValueError):module.prepare(src,dst)
    with pytest.raises(AssertionError):verify_copy(src)
    assert src.read_bytes()==before


def test_unmigrated_source_refused(tmp_path):
    src=tmp_path/'old.sqlite3';dst=tmp_path/'qa'/'agentchess.sqlite3'
    with sqlite3.connect(src) as c:c.execute('CREATE TABLE users(id INTEGER)')
    with pytest.raises(ValueError,match='migrated'):module.prepare(src,dst)
    assert not dst.exists() and not dst.with_suffix('.qa.json').exists()
