# Copyright 2025 Remy Blank <remy@c-space.org>
# SPDX-License-Identifier: MIT

import collections
import contextlib
import datetime
import re
import sqlite3
import textwrap
import threading
import time

import prometheus_client as pc
import xxhash

from . import context, metrics, util

metrics.gauge(
    name='db_size', unit="bytes", labels=('db', 'part'),
    documentation="The size of database parts.")
db_open_connections = pc.Gauge(
    subsystem='db', name='open_connections', labelnames=('db', 'mode', 'pool'),
    documentation="The number of open database connections.")
db_transaction_duration = pc.Histogram(
    subsystem='db', name='transaction_duration', unit='seconds',
    labelnames=('db', 'mode', 'tags'),
    buckets=metrics.buckets(schema=1, min=0.0001, max=10.0),
    documentation="The duration of database transactions.")


def to_datetime(nsec):
    return None if nsec is None else util.nsec_to_datetime(nsec)


def to_nsec(dt, default=None):
    return default if dt is None else util.datetime_to_nsec(dt)


def placeholders(args): return ', '.join('?' * len(args))


class Error(Exception): pass
client_errors = (sqlite3.DataError, sqlite3.IntegrityError)


class Cursor(sqlite3.Cursor):
    # Disable the generic query functions. Use query(), update() and
    # update_many() instead.
    def execute(self, *args, **kwargs):
        raise NotImplementedError("execute")

    def executemany(self, *args, **kwargs):
        raise NotImplementedError("executemany")

    def executescript(self, *args, **kwargs):
        # executescript() executes a COMMIT first if autocommit is
        # LEGACY_TRANSACTION_CONTROL and there is a pending transaction.
        raise NotImplementedError("executescript")

    def create(self, sql, params=()):
        # As a general rule (see <https://www.sqlite.org/withoutrowid.html>):
        #  - Tables with an integer primary key should not be "without rowid"
        #  - Tables with a non-integer or composite primary key where the
        #    average size of a row doesn't exceed 1/20 of the page size (200
        #    bytes for 4KiB pages) should be "without rowid".
        sql = textwrap.dedent(sql.lstrip('\n').rstrip())
        if not sql.endswith(';'): sql += ';'
        return self.update(sql, params)

    query = update = sqlite3.Cursor.execute
    update_many = sqlite3.Cursor.executemany

    def row(self, sql, params=(), default=None):
        for row in self.query(sql, params): return row
        return default


class Connection(sqlite3.Connection):
    def __init__(self, uri, /, **kwargs):
        self.database = kwargs.pop('database')
        self.mode = kwargs.pop('mode')
        self.pool = kwargs.pop('pool')
        super().__init__(uri, **kwargs)
        self.__open = db_open_connections.labels(
            self.database.type, self.mode, self.pool)
        self.__open.inc()

    def close(self):
        self.__open.dec()
        super().close()

    def __enter__(self):
        self.__start = time.monotonic()
        db = super().__enter__()
        if self.autocommit == sqlite3.LEGACY_TRANSACTION_CONTROL:
            try:
                db.update(f"begin {db.isolation_level or ''}")
            except BaseException:
                db.rollback()
                raise
        self._after_commit = []
        return db

    def __exit__(self, typ, value, tb):
        res = super().__exit__(typ, value, tb)
        duration = time.monotonic() - self.__start
        db_transaction_duration \
            .labels(self.database.type, self.mode,
                    ','.join(sorted(context.tags.get()))) \
            .observe(duration)
        if typ is None:
            for fn in self._after_commit: fn()
        del self._after_commit
        return res

    def after_commit(self, fn):
        self._after_commit.append(fn)

    # These functions make it easy to forget closing cursors. Disable them.
    def execute(self, *args, **kwargs):
        raise NotImplementedError("execute")

    def executemany(self, *args, **kwargs):
        raise NotImplementedError("executemany")

    def executescript(self, *args, **kwargs):
        # executescript() executes a COMMIT first if autocommit is
        # LEGACY_TRANSACTION_CONTROL and there is a pending transaction.
        raise NotImplementedError("executescript")

    def cursor(self):
        return contextlib.closing(super().cursor(Cursor))

    def update(self, sql, params=(), /):
        with self.cursor() as cur:
            cur.update(sql, params)

    def update_many(self, sql, params, /):
        with self.cursor() as cur:
            cur.update_many(sql, params)

    def row(self, sql, params=(), /, default=None):
        with self.cursor() as cur:
            return cur.row(sql, params, default)

    def meta(self, key, default=None):
        return self.row("select value from meta where key = ?",
                        (key,), default=(default,))[0]

    @property
    def local(self):
        local = self.meta('local', None)
        # TODO(0.79): Remove fallback to 'dev'
        if local is None: local = self.meta('dev', False)
        return local

    def check_foreign_keys(self):
        violations = []
        with self.cursor() as cur, self.cursor() as cur2:
            cur2.row_factory = sqlite3.Row
            for r, i, t, c in cur.query("pragma foreign_key_check"):
                rcs, tcs = [], []
                for row in cur2.query(f"pragma foreign_key_list({r})"):
                    if row['id'] != c: continue
                    rcs.append(row['from'])
                    tcs.append(row['to'])
                rowid = f"[{i}]" if i is not None else ''
                rcs = ", ".join(rcs)
                tcs = ", ".join(tcs)
                violations.append(f"{r}{rowid} ({rcs}) references {t} ({tcs})")
        if violations:
            raise Exception(
                f"Foreign key check failed:\n  {"\n  ".join(violations)}")

    def check_integrity(self):
        with self.cursor() as cur:
            issues = [i for i, in cur.query("pragma integrity_check")]
        if issues == ['ok']: return
        raise Exception(f"Integrity check failed:\n  {"\n  ".join(issues)}")


class ConnNamespace:
    def __init__(self, db): self.db = db
    def __getattr__(self, name): return getattr(self.db, name)


class PoolLocal(threading.local):
    def __init__(self): self.db = None


class ConnectionPool:
    def __init__(self, database, config, **kwargs):
        self.database = database
        self.cache = config.get('cache', 'private')
        self.per_thread = config.get('per_thread', False)
        if self.per_thread: self._local = PoolLocal()
        self.affinity_pools = config.get('affinity_pools', 64)
        self.kwargs = kwargs
        self.lock = threading.Lock()
        self.pools = collections.defaultdict(list)

    def close(self):
        with self.lock:
            pools, self.pools = self.pools, None
        for pool in pools.values():
            for db in pool: db.close()

    def get(self, affinity=None):
        if self.per_thread and (th := threading.current_thread()).tdoc_in_pool:
            if (db := self._local.db) is None:
                db = self._local.db = self.database._connect(
                    cache=self.cache, pool='@t', thread_local=True,
                    **self.kwargs)
                th.context.on_exit(db.close)
            return db
        if affinity is not None and (ap := self.affinity_pools) > 0:
            key = f'A{xxhash.xxh3_64_intdigest(affinity) % ap:x}'
        else:
            key = '@'
        with self.lock:
            if (pools := self.pools) and (pool := pools.get(key)):
                return pool.pop()
        return self.database._connect(cache=self.cache, pool=key, **self.kwargs)

    def release(self, db):
        if db.pool == '@t': return
        with self.lock:
            if (pools := self.pools) is not None:
                pools[db.pool].append(db)
        if pools is None: db.close()


def _regexp(pat, v):
    if not isinstance(v, str): return
    return re.fullmatch(pat, v) is not None


class Database:
    Connection = Connection
    WriteConnection = Connection

    def __init__(self, *, config, type, aio, mem_name=None):
        self.config = config
        self.type = type
        self.aio = aio
        self.mem_name = mem_name
        self.path = config.path('path')
        if self.path is None and not mem_name:
            raise Exception("No database path defined")
        self.timeout = config.get('timeout', 5)
        self.cached_statements = config.get('cached_statements', 128)
        self.pragma = config.get('pragma', {}).copy()
        # The defaults are based on <https://kerkour.com/sqlite-for-servers>.
        self.pragma.setdefault('synchronous', 'normal')
        self.pragma.setdefault('cache_size', -250000)
        self.pragma.setdefault('temp_store', 'memory')
        self.write_isolation_level = config.get('write.isolation_level',
                                                'immediate')
        self._mem_db = None
        self._read_pool = ConnectionPool(self, config.sub('read'), mode='ro')
        self._write_lock = threading.Lock()
        self._write = None

    @property
    def exists(self): return self.path is not None and self.path.exists()

    def version(self, db):
        version = db.meta('version')
        latest = max(v for v, _ in self.versions())
        return version, latest

    def check_version(self, on_upgrade=None):
        if self.path is None: return
        if not self.exists:
            if on_upgrade is not None and on_upgrade(self, None, None, None):
                return
            raise Exception(f"Database not found: {self.path}")
        with self.connect(mode='rw') as db:
            with db: version, latest = self.version(db)
            if version == latest: return
            if on_upgrade is not None and on_upgrade(self, db, version, latest):
                return
        raise Exception("Database version mismatch "
                        f"(current: {version}, want: {latest}): {self.path}")

    def __enter__(self):
        if self.path is None:
            self._mem_db = self._connect(mode='ro')
            self.create(local=True)  # Create in-memory DB
        self.metrics_db = self._connect(mode='ro')
        self.page_size = self.metrics_db.row("pragma page_size")[0]
        self.metrics_stop = metrics.collect(self.set_metrics)
        return self

    def __exit__(self, typ, value, tb):
        self.metrics_stop()
        self._read_pool.close()
        with self._write_lock:
            if (db := self._write) is not None:
                db.close()
                self._write = None
        if self._mem_db is not None:
            self._mem_db.close()
            self._mem_db = None

    def set_metrics(self, metrics):
        with self.metrics_db as db:
            page_count = db.row("pragma page_count")[0]
            freelist_count = db.row("pragma freelist_count")[0]
        db_size = metrics['db_size']
        db_size.add_metric((self.type, "used"),
                           (page_count - freelist_count) * self.page_size)
        db_size.add_metric((self.type, "free"), freelist_count * self.page_size)

    def connect(self, **kwargs):
        return contextlib.closing(self._connect(**kwargs))

    def _connect(self, *, mode, path=False, isolation_level=None,
                 cache='private', pool='', thread_local=False):
        if path is False: path = self.path
        if isolation_level is None: isolation_level = self.write_isolation_level
        uri = f'{path.as_uri()}?mode={mode}&cache={cache}' if path is not None \
              else f'file:{self.mem_name}?mode=memory&cache=shared'
        factory = self.WriteConnection if 'rw' in mode else self.Connection
        # Some pragmas cannot be used or are ineffective within a transaction,
        # and autocommit=False always has a transaction open. Open the
        # connection with autocommit=True, then switch after configuration.
        db = sqlite3.connect(uri, uri=True, timeout=self.timeout,
                             cached_statements=self.cached_statements,
                             factory=factory, autocommit=True,
                             isolation_level=isolation_level,
                             check_same_thread=thread_local, database=self,
                             mode=mode[:2], pool=pool)
        with db.cursor() as cur:
            cur.update("pragma journal_mode = wal")
            cur.update("pragma foreign_keys = on")
            for k, v in self.pragma.items(): cur.update(f"pragma {k} = {v}")
        db.autocommit = sqlite3.LEGACY_TRANSACTION_CONTROL \
                        if 'rw' in mode and db.isolation_level \
                        else False
        db.create_function('regexp', 2, _regexp, deterministic=True)
        return db

    @contextlib.contextmanager
    def read(self, affinity=None):
        rdb = self._read_pool.get(affinity)
        try:
            with rdb as db: yield db
        finally:
            self._read_pool.release(rdb)

    @property
    @contextlib.contextmanager
    def write(self):
        with self._write_lock:
            if (wdb := self._write) is None:
                wdb = self._write = self._connect(mode='rw')
            with wdb as db: yield db

    def backup(self, db, dest):
        if dest.exists(): raise Exception("Backup destination already exists")
        dest.touch(0o600)
        with self.connect(path=dest, mode='rwc') as ddb:
            db.backup(ddb)

    def create(self, version=None, local=False):
        self._version_valid(version)
        if self.exists: raise Exception(f"Database already exists: {self.path}")
        if self.path is not None: self.path.touch(0o600)
        with self.connect(mode='rwc', isolation_level='immediate') as db:
            db.update("pragma foreign_keys = off")
            with db:
                to_version = self._upgrade(db, from_version=0,
                                           to_version=version, local=local)
            return to_version

    def upgrade(self, version=None, on_version=None):
        self._version_valid(version)
        with self.connect(mode='rw', isolation_level='immediate') as db:
            db.update("pragma foreign_keys = off")
            with db:
                from_version = db.meta('version')
                to_version = self._upgrade(db, from_version=from_version,
                                           to_version=version, local=db.local,
                                           on_version=on_version)
        return from_version, to_version

    def _version_valid(self, version):
        if version is None: return
        for v, _ in self.versions():
            if v == version: return
        raise Exception(f"Invalid database version: {version}")

    def _upgrade(self, db, from_version, to_version, local, on_version=None):
        now = time.time_ns()
        version = from_version
        for v, fn in self.versions(from_version + 1):
            if to_version is not None and v > to_version: break
            if on_version is not None: on_version(v)
            # For complex schema upgrades, follow:
            # https://sqlite.org/lang_altertable.html#making_other_kinds_of_table_schema_changes
            with db.cursor() as cur:
                # Use cur.connection.cursor() to get more cursors.
                fn(cur, local, now)
                cur.update("""
                    insert or replace into meta (key, value)
                        values ('version', ?)
                """, (v,))
            db.check_foreign_keys()
            db.check_integrity()
            version = v
        return version

    def versions(self, version=1):
        while True:
            if (fn := getattr(self, f'version_{version}', None)) is None:
                return
            yield version, fn
            version += 1

    def version_1(self, cur, local, now):
        cur.create("""
            create table meta (
                key text primary key,
                value any
            ) strict, without rowid
        """)
        cur.update("insert into meta values ('local', ?)", (bool(local),))
