"""Generate actual, legally replayed catalogue fixture set without writes to SQLite."""
import argparse,json
from pathlib import Path
from .helpers.task_selector import Catalogue

TARGETS={'A':45,'B':10,'C':5,'D':10,'E':10,'F':10,'G':10,'H':10,'I':5,'J':10}

def save_manifest(c,folder):
    folder.mkdir(parents=True,exist_ok=True);groups=c.manifest()
    (folder/'reference_tasks.json').write_text(json.dumps(groups,ensure_ascii=False,indent=2),encoding='utf-8')
    coverage={k:{'target':n,'actual':len(groups[k]),'shortfall':max(0,n-len(groups[k]))} for k,n in TARGETS.items()}
    (folder/'catalogue_coverage.json').write_text(json.dumps(coverage,ensure_ascii=False,indent=2),encoding='utf-8')
    return coverage

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True,type=Path);p.add_argument('--output',type=Path,default=Path('reports/skill_profile/catalogue'));a=p.parse_args()
    print(json.dumps(save_manifest(Catalogue(a.db.resolve(strict=True)),a.output),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
