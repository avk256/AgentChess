import pytest

@pytest.mark.parametrize('topic,mate', [('мат', 1), ('мат', 2), ('ендшпіль', None), ('тактичні комбінації', None)])
def test_SOLVE_author_line(trainer, topic, mate):
    t = trainer
    t.start(topic=topic, mate=mate)
    r = t.solve()
    assert r['finished']
    assert t.attempt()['status'] in ('solved_clean', 'study_completed')
    assert 'task_solved' in t.event_types()
