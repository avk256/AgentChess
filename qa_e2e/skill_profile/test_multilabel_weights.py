"""Controlled fractional evidence and max-weight propagation through shared ancestors."""
from .scenario_common import *
from .helpers.controlled_tasks import clone_task, record_fixtures

@pytest.mark.parametrize('index',range(5))
def test_SP_E2E_16_multilabel(sp,index):
    t,c,q=sp
    # Each case uses a fresh user and two distinct real positions. Only cloned catalogue
    # entries get synthetic labels; no changes to original tasks or learning records.
    x0,y0=c.cohort()[2*index:2*index+2]
    # Both secondary branches share mate_patterns and mates; no addition of weights.
    secondary=('back_rank','smothered') if index in (2,4) else ('back_rank',)
    x=clone_task(t.db,x0,secondary);y=clone_task(t.db,y0,('back_rank',))
    assert x['position_hash']!=y['position_hash']
    outcomes=(1,0) if index in (0,2,4) else (0,1) if index==1 else (0,0)
    record_fixtures(q,'QA-only artificial labels',[x,y])
    q.write(dict(step=f'QA-only artificial labels: {x["id"]}, {y["id"]}',records=[]))
    for task,success,extra in ((x,outcomes[0],secondary),(y,outcomes[1],('back_rank',))):
        a=play(t,task,'clean' if success else 'hint',first=1)
        labels=rows(t.db,'SELECT skill_id,weight,mapping_source FROM attempt_skill_snapshots WHERE attempt_id=?',(a['id'],))
        assert {r['skill_id']:r['weight'] for r in labels}=={'mate_1':1,**{s:.5 for s in extra}}
        assert all(r['mapping_source']==task['qa_fixture'] for r in labels)
        if task is x:
            q.check([ev(x,success,.5)],skill='back_rank',step='one fractional observation')
            q.check([ev(x,success)],skill='mates',step='shared ancestor, max not sum')
    primary=[ev(x,outcomes[0]),ev(y,outcomes[1])]
    fractional=[ev(x,outcomes[0],.5),ev(y,outcomes[1],.5)]
    for skill in ('mate_1','mate_basic','mates'):
        q.check(primary,skill=skill,step='primary or common ancestor')
    for skill in ('back_rank','mate_patterns'):
        q.check(fractional,skill=skill,step='fractional branch')
    q.check([ev(x,outcomes[0],.5)] if 'smothered' in secondary else [],skill='smothered',step='other secondary branch')
    q.check([],skill='tactics',step='unrelated skill')
    q.check(fractional,skill='back_rank',ui=False,activity_type='mating',step='activity filter')
    q.check([],skill='back_rank',ui=False,activity_type='defense',step='unrelated activity')
    # An additional unassisted repeat of the assisted task must not change any evidence.
    repeat=x if outcomes[0]==0 else y
    play(t,repeat,'clean',first=0)
    q.check(primary,skill='mates',step='repeat: ancestor unchanged')
    q.check(fractional,skill='back_rank',step='repeat: secondary unchanged')
    check_diag(t,3,2,repeat=1)


def test_SP_E2E_16_mixed_weights(sp):
    t,c,q=sp
    x0,y0=c.cohort()[:2]
    x=clone_task(t.db,x0,('back_rank',))
    # Intentionally artificial primary and secondary labels on the second clone:
    # same skill is primary in one exercise, secondary in the other.
    y=clone_task(t.db,y0,('mate_1',),primary='back_rank')
    record_fixtures(q,'QA-only mixed primary and secondary labels',[x,y])
    play(t,x,'clean',first=1);a=play(t,y,'hint',first=1)
    assert {r['skill_id']:r['weight'] for r in rows(t.db,'SELECT skill_id,weight FROM attempt_skill_snapshots WHERE attempt_id=?',(a['id'],))}=={'back_rank':1,'mate_1':.5}
    for skill in ('mate_1','mate_basic'):
        q.check([ev(x,1),ev(y,0,.5)],skill=skill,step='N=1.5, S=1')
    for skill in ('back_rank','mate_patterns'):
        q.check([ev(x,1,.5),ev(y,0)],skill=skill,step='N=1.5, S=0.5')
    q.check([ev(x,1),ev(y,0)],skill='mates',step='N=2, S=1, max per identity')
    check_diag(t,2,2)


def test_SP_E2E_16_fractional_threshold(sp):
    t,c,q=sp;fractional=[];primary=[]
    for i,x0 in enumerate(c.cohort()[:20],1):
        x=clone_task(t.db,x0,('back_rank',));success=int(i%4!=0)
        record_fixtures(q,'QA-only fractional sample threshold',[x])
        play(t,x,'clean' if success else 'hint',first=1)
        fractional.append(ev(x,success,.5));primary.append(ev(x,success))
        if i in (10,19,20):
            r=q.check(fractional,skill='back_rank',step=f'n={i}, N={i/2}')
            assert (r['weakness_score'] is not None)==(i==20)
            q.check(primary,skill='mates',step=f'parent N={i}')
    check_diag(t,20,20)
