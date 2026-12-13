"""Read-only catalogue selection. Validate legal lines independently with python-chess."""
import json,hashlib
from collections import defaultdict
from ...pages.trainer import rows

SQL='''SELECT e.*,r.mainline_json,r.tree_json AS source_tree_json,r.original_id,r.source_id,f.task_fingerprint,f.position_hash,f.fingerprint_version
FROM cdb_exercises e JOIN cdb_records r ON r.id=e.record_id
JOIN exercise_fingerprints f ON f.exercise_id=e.id ORDER BY e.id'''

class Catalogue:
    def __init__(self, db):
        import chess
        self.tasks=[]; self.by_id={}; self.db=db
        self.labels=defaultdict(list)
        for label in rows(db,"SELECT exercise_id,skill_id,weight,activity_type,mapping_source FROM task_skills WHERE status='mapped' AND taxonomy_version='1' ORDER BY exercise_id,skill_id"):
            self.labels[label['exercise_id']].append(label)
        aliases=rows(db,'SELECT old_fingerprint,new_fingerprint FROM exercise_fingerprint_aliases')
        affected={v for a in aliases for v in a.values()}
        for x in rows(db,SQL):
            if any(l['mapping_source'].startswith('qa_fixture:') for l in self.labels[x['id']]): continue
            if x['fingerprint_version']!='v2' or x['task_fingerprint'] in affected: continue
            try:
                board=chess.Board(x['starting_fen']); line=json.loads(x['mainline_json'] or '[]'); answers=json.loads(x['answer_uci'] or '[]')
                if not board.is_valid() or board.is_game_over() or not isinstance(line,list) or not line or len(line)>13: continue
                if x['difficulty'] not in (1,2,3,4,5): continue
                pos=' '.join(board.fen(en_passant='legal').split()[:4])
                h=lambda value:hashlib.sha256(value.encode()).hexdigest()
                fingerprint=h(json.dumps([pos,x['topic'],x['goal_type'],x['mate_in'],x['readiness'],x['validation_method']],ensure_ascii=False,separators=(',',':')))
                if h(pos)!=x['position_hash'] or fingerprint!=x['task_fingerprint']: continue
                if any(not isinstance(m,str) or len(m)!=4 for m in line): continue
                b=board.copy()
                for m in line: b.push_uci(m)
                verified=x['readiness']=='READY' and bool(answers) and x['validation_method'] in ('EXACT_MATE_IN_ONE','STOCKFISH_TOP1_GAP')
                if x['validation_method']=='STOCKFISH_TOP1_GAP' and len(line)>1: verified=False
                if verified and (len(line)!=1 or line[0] not in answers): continue
                # Avoid automatic promotion dialogs; ensure a genuinely wrong legal move.
                wrong=[]
                for m in board.legal_moves:
                    if len(m.uci())!=4 or m.uci() in set(answers+line[:1]): continue
                    a=board.copy();a.push(m)
                    if not a.is_checkmate(): wrong.append(m.uci())
                    if len(wrong)>=2:break
                if not wrong: continue
                if x['topic']=='мат' and x['mate_in'] in (1,2,3) and len(line)!=2*x['mate_in']-1: continue
                if x['topic']=='мат' and verified and not b.is_checkmate(): continue
                tree=json.loads(x['source_tree_json'] or '{}')
                x['source_variations']=len(tree.get('variations') or []) if isinstance(tree,dict) else 0
                x.update(line=line,wrong=wrong,scope='first_move' if verified else 'full_line',ends_in_mate=b.is_checkmate())
                x['eligible']=x['readiness'] in ('READY','GUIDED') or (x['topic']=='мат' and x['readiness']=='REVIEW_REQUIRED' and x['mate_in']==1 and len(line)==1 and b.is_checkmate())
                self.tasks.append(x);self.by_id[x['id']]=x
            except (ValueError,TypeError,AttributeError): continue
    def standard(self,x):
        expected={'подвійний удар':'fork','зв’язка':'pin','відкритий напад':'discovered','ендшпіль':'endgame'}
        skill=f"mate_{x['mate_in']}" if x['topic']=='мат' and x['mate_in'] in (1,2,3) else expected.get(x['topic'])
        return skill is not None and [(l['skill_id'],l['weight']) for l in self.labels[x['id']]]==[(skill,1)]
    def pool(self,topic='мат',mate=1,difficulty=1,scope='first_move',eligible=True,readiness=None):
        return [x for x in self.tasks if self.standard(x) and x['topic']==topic and (mate is None or x['mate_in']==mate) and (difficulty is None or x['difficulty']==difficulty) and (scope is None or x['scope']==scope) and (eligible is None or x['eligible']==eligible) and (readiness is None or x['readiness']==readiness)]
    @staticmethod
    def unique(tasks):
        seen=set();pos=set();result=[]
        for x in tasks:
            if x['task_fingerprint'] in seen or x['position_hash'] in pos: continue
            seen.add(x['task_fingerprint']);pos.add(x['position_hash']);result.append(x)
        return result
    def cohort(self,n=45):
        r=self.unique(self.pool());assert len(r)>=n,f'Only {len(r)} verified homogeneous tasks; need {n}'
        return r[:n]
    def one(self,**kw):
        r=self.pool(**kw);assert r,f'No candidate: {kw}';return r[0]
    def duplicate_pairs(self):
        g=defaultdict(list)
        for x in self.tasks:
            if x['eligible'] and self.standard(x):g[x['task_fingerprint'],x['position_hash'],x['scope'],x['difficulty'],x['topic'],x['mate_in']].append(x)
        return [v[:2] for v in g.values() if len(v)>=2]
    def manifest(self):
        groups={'A':self.cohort(),'B':self.unique([x for x in self.tasks if x['topic']=='мат' and x['mate_in']==2 and x['ends_in_mate']])[:10], 'C':self.unique([x for x in self.tasks if x['topic']=='мат' and x['mate_in']==3 and x['ends_in_mate']])[:5]}
        for k,topic in [('D','подвійний удар'),('E','зв’язка'),('F','відкритий напад'),('G','ендшпіль')]:
            groups[k]=self.unique([x for x in self.tasks if x['topic']==topic and x['eligible']])[:10]
        groups['H']=[x for pair in self.duplicate_pairs()[:5] for x in pair]
        multi={r['exercise_id'] for r in rows(self.db,"SELECT exercise_id FROM task_skills WHERE status='mapped' AND taxonomy_version='1' GROUP BY exercise_id HAVING count(*)>1 AND sum(weight=0.5)>0 AND sum(weight=1)>0")}
        groups['I']=[x for x in self.tasks if x['id'] in multi and x['eligible']][:5]
        groups['J']=[self.by_id[243]] if 243 in self.by_id else []
        for subset in ([x for x in self.tasks if x['readiness']=='REVIEW_REQUIRED' and x['eligible'] and x['id']!=243], [x for x in self.tasks if x['readiness']=='REVIEW_REQUIRED' and not x['eligible'] and x['mate_in']==1], [x for x in self.tasks if x['readiness']=='REVIEW_REQUIRED' and x['mate_in'] in (2,3) and x['ends_in_mate']]):
            groups['J'] += self.unique(subset)[:3]
        fields=('id','record_id','topic','difficulty','mate_in','scope','readiness','task_fingerprint','position_hash','starting_fen','line','wrong','eligible','ends_in_mate','validation_method','source_variations')
        return {k:[{**{f:x[f] for f in fields},'labels':self.labels[x['id']]} for x in v] for k,v in groups.items()}
