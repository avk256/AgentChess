import pytest
from playwright.sync_api import expect

@pytest.mark.parametrize('topic,mate', [('мат', 1), ('мат', 2), ('подвійний удар', None), ('зв’язка', None), ('відкритий напад', None), ('ендшпіль', None)])
def test_TASK_topics(trainer, topic, mate):
    t = trainer
    r = t.start(topic=topic, mate=mate)
    assert r['topic'] == topic
    expect(t.loc('goal')).to_have_text(r['goal'])
    expect(t.loc('sourceMeta')).to_contain_text(str(r['source_record_id']))
    expect(t.loc('board').locator('[data-square]')).to_have_count(64)

def test_TASK_unmodified_random_selection(trainer):
    """Unlike the deterministic tests, do not intercept or modify this request."""
    t = trainer
    t.drawer()
    t.loc('mode').select_option('мат')
    t.loc('mateIn').select_option('1')
    t.drawer(False)
    r = t.response('/api/exercises/next$', lambda: t.btn('▶ Почати / Наступна').click())
    assert r['topic'] == 'мат' and r['mate_in'] == 1
    expect(t.loc('sourceMeta')).to_contain_text(str(r['source_record_id']))
