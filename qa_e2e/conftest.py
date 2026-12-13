import os
from pathlib import Path
from urllib.parse import urlsplit
import pytest
from .pages.trainer import Trainer
from .skill_profile.helpers.isolation import verify_copy


def checked_qa_db():
    """All normal live E2E tests require a freshly marked, isolated database."""
    if os.environ.get('QA_CONFIRM') != 'isolated-copy' or not os.environ.get('QA_DB'):
        raise AssertionError('Prepare a separate QA database; set QA_CONFIRM=isolated-copy and QA_DB explicitly')
    path = Path(os.environ['QA_DB']).resolve(strict=True)
    if not path.is_file() or path.name != 'agentchess.sqlite3':
        raise AssertionError('QA_DB must point to the prepared agentchess.sqlite3')
    verify_copy(path)
    return path


def checked_qa_url():
    url = os.environ.get('QA_URL', 'http://127.0.0.1:8000').rstrip('/')
    u = urlsplit(url)
    if (u.scheme != 'http' or u.hostname not in ('127.0.0.1', 'localhost', '::1')
            or u.username is not None or u.password is not None or u.path or u.query or u.fragment):
        raise AssertionError('Use the isolated local HTTP QA server only')
    return url


@pytest.fixture(scope='session')
def qa_db():
    return checked_qa_db()


@pytest.fixture(scope='session')
def qa_url(qa_db):
    # Resolve and validate the QA database before any browser request or registration.
    return checked_qa_url()


@pytest.fixture(scope='session')
def browser_context_args(browser_context_args):
    return {**browser_context_args, 'viewport': {'width': 1440, 'height': 900}, 'timezone_id': 'Europe/Kyiv', 'accept_downloads': True}


@pytest.fixture
def trainer(page, qa_url, qa_db):
    t = Trainer(page, qa_url, qa_db)
    t.open()
    t.register()
    return t
