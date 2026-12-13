#!/usr/bin/env python3
"""Create a fresh SQLite QA copy and isolation marker. Never overwrite files."""
import argparse,json,sqlite3,os
from pathlib import Path
from contextlib import closing
from datetime import datetime,timezone

def prepare(source,target):
    source=source.resolve(strict=True);target=target.resolve();marker=target.with_suffix('.qa.json')
    if not source.is_file() or source==target or target.exists() or marker.exists():raise ValueError('Source must exist; target and marker must be new and distinct')
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb'):pass
    try:
        os.chmod(target,0o600)
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=30)) as src, closing(sqlite3.connect(target,timeout=30)) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Failed integrity check')
            if dst.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Failed foreign key check')
            tables={r[0] for r in dst.execute('SELECT name FROM sqlite_master WHERE type=\'table\'')}
            if not {'skills','task_skills','attempt_skill_snapshots','task_attempts','exercise_fingerprints'}<=tables:raise ValueError('Source must already be migrated to AgentChess 0.6.2')
        meta=dict(purpose='AgentChess skill profile E2E',source=str(source),target=str(target),device=target.stat().st_dev,inode=target.stat().st_ino,created_at=datetime.now(timezone.utc).isoformat())
        with marker.open('x',encoding='utf-8') as f:json.dump(meta,f,indent=2)
        os.chmod(marker,0o600)
        return meta
    except BaseException:
        target.unlink(missing_ok=True)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--target',required=True,type=Path);a=p.parse_args()
    print(json.dumps(prepare(a.source,a.target),indent=2))
if __name__=='__main__':main()
