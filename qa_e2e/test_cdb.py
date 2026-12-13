from playwright.sync_api import expect

def test_CDB_catalog_list_and_exposure(trainer):
    t = trainer
    task = t.pick()
    t.catalog_topic('мат')
    expect(t.loc('catSource')).to_be_enabled()
    r = t.response('/api/exercises/catalog$',
                   lambda: t.loc('catSource').select_option(str(task['source_id'])),
                   'GET', query={'topic': 'мат', 'source_id': task['source_id']})
    t.wait_catalog(r)
    expect(t.loc('catNumber')).to_be_enabled()
    expect(t.loc('catalog').locator('.sourceCard').first).to_be_visible()
    assert t.api('/adaptive/exposures') == []
    t.loc('catNumberInput').fill(str(task['original_id']))
    r = t.response('/api/exercises/catalog$', lambda: t.btn('Знайти').click(),
                   'GET', query={'source_id': task['source_id'], 'original_id': task['original_id']})
    t.wait_catalog(r)
    index = next(i for i, x in enumerate(r['items']) if x['id'] == task['record_id'])
    assert len(t.api('/adaptive/exposures')) >= 1
    card = t.loc('catalog').locator('.sourceCard').nth(index)
    t.response(f"/api/catalog/{task['record_id']}/tree$", lambda: card.get_by_role(
        'button', name='Переглянути дерево варіантів').click(), 'GET')
    expect(t.loc('solutionPanel')).to_be_visible()
    assert any((x['first_solution_viewed_at'] for x in t.api('/adaptive/exposures')))
    t.start(task)
    t.attempt(first_exposure=0)
