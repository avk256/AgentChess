"""Versioned, conservative catalogue classification (no inferred chess motifs)."""
import unicodedata
from collections import Counter
VERSION = '1'
# id, parent, Ukrainian, English
NODES = [
('tactics',None,'Тактика','Tactics'),('basic','tactics','Базові прийоми','Basic tactics'),
('fork','basic','Подвійний удар','Double attack'),('pin','basic','Зв’язка','Pin'),('discovered','basic','Відкритий напад','Discovered attack'),('skewer','basic','Наскрізний напад','Skewer'),
('threats','tactics','Розпізнавання загроз','Threats'),('unprotected','threats','Незахищені фігури','Unprotected pieces'),('overload','threats','Перевантаження','Overload'),('trapped','threats','Обмежені фігури','Trapped pieces'),
('combinations','tactics','Комбінаційні прийоми','Combinations'),('deflection','combinations','Відволікання','Deflection'),('decoy','combinations','Завлечення','Decoy'),('interference','combinations','Перекриття','Interference'),('remove_defender','combinations','Знищення захисту','Remove defender'),
('mates',None,'Матові задачі','Mates'),('mate_basic','mates','Базові мати','Basic mates'),
*[(f'mate_{n}','mate_basic',f'Мат у {n} ходи' if n!=1 else 'Мат в один хід',f'Mate in {n}') for n in (1,2,3)],('mate_4plus','mate_basic','Мат у 4+ ходи','Mate in 4+'),
('mate_patterns','mates','Матові конструкції','Mate patterns'),('back_rank','mate_patterns','Мат по останній горизонталі','Back rank mate'),('smothered','mate_patterns','Спертий мат','Smothered mate'),
('endgame',None,'Ендшпіль','Endgame'),('pawn_endgame','endgame','Пішаковий ендшпіль','Pawn endgame'),('opposition','pawn_endgame','Опозиція','Opposition'),('square_rule','pawn_endgame','Правило квадрата','Rule of square'),('promotion','pawn_endgame','Проведення пішака','Promotion'),
('rook_endgame','endgame','Туровий ендшпіль','Rook endgame'),('rook_activity','rook_endgame','Активність тури','Rook activity'),('rook_defense','rook_endgame','Захист у туровому ендшпілі','Rook defense'),
('piece_endgame','endgame','Фігурний ендшпіль','Piece endgame'),('queen_mate','piece_endgame','Матування ферзем','Queen mate'),('rook_mate','piece_endgame','Матування турою','Rook mate'),('bishops_mate','piece_endgame','Матування двома слонами','Two bishops mate'),
('strategy',None,'Стратегія','Strategy'),('planning','strategy','Стратегія та план','Planning'),('evaluation','strategy','Оцінка позиції','Position evaluation'),('positional','strategy','Позиційні елементи','Positional elements'),('weak_squares','positional','Слабкі поля','Weak squares'),('open_files','positional','Відкриті лінії','Open files'),('piece_activity','positional','Активність фігур','Piece activity'),
('opening',None,'Дебют','Opening'),('opening_principles','opening','Дебютні принципи','Opening principles'),('opening_traps','opening','Дебютні пастки','Opening traps'),('development','opening_principles','Розвиток фігур','Development'),('center','opening_principles','Боротьба за центр','Center'),('king_safety','opening_principles','Безпека короля','King safety')]
TOPICS={'подвійний удар':'fork','зв’язка':'pin','відкритий напад':'discovered','незахищені фігури':'unprotected','тактичні комбінації':'combinations','історичні комбінації':'combinations','ендшпіль':'endgame','стратегія та план':'planning','оцінка позиції':'evaluation','дебютні принципи':'opening_principles','дебютні пастки':'opening_traps'}

def normalize(topic):
    return ' '.join(unicodedata.normalize('NFKC',topic or '').casefold().replace("'",'’').replace('ʼ','’').split())

def classify(topic,mate=None):
    t=normalize(topic)
    if t=='мат': return ('mate_'+str(mate) if mate in (1,2,3) else 'mate_4plus' if isinstance(mate,int) and mate>=4 else 'mates','mapped')
    if t=='навчальні партії': return None,'excluded'
    return (TOPICS[t],'mapped') if t in TOPICS else (None,'unknown')

def ancestors(parents,skill):
    seen=set()
    while skill is not None:
        if skill in seen or skill not in parents: raise ValueError('Invalid skill tree (cycle or missing parent)')
        seen.add(skill); yield skill; skill=parents[skill]

def expand(parents,labels):
    out={}
    for skill,weight in labels:
        if weight not in (0.5,1): raise ValueError('Invalid skill weight')
        for k in ancestors(parents,skill): out[k]=max(out.get(k,0),weight)
    return out

DDL=[
'''CREATE TABLE IF NOT EXISTS skills(id TEXT PRIMARY KEY,parent_id TEXT REFERENCES skills(id),label_uk TEXT NOT NULL,label_en TEXT NOT NULL,kind TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,taxonomy_version TEXT NOT NULL)''',
'''CREATE TABLE IF NOT EXISTS task_skills(exercise_id INTEGER NOT NULL REFERENCES cdb_exercises(id) ON DELETE CASCADE,skill_id TEXT REFERENCES skills(id),is_primary INTEGER NOT NULL CHECK(is_primary IN (0,1)),weight REAL NOT NULL CHECK(weight IN (0,0.5,1)),mapping_source TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('mapped','unknown','excluded','pending')),taxonomy_version TEXT NOT NULL,activity_type TEXT, CHECK((status='mapped' AND skill_id IS NOT NULL AND weight=CASE is_primary WHEN 1 THEN 1 ELSE 0.5 END) OR (status!='mapped' AND weight=0)), UNIQUE(exercise_id,skill_id,taxonomy_version))''',
'''CREATE UNIQUE INDEX IF NOT EXISTS skill_unmapped_unique ON task_skills(exercise_id,taxonomy_version) WHERE skill_id IS NULL''',
'''CREATE TABLE IF NOT EXISTS attempt_skill_snapshots(attempt_id INTEGER NOT NULL REFERENCES task_attempts(id) ON DELETE CASCADE,skill_id TEXT NOT NULL REFERENCES skills(id),weight REAL NOT NULL CHECK(weight IN (0.5,1)),taxonomy_version TEXT NOT NULL,mapping_status TEXT NOT NULL,activity_type TEXT,mapping_source TEXT NOT NULL DEFAULT 'unknown',PRIMARY KEY(attempt_id,skill_id))''',
'CREATE INDEX IF NOT EXISTS task_skills_lookup ON task_skills(skill_id,taxonomy_version)',
'CREATE INDEX IF NOT EXISTS skill_attempt_time ON task_attempts(user_id,finished_at)']

def seed_mapping(c,eid=None):
    query='SELECT id,topic,mate_in FROM cdb_exercises WHERE NOT EXISTS (SELECT 1 FROM task_skills WHERE exercise_id=cdb_exercises.id AND taxonomy_version=?)'
    args=[VERSION]
    if eid is not None: query+=' AND id=?';args.append(eid)
    rows=[]
    for i,t,m in c.execute(query,args):
        s,status=classify(t,m);rows.append((i,s,int(s is not None),1 if s else 0,'exact_topic',status,VERSION))
    c.executemany('INSERT INTO task_skills(exercise_id,skill_id,is_primary,weight,mapping_source,status,taxonomy_version) VALUES(?,?,?,?,?,?,?)',rows)

def migrate(c):
    for sql in DDL:c.execute(sql)
    for id,parent,uk,en in NODES:
        c.execute('INSERT OR IGNORE INTO skills VALUES(?,?,?,?,?,1,?)',(id,parent,uk,en,'domain' if parent is None else 'group' if any(n[1]==id for n in NODES) else 'skill',VERSION))
    parents=dict(c.execute('SELECT id,parent_id FROM skills'))
    for s in parents:list(ancestors(parents,s))
    cols={r[1] for r in c.execute('PRAGMA table_info(task_attempts)')}
    for name,typ in [('task_fingerprint_snapshot','TEXT'),('fingerprint_version_snapshot','TEXT'),('position_hash_snapshot','TEXT'),('mate_in_snapshot','INTEGER'),('taxonomy_version_snapshot','TEXT')]:
        if name not in cols:c.execute(f'ALTER TABLE task_attempts ADD COLUMN {name} {typ}')
    if 'mapping_source' not in {r[1] for r in c.execute('PRAGMA table_info(attempt_skill_snapshots)')}:c.execute("ALTER TABLE attempt_skill_snapshots ADD COLUMN mapping_source TEXT NOT NULL DEFAULT 'unknown'")
    seed_mapping(c)

def snapshot(c,attempt_id,eid):
    # Caller owns the same transaction as the attempt/event insertion.
    seed_mapping(c,eid)
    c.execute('''UPDATE task_attempts SET task_fingerprint_snapshot=(SELECT task_fingerprint FROM exercise_fingerprints WHERE exercise_id=?),fingerprint_version_snapshot=(SELECT fingerprint_version FROM exercise_fingerprints WHERE exercise_id=?),position_hash_snapshot=(SELECT position_hash FROM exercise_fingerprints WHERE exercise_id=?),mate_in_snapshot=(SELECT mate_in FROM cdb_exercises WHERE id=?),taxonomy_version_snapshot=? WHERE id=?''',(eid,eid,eid,eid,VERSION,attempt_id))
    c.execute('''INSERT INTO attempt_skill_snapshots(attempt_id,skill_id,weight,taxonomy_version,mapping_status,activity_type,mapping_source) SELECT ?,skill_id,weight,taxonomy_version,status,activity_type,mapping_source FROM task_skills WHERE exercise_id=? AND taxonomy_version=? AND status='mapped' ''',(attempt_id,eid,VERSION))
