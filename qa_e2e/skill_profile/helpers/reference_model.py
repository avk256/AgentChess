"""Independent oracle: input is the planned outcome, never the production profile."""
from dataclasses import dataclass
from fractions import Fraction
from statistics import median

@dataclass(frozen=True)
class Evidence:
    identity: str
    success: int
    weight: float = 1


def profile(evidence, window=20):
    seen = set(); unique = []
    for e in evidence:
        if e.weight not in (0.5, 1) or e.success not in (0, 1):
            raise ValueError(e)
        if e.identity not in seen:
            seen.add(e.identity); unique.append(e)
    n = len(unique)
    N = sum((Fraction(e.weight) for e in unique), Fraction(0))
    S = sum((Fraction(e.weight)*e.success for e in unique), Fraction(0))
    M = (S+2)/(N+4) if N else None
    enough = n >= 10 and N >= 10
    def f(x): return None if x is None else float(x)
    windows = []
    for i in range(n % window, n, window):
        block = unique[i:i+window]
        den = sum(e.weight for e in block)
        windows.append(sum(e.weight*e.success for e in block)/den)
    return dict(raw_count=n, weighted_count=f(N), weighted_successes=f(S),
                Afirst=f(S/N) if N else None, mastery_score=f(M),
                confidence_score=f(N/(N+10)), weakness_score=f(1-M) if enough else None,
                evidence_status='no_data' if not N else 'high' if enough and N>=30 else 'basic' if enough else 'preliminary',
                mastery_label='unassessed' if not N else 'preliminary' if not enough else 'needs_development' if M<Fraction(3,5) else 'medium' if M<Fraction(4,5) else 'high',
                recent_success_rate=windows[-1] if windows else None,
                trend=100*(windows[-1]-windows[-2]) if len(windows)>=2 else None, windows=windows)


def auxiliary(attempts):
    """Records already checked against planned actions; timestamps are measured, not invented."""
    completed=[a for a in attempts if a['status'] in ('solved_clean','solved_with_errors','solved_assisted','solution_revealed')]
    independent=[a for a in completed if a['status'] in ('solved_clean','solved_with_errors')]
    times=[a['active_seconds'] for a in independent if a['active_seconds'] and a['active_seconds']>0]
    def ratio(a,b): return a/b if b else None
    return {'I':ratio(len(independent),len(completed)), 'H':ratio(len(completed)-len(independent),len(completed)),
            'E':ratio(sum(a['mistakes_count'] for a in attempts),sum(a['user_moves_count'] for a in attempts)),
            'Tmedian':median(times) if times else None}
