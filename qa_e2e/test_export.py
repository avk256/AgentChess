import csv, io, json

def test_EXPORT_json_csv(trainer):
    t = trainer
    t.start()
    t.solve()
    t.history()
    data = json.loads(t.export('JSON: повна історія'))
    assert {'attempts', 'events', 'progress', 'exposures'} <= data.keys()
    assert {r['id'] for r in data['attempts']} == {t.aid}
    assert all((r['attempt_id'] == t.aid for r in data['events']))
    assert data['display_timezone'] == 'Europe/Kyiv'
    a = list(csv.DictReader(io.StringIO(t.export('CSV: відібрані спроби').decode('utf-8-sig'))))
    assert len(a) == 1 and int(a[0]['id']) == t.aid
    e = list(csv.DictReader(io.StringIO(t.export('CSV: усі події').decode('utf-8-sig'))))
    assert {r['event_type'] for r in e} >= {'task_started', 'task_solved'}
