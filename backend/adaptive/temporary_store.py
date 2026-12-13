"""Minimal disposable SQLite state; permanent catalogue attached read-only.

Single server process (enforced for disk storage by an advisory file lock).
No credentials, catalogue rows, or adaptive statistics are copied.
"""
from __future__ import annotations

import fcntl
import json
import os
import sqlite3
import stat
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACTIVITY_TABLES = ('exercise_sessions', 'attempts', 'games', 'stockfish_solutions')
CATALOG_TABLES = frozenset(('cdb_sources', 'cdb_source_paths', 'cdb_chapters',
                            'cdb_records', 'cdb_exercises', 'cdb_import_runs',
                            'exercise_fingerprints', 'sources', 'records'))
APP_ID = 0x41433036  # AC06

# Same columns as the existing chess engine; cross-database references are
# checked at the service layer (SQLite cannot enforce cross-database FKs).
DDL = '''
CREATE TABLE exercise_sessions (
 id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, exercise_id INTEGER NOT NULL,
 current_fen TEXT NOT NULL, line_index INTEGER NOT NULL DEFAULT 0,
 wrong_attempts INTEGER NOT NULL DEFAULT 0, finished INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL, finished_at TEXT, session_type TEXT,
 hint_count INTEGER NOT NULL DEFAULT 0);
CREATE TABLE attempts (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, record_id INTEGER,
 fen TEXT, topic TEXT, move TEXT, correct INTEGER, created TEXT);
CREATE TABLE games (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, fen TEXT, start_fen TEXT,
 moves TEXT, skill INTEGER, status TEXT, created TEXT, player_color TEXT DEFAULT 'white');
CREATE TABLE stockfish_solutions (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, exercise_id INTEGER NOT NULL,
 start_fen TEXT NOT NULL, moves TEXT NOT NULL, status TEXT NOT NULL,
 max_plies INTEGER NOT NULL, think_time REAL NOT NULL, created TEXT NOT NULL);
CREATE INDEX session_owner ON exercise_sessions(user_id, exercise_id);
CREATE INDEX attempt_owner ON attempts(user_id);
CREATE INDEX game_owner ON games(user_id);
CREATE INDEX solution_owner ON stockfish_solutions(user_id);
'''


class ClosingConnection(sqlite3.Connection):
    """Keep the old transaction context API, but release file handles promptly."""
    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


def _authorize(action, arg1, arg2, database, source):
    # No fallback to permanent personal tables when a future SQL query omits
    # a schema prefix. The readonly URI independently prevents catalogue writes.
    if action == sqlite3.SQLITE_READ:
        if database == 'catalog' and arg1 not in CATALOG_TABLES:
            return sqlite3.SQLITE_DENY
        if database == 'main' and arg1 not in ACTIVITY_TABLES:
            return sqlite3.SQLITE_DENY
    if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
        if database != 'main' or arg1 not in ACTIVITY_TABLES:
            return sqlite3.SQLITE_DENY
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA,
                  sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_DROP_TABLE,
                  sqlite3.SQLITE_ALTER_TABLE, sqlite3.SQLITE_CREATE_TRIGGER,
                  sqlite3.SQLITE_DROP_TRIGGER, sqlite3.SQLITE_CREATE_VIEW,
                  sqlite3.SQLITE_DROP_VIEW, sqlite3.SQLITE_CREATE_INDEX,
                  sqlite3.SQLITE_DROP_INDEX, sqlite3.SQLITE_CREATE_TEMP_TABLE,
                  sqlite3.SQLITE_DROP_TEMP_TABLE, sqlite3.SQLITE_CREATE_TEMP_VIEW,
                  sqlite3.SQLITE_DROP_TEMP_VIEW, sqlite3.SQLITE_CREATE_TEMP_TRIGGER,
                  sqlite3.SQLITE_DROP_TEMP_TRIGGER, sqlite3.SQLITE_CREATE_TEMP_INDEX,
                  sqlite3.SQLITE_DROP_TEMP_INDEX):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


@dataclass(frozen=True)
class Settings:
    storage: str = 'sqlite_disk'
    database_path: Path = ROOT / 'runtime' / 'untracked.sqlite3'
    ttl_seconds: int = 1800
    cleanup_interval_seconds: int = 60

    @classmethod
    def load(cls):
        path = Path(os.environ.get('AGENTCHESS_ADAPTIVE_CONFIG', ROOT / 'config/adaptive_learning.json'))
        raw = json.loads(path.read_text(encoding='utf-8'))['temporary_sessions']
        dbpath = Path(os.environ.get('AGENTCHESS_TEMP_DB', raw.get('database_path', 'runtime/untracked.sqlite3')))
        if not dbpath.is_absolute():
            dbpath = ROOT / dbpath
        result = cls(raw['storage'], dbpath, int(raw.get('ttl_seconds', 1800)),
                     int(raw.get('cleanup_interval_seconds', 60)))
        if result.storage not in ('memory', 'sqlite_disk'):
            raise ValueError('temporary_sessions.storage must be memory or sqlite_disk')
        if min(result.ttl_seconds, result.cleanup_interval_seconds) <= 0:
            raise ValueError('Temporary session timeouts must be positive')
        return result


@dataclass(frozen=True)
class Workspace:
    store: 'TemporaryStore'
    user_id: int
    generation: str


class TemporaryStore:
    def __init__(self, permanent_db, settings: Settings):
        self.permanent = Path(permanent_db).resolve(strict=True)
        self.settings = settings
        self.mutex = threading.RLock()
        self.last_seen = {}
        self.generations = {}
        self.anchor = None
        self.lock_fd = None
        self.closed = False
        self.path = None
        if settings.storage == 'memory':
            self.uri = 'file:agentchess_free_' + uuid.uuid4().hex + '?mode=memory&cache=shared'
        elif settings.storage == 'sqlite_disk':
            self._prepare_disk(settings.database_path)
        else:
            raise ValueError('Unknown temporary storage')
        try:
            self.anchor = sqlite3.connect(self.uri, uri=True, check_same_thread=False, timeout=30)
            self.anchor.execute('PRAGMA journal_mode=DELETE' if self.path else 'PRAGMA journal_mode=MEMORY')
            self.anchor.execute('PRAGMA secure_delete=ON')
            self.anchor.execute(f'PRAGMA application_id={APP_ID}')
            self.anchor.executescript(DDL)
            self.anchor.commit()
        except BaseException:
            self.close()
            raise

    def _prepare_disk(self, path):
        path = Path(path).absolute()
        # Never accept a symlink, primary database, or an existing unrelated DB.
        if path.is_symlink() or path.resolve() == self.permanent:
            raise ValueError('Temporary database must be a distinct non-symlink file')
        if path.exists() and os.path.samefile(path, self.permanent):
            raise ValueError('Temporary database aliases permanent database')
        parent = path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if parent.is_symlink() or stat.S_IMODE(parent.stat().st_mode) & 0o077:
            raise PermissionError(f'Temporary database directory must be private (chmod 700): {parent}')
        lock_path = path.with_name(path.name + '.lock')
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException:
            os.close(fd)
            raise RuntimeError('Temporary SQLite already owned by another process; use one worker')
        try:
            if path.exists():
                if not path.is_file() or path.stat().st_nlink != 1:
                    raise ValueError('Temporary database must be a regular, non-hardlinked file')
                # Read the SQLite header directly: a hot rollback journal after
                # a crash might require recovery even for a read-only connection.
                with path.open('rb') as old:
                    header = old.read(100)
                if header[:16] != b'SQLite format 3\x00' or int.from_bytes(header[68:72], 'big') != APP_ID:
                    raise ValueError('Refusing to overwrite an unrelated SQLite database')
                # Startup discards the previous disposable workspace, including
                # journals from an interrupted run. Do not delete arbitrary paths.
                self._unlink(path)
            elif any(Path(str(path) + s).exists() for s in ('-journal', '-wal', '-shm')):
                raise RuntimeError('Orphan temporary SQLite sidecar; inspect before removing')
            new_fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            os.close(new_fd)
        except BaseException:
            os.close(fd)
            raise
        self.lock_fd = fd
        self.path = path
        self.uri = path.as_uri() + '?mode=rw'

    @staticmethod
    def _unlink(path):
        for suffix in ('-journal', '-wal', '-shm', ''):
            Path(str(path) + suffix).unlink(missing_ok=True)

    def acquire(self, uid):
        with self.mutex:
            self.expire()
            if self.closed:
                raise RuntimeError('Temporary store closed')
            self.last_seen[uid] = time.monotonic()
            generation = self.generations.setdefault(uid, uuid.uuid4().hex)
            return Workspace(self, uid, generation)

    def connect(self, handle):
        with self.mutex:
            if self.closed or self.generations.get(handle.user_id) != handle.generation:
                raise RuntimeError('Temporary session expired')
            c = sqlite3.connect(self.uri, uri=True, timeout=30, factory=ClosingConnection)
            try:
                c.row_factory = sqlite3.Row
                c.execute('PRAGMA foreign_keys=ON')
                c.execute('PRAGMA secure_delete=ON')
                c.execute('PRAGMA temp_store=MEMORY')
                c.execute('ATTACH DATABASE ? AS catalog', (self.permanent.as_uri() + '?mode=ro',))
                c.set_authorizer(_authorize)
                return c
            except BaseException:
                c.close()
                raise

    def clear_exercise(self, uid, keep_session):
        """Keep the newly created session and drop obsolete exercise state."""
        with self.mutex, self.anchor:
            self.anchor.execute('DELETE FROM exercise_sessions WHERE user_id=? AND id<>?', (uid, keep_session))
            self.anchor.execute('DELETE FROM attempts WHERE user_id=?', (uid,))

    def clear(self, uid):
        with self.mutex:
            if self.closed:
                return
            with self.anchor:
                for table in ACTIVITY_TABLES:
                    self.anchor.execute(f'DELETE FROM {table} WHERE user_id=?', (uid,))
            self.last_seen.pop(uid, None)
            self.generations.pop(uid, None)

    def expire(self):
        with self.mutex:
            current = time.monotonic()
            for uid, last in list(self.last_seen.items()):
                if current - last >= self.settings.ttl_seconds:
                    self.clear(uid)

    def close(self):
        with self.mutex:
            if self.closed:
                return
            self.closed = True
            try:
                if self.anchor is not None:
                    self.anchor.close()
                if self.path is not None:
                    self._unlink(self.path)
            finally:
                if self.lock_fd is not None:
                    os.close(self.lock_fd)
                self.last_seen.clear()
                self.generations.clear()
