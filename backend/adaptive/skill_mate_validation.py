"""Outcome-independent eligibility of previously unverified mate-in-one tasks."""
import json
from .telemetry import fingerprint_values


def validate_mate_one(exercise):
    """Only a valid starting position and a single legal mating source move.

    Require current fingerprint consistency; this is a task proof, not a proof
    inferred from a successful learner outcome. No engine or database writes.
    """
    try:
        import chess
    except ImportError:
        return 'mate_validation_unavailable'
    try:
        ph, fp, version = fingerprint_values(tuple(exercise[k] for k in (
            'id','starting_fen','topic','mate_in','readiness','validation_method','goal_type')))
        if (ph, fp, version) != tuple(exercise[k] for k in ('position_hash','task_fingerprint','fingerprint_version')):
            return 'mate_identity_mismatch'
        board = chess.Board(exercise['starting_fen'])
        if not board.is_valid() or board.is_game_over():
            return 'mate_invalid_position'
        line = json.loads(exercise.get('mainline_json') or '[]')
        if not isinstance(line,list) or len(line)!=1 or not isinstance(line[0],str):
            return 'mate_unverified_line'
        move=chess.Move.from_uci(line[0])
        if move not in board.legal_moves:
            return 'mate_unverified_line'
        board.push(move)
        return 'mate_one_verified' if board.is_checkmate() else 'mate_unverified_line'
    except (ValueError,TypeError,KeyError,AttributeError):
        return 'mate_unverified_line'


def assessment(row, exercise, cache):
    if (row.get('readiness_snapshot'),row.get('assessment_type'),row.get('evaluation_scope')) != ('REVIEW_REQUIRED','author_line','full_line'):
        return 'not_assessable'
    if row.get('topic_snapshot')!='мат' or row.get('skill_mate_in')!=1:
        return 'mate_validation_not_supported'
    # Only snapshots recorded at the actual start; old catalogue-only reconstructions
    # cannot prove that the same position/goal was presented to the learner.
    if not row.get('taxonomy_version_snapshot') or not exercise or any(
        row.get(a) is None or row.get(a)!=exercise.get(b) for a,b in (
            ('task_fingerprint_snapshot','task_fingerprint'),('position_hash_snapshot','position_hash'),
            ('fingerprint_version_snapshot','fingerprint_version'),('mate_in_snapshot','mate_in'),
            ('topic_snapshot','topic'),('readiness_snapshot','readiness'))
    ) or row.get('validation_method_snapshot')!=exercise.get('validation_method'):
        return 'mate_identity_mismatch'
    eid=exercise['id']
    if eid not in cache:cache[eid]=validate_mate_one(exercise)
    return cache[eid]


def result_consistent(row):
    """Reject contradictions between historical successful result and mate goal.

    Revealed/engine-assisted failures need no successful user move. Eligibility
    itself was decided independently of outcome by validate_mate_one().
    """
    if row['status'] not in ('solved_clean','solved_with_errors','solved_assisted'):
        return True
    try:
        import chess
        moves=[e for e in row['events'] if e['event_type']=='move_played' and e['meta'].get('phase')!='post_completion' and e['is_correct']==1]
        if len(moves)!=1:return False
        board=chess.Board(row['skill_validation_fen'])
        move=chess.Move.from_uci(moves[0]['move_uci'])
        if move not in board.legal_moves:return False
        board.push(move)
        return board.is_checkmate()
    except (ImportError,KeyError,ValueError,TypeError,AttributeError):
        return False
