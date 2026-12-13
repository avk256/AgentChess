"""Safety guard for the new suite; creates no users and writes no production data."""
import json,os
from pathlib import Path

def verify_copy(db):
    db=Path(db).resolve()
    assert os.environ.get('QA_CONFIRM')=='isolated-copy'
    assert os.environ.get('QA_DB'), 'Set QA_DB explicitly to the isolated SQLite copy'
    marker=db.with_suffix('.qa.json')
    assert marker.is_file(), 'Run scripts/prepare_skill_profile_qa.py to create the QA copy and marker'
    meta=json.loads(marker.read_text(encoding='utf-8'))
    assert meta['purpose']=='AgentChess skill profile E2E'
    assert Path(meta['target'])==db
    assert (meta['device'],meta['inode'])==(db.stat().st_dev,db.stat().st_ino), 'QA database was replaced; prepare a fresh copy'
    source=Path(meta['source'])
    assert not source.exists() or not source.samefile(db), 'QA database must not be the source'
    return meta
