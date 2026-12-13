import sqlite3,sys
import pytest
from contextlib import closing
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive.schema import migrate
from adaptive import runtime

@pytest.mark.parametrize("storage", ["memory", "sqlite_disk"])
def test_migration_and_temporary_storage(tmp_path, storage):
 source=Path(__file__).resolve().parents[1]/'data'/'agentchess.sqlite3'
 db=tmp_path/'copy.sqlite3'
 if not source.exists():pytest.skip('Local working database not available')
 with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(db)) as c:src.backup(c)
 with sqlite3.connect(db) as c:
  c.row_factory=sqlite3.Row
  before={t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('users','cdb_records','cdb_exercises','exercise_sessions','attempts','games','stockfish_solutions')}
  migrate(c);migrate(c)
  assert c.execute('SELECT count(*) FROM task_attempts').fetchone()[0]==before['exercise_sessions']
  assert c.execute('SELECT count(*) FROM exercise_fingerprints').fetchone()[0]==before['cdb_exercises']
  assert before=={t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in before}
  uid=c.execute('SELECT id FROM users LIMIT 1').fetchone()[0]
  snapshot={t:c.execute('SELECT * FROM '+t).fetchall() for t in runtime.TABLES}
  from adaptive.temporary_store import TemporaryStore, Settings
  store=TemporaryStore(db,Settings(storage,tmp_path/'private'/'free.sqlite3'))
  ctx=runtime.workspace.set(store.acquire(uid))
  try:
   with runtime.connect(db) as ram:
    assert ram.execute('SELECT count(*) FROM exercise_sessions').fetchone()[0]==0
    ram.execute('INSERT INTO attempts(user_id,move) VALUES(?,?)',(uid,'test'))
  finally:runtime.workspace.reset(ctx);store.close()
  assert snapshot=={t:c.execute('SELECT * FROM '+t).fetchall() for t in runtime.TABLES}
