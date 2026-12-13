import pytest
from .pages.trainer import rows

def test_LC_01_clean(trainer):
    t = trainer
    t.start()
    t.solve()
    t.attempt(attempt_number=1, status='solved_clean', first_exposure=1, first_move_correct=1, first_attempt_success=1, independent_success=1, mistakes_count=0, illegal_moves_count=0, hints_count=0, solution_viewed=0, stockfish_used=0, telemetry_version=2, telemetry_complete=1)
    assert {'task_started', 'move_played', 'correct_move', 'task_solved'} <= set(t.event_types())
    t.details()

def test_LC_02_errors(trainer):
    t = trainer
    t.start()
    for m in t.task['wrong']:
        t.move(m, False)
    t.solve()
    t.attempt(status='solved_with_errors', first_move_correct=0, first_attempt_success=0, independent_success=1, mistakes_count=2, user_moves_count=3, hints_count=0, solution_viewed=0, stockfish_used=0, telemetry_complete=1)
    assert t.event_types().count('incorrect_move') == 2 and t.event_types().count('correct_move') == 1
    t.details()

def test_LC_03_assisted(trainer):
    t = trainer
    t.start()
    for i in (1, 2):
        t.hint()
        t.attempt(hints_count=i)
    t.solve()
    t.attempt(status='solved_assisted', first_attempt_success=0, independent_success=0, hints_count=2, mistakes_count=0, solution_viewed=0, stockfish_used=0, telemetry_complete=1)
    assert t.event_types().count('hint_requested') == 2
    t.details()

def test_LC_04_illegal(trainer):
    import chess
    t = trainer
    t.start()
    b = chess.Board(t.task['starting_fen'])
    move = next((chess.square_name(s) + chess.square_name(d) for s in b.pieces(chess.KING, b.turn) for d in chess.SQUARES if d != s and (not b.piece_at(d)) and (chess.Move(s, d) not in b.legal_moves)))
    for i in (1, 2):
        t.move(move, code=422)
        t.attempt(illegal_moves_count=i, mistakes_count=0)
    t.move(t.task['wrong'][0], False)
    t.solve()
    t.attempt(status='solved_with_errors', mistakes_count=1, first_move_correct=0, illegal_moves_count=2)

def test_LC_05_reveal(trainer):
    t = trainer
    t.start()
    t.move(t.task['wrong'][0], False)
    t.reveal()
    t.attempt(status='solution_revealed', solution_viewed=1, independent_success=0, mistakes_count=1, stockfish_used=0, telemetry_complete=1)
    assert 'solution_opened' in t.event_types()
    t.details()

def test_LC_06_stockfish_solve(trainer):
    t = trainer
    t.start()
    t.move(t.task['wrong'][0], False)
    t.engine()
    t.attempt(status='solution_revealed', stockfish_used=1, independent_success=0, mistakes_count=1, telemetry_complete=1)
    assert 'stockfish_solve' in t.event_types()

def test_LC_07_play_from(trainer):
    t = trainer
    t.start(mate=2)
    g = t.play_from()
    assert g['fen'] == t.started['fen']
    t.attempt(status='abandoned', stockfish_used=1)
    assert 'stockfish_play_from' in t.event_types()
    m = t.task['line'][0]
    t.p.wait_for_function('!learningBusy && !moveBusy')
    t.response(f"/api/games/{g['id']}/moves$", lambda: (t.square(m[:2]).click(), t.square(m[2:4]).click()), 'POST')
    t.attempt(status='abandoned', stockfish_used=1)

def test_LC_08_repeats(trainer):
    t = trainer
    t.start()
    t.reveal()
    a = t.aid
    t.restart()
    b = t.aid
    t.move(t.task['wrong'][0], False)
    t.solve()
    t.restart()
    c = t.aid
    t.solve()
    for i, aid, status, errors, ind in zip((1, 2, 3), (a, b, c), ('solution_revealed', 'solved_with_errors', 'solved_clean'), (0, 1, 0), (0, 1, 1)):
        t.attempt(aid, attempt_number=i, first_exposure=int(i == 1), status=status, mistakes_count=errors, independent_success=ind)
    p = t.api(f"/adaptive/tasks/{t.task['id']}/progress")
    assert {k: p[k] for k in ('total_attempts', 'independent_successes', 'assisted_successes', 'clean_successes')} == dict(total_attempts=3, independent_successes=2, assisted_successes=0, clean_successes=1)
    assert 'task_restarted' in t.event_types(b) or 'task_restarted' in t.event_types(a)
    # Revised LC-08 contract: only the first evaluated attempt has a binary value.
    assert [t.attempt(aid)['first_attempt_success'] for aid in (a, b, c)] == [0, None, None]

def test_LC_09_post_completion(trainer):
    t = trainer
    t.start()
    t.solve()
    t.reveal()
    t.engine()
    t.attempt(status='solved_clean', independent_success=1, hints_count=0, mistakes_count=0)

def test_LC_10_abandon(trainer):
    t = trainer
    t.start()
    old = t.aid
    t.move(t.task['wrong'][0], False)
    t.start(mate=2)
    assert old != t.aid
    t.attempt(old, status='abandoned', mistakes_count=1)

def test_LC_11_telemetry(trainer):
    t = trainer
    t.start()
    t.move(t.task['wrong'][0], False)
    t.hint()
    t.solve()
    r = t.attempt(telemetry_complete=1, telemetry_version=2)
    e = t.events()
    seq = [x['sequence_number'] for x in e]
    assert seq == list(range(1, len(seq) + 1))
    assert len({x['event_uuid'] for x in e}) == len(e)
    assert 0 <= r['active_seconds'] <= r['duration_seconds'] + 1
    assert t.event_types().count('move_played') == r['user_moves_count']
    assert t.event_types().count('incorrect_move') == r['mistakes_count']
    assert t.event_types().count('hint_requested') == r['hints_count']

def test_LC_11_independent_audit(qa_url, qa_db):
    import subprocess, sys, json
    from pathlib import Path
    script = Path(__file__).resolve().parents[1] / 'scripts/audit_learning_data.py'
    assert script.is_file(), str(script)
    p = subprocess.run([sys.executable, str(script), '--db', str(qa_db), '--verify'], capture_output=True, text=True, timeout=180)
    assert p.returncode == 0, p.stdout + '\n' + p.stderr
    audit = json.loads(p.stdout)
    assert audit['integrity'] == 'ok'
    assert not audit['foreign_key_errors']
    assert not audit['telemetry_verification']['flag_mismatch_attempt_ids']
