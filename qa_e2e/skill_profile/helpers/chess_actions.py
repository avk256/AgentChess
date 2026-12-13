from .database_inspector import verify_attempt

def play(t,task,action='clean',first=None):
    result=t.start(task=task)
    assert result['mode']==('VERIFIED' if task['scope']=='first_move' else 'SOURCE_LINE')
    if action=='hint': t.hint()
    if action=='wrong': t.move(task['wrong'][0],False)
    if action=='reveal': t.reveal()
    elif action=='engine': t.engine()
    else: t.solve()
    status={'clean':'solved_clean','hint':'solved_assisted','wrong':'solved_with_errors','reveal':'solution_revealed','engine':'solution_revealed'}[action]
    a=verify_attempt(t,task,status,hints=int(action=='hint'),errors=int(action=='wrong'),first=first)
    assert a['solution_viewed']==int(action in ('reveal','engine'))
    assert a['stockfish_used']==int(action=='engine')
    assert a['first_attempt_success']==(int(status=='solved_clean') if a['attempt_number']==1 else None)
    return a
