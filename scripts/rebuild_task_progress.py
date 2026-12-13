import sys,sqlite3,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive.schema import rebuild
with sqlite3.connect(Path(os.environ.get('AGENTCHESS_DATA','data'))/'agentchess.sqlite3') as c:rebuild(c)
