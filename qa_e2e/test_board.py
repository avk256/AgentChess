import pytest
from playwright.sync_api import expect

@pytest.mark.parametrize('drag', [False, True], ids=['click', 'drag'])
def test_BOARD_move(trainer, drag):
    t = trainer
    r = t.start()
    m = t.task['line'][0]
    before = t.square(m[:2]).get_attribute('class')
    assert 'occupied' in before
    t.move(m, drag=drag)
    expect(t.square(m[:2])).not_to_have_class(__import__('re').compile('occupied'))
    expect(t.square(m[2:4])).to_have_class(__import__('re').compile('occupied'))
    t.attempt(status='solved_clean')
