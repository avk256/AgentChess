"""Regression checks of the shared QA safety guard, without a running server."""
import importlib.util
import sqlite3
from pathlib import Path
import pytest
from qa_e2e.conftest import checked_qa_db, checked_qa_url

spec = importlib.util.spec_from_file_location('prepare_main_qa', Path(__file__).resolve().parents[1] / 'scripts/prepare_skill_profile_qa.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_no_default_main_database(monkeypatch):
    monkeypatch.setenv('QA_CONFIRM', 'isolated-copy')
    monkeypatch.delenv('QA_DB', raising=False)
    with pytest.raises(AssertionError, match='QA_DB explicitly'):
        checked_qa_db()


def test_original_rejected_even_with_confirmation(tmp_path, monkeypatch):
    src = tmp_path / 'agentchess.sqlite3'
    with sqlite3.connect(src) as c:
        c.execute('CREATE TABLE test(id INTEGER)')
    monkeypatch.setenv('QA_CONFIRM', 'isolated-copy')
    monkeypatch.setenv('QA_DB', str(src))
    with pytest.raises(AssertionError, match='QA copy and marker'):
        checked_qa_db()


def test_marked_copy_accepted(tmp_path, monkeypatch):
    src = tmp_path / 'source.sqlite3'
    dst = tmp_path / 'qa' / 'agentchess.sqlite3'
    with sqlite3.connect(src) as c:
        for t in ('skills', 'task_skills', 'attempt_skill_snapshots', 'task_attempts', 'exercise_fingerprints'):
            c.execute(f'CREATE TABLE {t}(id INTEGER PRIMARY KEY)')
    module.prepare(src, dst)
    monkeypatch.setenv('QA_CONFIRM', 'isolated-copy')
    monkeypatch.setenv('QA_DB', str(dst))
    assert checked_qa_db() == dst
    monkeypatch.delenv('QA_CONFIRM')
    with pytest.raises(AssertionError):
        checked_qa_db()


@pytest.mark.parametrize('url', ['http://127.0.0.1:8000', 'http://localhost:8000/', 'http://[::1]:8000'])
def test_local_url_accepted(url, monkeypatch):
    monkeypatch.setenv('QA_URL', url)
    assert checked_qa_url() == url.rstrip('/')


@pytest.mark.parametrize('url', ['https://example.com', 'http://127.0.0.1:8000/api', 'http://user:pass@localhost:8000', 'file://localhost/a'])
def test_nonlocal_or_invalid_url_rejected(url, monkeypatch):
    monkeypatch.setenv('QA_URL', url)
    with pytest.raises(AssertionError):
        checked_qa_url()
