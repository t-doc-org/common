# Copyright 2025 Remy Blank <remy@c-space.org>
# SPDX-License-Identifier: MIT

from collections import abc
import contextlib
import datetime
import functools
import gzip
import json
import logging
from logging import handlers
import os
import queue
import shutil
import threading
import time
import traceback

import prometheus_client as pc
import xxhash

from . import config as _config, console, context, database, util

logging.addLevelName(1000, 'DISABLED')
globals().update(logging.getLevelNamesMapping())

# The default format strings.
default_stream_format = \
    '{levelc}{leveli}{NORM}' \
    ' {LBLACK}[{NORM}{ctxc}{ctxs:20}{NORM}{LBLACK}]{NORM} {message}'
default_file_format = '{asctime} {leveli} [{ctxs:20}] [{name}] {message}'
default_query_format = \
    '{asctime} {levelc}{leveli}{NORM}' \
    ' {LBLACK}[{NORM}{ctxc}{ctxs:20}{NORM}{LBLACK}]{NORM}' \
    ' {LBLACK}[{NORM}{LBLUE}{name}{NORM}{LBLACK}]{NORM} {message}'


log_entries = pc.Counter(
    subsystem='log', name='entries', labelnames=('level',),
    documentation="A count of log entries.")
log_events = pc.Counter(
    subsystem='log', name='events', labelnames=('event',),
    documentation="A count of log events.")


class Logger(logging.Logger):
    def _log(self, level, msg, args, exc_info=None, extra=None,
             stack_info=False, stacklevel=1, debug=False, **kwargs):
        if debug and not self.root._debug: return
        if kwargs: args = (kwargs,)
        super()._log(level, msg, args, exc_info=exc_info, extra=extra,
                     stack_info=stack_info, stacklevel=stacklevel + 1)

    @property
    def p(self): return util.Partialer(self)


logging.setLoggerClass(Logger)
logger = logging.getLogger
_log = logger(__name__)


class CtxFilter(logging.Filter):
    def filter(self, rec):
        if not hasattr(rec, 'ctx'):
            if (v := context.ctx.get(None)) is not None:
                rec.ctx = v
            elif (t := util.current_task()) is not None:
                rec.ctx = t.get_name()
            else:
                rec.ctx = threading.current_thread().name
        return True


def to_level(v):
    try: return int(v)
    except ValueError: pass
    ln = logging.getLevelName(v.upper())
    if isinstance(ln, int): return ln
    raise ValueError(f"Invalid level: {v}")


def get_kwarg(rec, name, default=None):
    if (args := rec.args) and isinstance(args, abc.Mapping):
        return args.get(name, default)
    return default


def normalize_record(rec):
    if not hasattr(rec, 'message'): rec.message = rec.getMessage()
    if rec.exc_info and not rec.exc_text:
        parts = traceback.format_exception(
            *rec.exc_info, limit=get_kwarg(rec, 'exc_limit', None),
            chain=get_kwarg(rec, 'exc_chain', True))
        if parts and (last := parts[-1])[-1:] == "\n": parts[-1] = last[:-1]
        rec.exc_text = "".join(parts)
        rec.exc_info = None


class Formatter(logging.Formatter):
    def __init__(self, fmt, *args, utc=True, attrs=None, **kwargs):
        super().__init__(fmt, *args, style='{', **kwargs)
        self.fmt = fmt
        self.utc = utc
        self.attrs = attrs if attrs is not None else console.nop_seqs

    def format(self, rec):
        normalize_record(rec)
        return super().format(rec).replace("\n", "\n  ")

    def formatMessage(self, rec):
        return self.fmt.format_map(SafeRecFormat(rec.__dict__, self.attrs))

    def formatTime(self, rec, datefmt=None):
        dt = datetime.datetime.fromtimestamp(rec.created, datetime.UTC)
        t = dt.replace(tzinfo=None).isoformat(timespec='microseconds') + 'Z' \
            if self.utc else dt.astimezone().isoformat(timespec='microseconds')
        a = self.attrs
        h, m, d, n = a['LCYAN'], a['CYAN'], a['LBLACK'], a['NORM']
        return f'{m}{t[:10]}{d}{t[10:11]}{m}{t[11:17]}{h}{t[17:23]}' \
               f'{m}{t[23:26]}{d}{t[26:]}{n}'


class Missing:
    def __str__(self): return '<missing>'
    def __repr__(self): return '<missing>'
    def __format__(self, fmt): return '<missing>'


class SafeFormat:
    __slots__ = ('__v',)

    def __init__(self, v): self.__v = v
    def __str__(self): return str(self.__v)
    def __repr__(self): return repr(self.__v)
    def __format__(self, fmt): return format(self.__v, fmt)

    def __getitem__(self, key):
        try: return SafeFormat(self.__v[key])
        except Exception: return _missing

    def __getattr__(self, key):
        try: return SafeFormat(getattr(self.__v, key))
        except Exception: return _missing

_missing = SafeFormat(Missing())


_ctx_colors = ['RED', 'GREEN', 'YELLOW', 'BLUE', 'MAGENTA', 'CYAN',
               'LRED', 'LGREEN', 'LYELLOW', 'LBLUE', 'LMAGENTA', 'LCYAN']

def _ctxc(rec, attrs):
    h = xxhash.xxh3_64_intdigest(rec.get('ctx', '').encode())
    return attrs[_ctx_colors[h % len(_ctx_colors)]]


def _levelc(rec, attrs):
    level = rec.get('levelno', logging.NOTSET)
    color = 'LBLACK' if level < logging.INFO \
            else 'GREEN' if level < logging.WARNING \
            else 'YELLOW' if level < logging.ERROR \
            else 'LRED' if level < logging.CRITICAL else 'BOLD'
    return attrs[color]


class SafeRecFormat(SafeFormat):
    __slots__ = ('__a',)
    __f = {
        'ctxc': _ctxc,
        'ctxs': lambda rec, attrs: rec.get('ctx', '')[:20],
        'levelc': _levelc,
        'leveli': lambda rec, attrs: rec.get('levelname', '?')[:1],
    }

    def __init__(self, v, a):
        super().__init__(v)
        self.__a = a

    def __getitem__(self, key):
        if (v := self.__a.get(key)) is not None: return v
        if (fn := self.__f.get(key)) is not None:
            return fn(self._SafeFormat__v, self.__a)
        return super().__getitem__(key)

    def __getattr__(self, key):
        if (v := self.__a.get(key)) is not None: return v
        if (fn := self.__f.get(key)) is not None:
            return fn(self._SafeFormat__v, self.__a)
        return super().__getattr__(key)


class QueueHandler(handlers.QueueHandler):
    def prepare(self, rec): return rec


class MetricHandler(logging.Handler):
    def emit(self, rec):
        log_entries.labels(logging.getLevelName(rec.levelno)).inc()
        if (event := get_kwarg(rec, 'event')) is not None:
            log_events.labels(event).inc()


class TimedRotatingFileHandler(handlers.TimedRotatingFileHandler):
    def __init__(self, *args, perms, **kwargs):
        self._perms = perms
        kwargs.pop('delay', None)  # Interferes with setting perms
        super().__init__(*args, **kwargs)
        with contextlib.suppress(OSError):
            os.fchmod(self.stream.fileno(), self._perms)

    def doRollover(self):
        super().doRollover()
        with contextlib.suppress(OSError):
            os.fchmod(self.stream.fileno(), self._perms)


def compress(src, dst):
    with open(src, 'rb') as inp, gzip.open(dst, 'wb') as out:
        os.fchmod(out.fileobj.fileno(), os.stat(inp.fileno()).st_mode & 0o777)
        shutil.copyfileobj(inp, out)
    os.remove(src)


@contextlib.contextmanager
def configure(*, config=None, level=WARNING, stderr=None, stream=False,
              aio=None, debug=False, on_upgrade=None, db_logs=True):
    if config is None: config = _config.Server({})
    transport = config.get('transport', 'queue')

    logging.raiseExceptions = debug
    logging.lastResort = logging.NullHandler()

    root = logging.getLogger()
    root._debug = debug
    root.setLevel(config.get('level', level))
    loggers = config.get('loggers', {})
    for name in loggers.keys():
        lg = logger(name)
        cfg = loggers.get(name, {})
        if (v := cfg.get('level')) is not None: lg.setLevel(v)

    ctx_filter = CtxFilter()
    with contextlib.ExitStack() as stack:
        stack.callback(logging.shutdown)
        hs = [MetricHandler()]

        if stderr is not None and \
                (c := config.sub('stream')).get('enabled', stream):
            sh = logging.StreamHandler(stream=stderr)
            sh.setLevel(c.get('level', NOTSET))
            stack.callback(sh.flush)
            sh.setFormatter(Formatter(c.get('format', default_stream_format),
                                      attrs=console.color_tags(stderr)))
            hs.append(sh)

        for c in config.subs('files'):
            if not c.get('enabled', True): continue
            if (path := c.path('path')) is None: continue
            fh = TimedRotatingFileHandler(
                path, encoding='utf-8', utc=True,
                perms=c.get('permissions', 0o600),
                when=c.get('rotate.when', 'W6'),
                interval=c.get('rotate.interval', 1),
                backupCount=c.get('rotate.keep', 4))
            if c.get('compress', True):
                fh.namer = lambda n: f'{n}.gz'
                fh.rotator = compress
            fh.setLevel(c.get('level', NOTSET))
            fh.setFormatter(Formatter(c.get('format', default_file_format)))
            hs.append(fh)

        for c in config.subs('databases'):
            if not db_logs or not c.get('enabled', True): continue
            lst = LogStore(config=c, aio=aio, stderr=stderr)
            lst.check_version(on_upgrade)
            stack.enter_context(lst)
            dbh = DatabaseHandler(lst)
            dbh.setLevel(c.get('level', NOTSET))
            hs.append(dbh)

        if not hs:
            pass
        elif transport == 'none':
            for h in hs:
                h.addFilter(ctx_filter)
                root.addHandler(h)
        elif transport == 'queue':
            q = queue.Queue()
            # TODO(py-3.14): Use QueueListener as a context manager
            ql = handlers.QueueListener(q, *hs, respect_handler_level=True)
            ql.start()
            stack.callback(ql.stop)
            qh = QueueHandler(q)
            qh.setLevel(min(h.level for h in hs))
            qh.addFilter(ctx_filter)
            root.addHandler(qh)
        else:
            raise Exception(f"Invalid log transport: {transport}")

        _log.debug("Logs: transport=%(transport)s", transport=transport)
        stack.callback(lambda: _log.debug("Logs: stopping"))

        old_threading_excepthook = threading.excepthook
        def threading_excepthook(args):
            if args.exc_type == SystemExit: return
            try:
                thread = args.thread.name if (th := args.thread) is not None \
                         else threading.get_ident()
                _log.error("Uncaught exception in thread %(thread)s",
                           thread=thread, event='thread:exception',
                           exc_info=(args.exc_type, args.exc_value,
                                     args.exc_traceback))
            except BaseException:
                return old_threading_excepthook(args)
        threading.excepthook = threading_excepthook
        @stack.callback
        def restore(): threading.excepthook = old_threading_excepthook

        yield


class DatabaseHandler(logging.Handler):
    def __init__(self, store):
        super().__init__()
        self.store = store

    def emit(self, rec):
        try:
            normalize_record(rec)
            self.store.log(rec)
        except Exception:
            self.handleError(rec)

    def flush(self):
        self.store.flush()


def safe_time_ns(v):
    try: return int(v * 1e9)
    except Exception: return time.time_ns()


def safe_int(v):
    if v is None: return None
    try: return int(v)
    except Exception: return None


def safe_str(v):
    if v is None: return None
    try: return str(v)
    except Exception: return None


class JSONEncoder(json.JSONEncoder):
    def default(self, v):
        if isinstance(v, set): return tuple(v)
        try: return str(v)
        except Exception: pass
        try: return repr(v)
        except Exception: pass
        return f'<{v.__class__.__name__}>'

safe_json = JSONEncoder(skipkeys=True, separators=(',', ':')).encode


class Connection(database.Connection):
    def log(self, recs):
        rows = [(safe_time_ns(r.created), safe_json(r.__dict__),
                 safe_int(r.levelno), safe_str(r.message), safe_str(r.msg),
                 safe_json(r.args), safe_str(r.exc_text),
                 safe_str(r.stack_info), safe_str(r.name),
                 safe_str(getattr(r, 'ctx', None)), safe_str(r.pathname),
                 safe_int(r.lineno), safe_str(r.funcName))
                for r in recs]
        self.update_many("""
            insert into log (time, record, level, message, msg, args, exception,
                             stack_info, logger, ctx, file, line, function)
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, rows)

    def list(self, cur, *, rid=None, level=None, begin=None, end=None,
             where=None):
        terms, args = [], []
        def add_term(sql, arg):
            terms.append(sql)
            args.append(arg)
        if rid is not None: add_term("id > ?", rid)
        if level is not None: add_term("level >= ?", level)
        if begin is not None: add_term("time >= ?", database.to_nsec(begin))
        if end is not None: add_term("time < ?", database.to_nsec(end))
        if where is not None: terms.append(f"({where})")
        terms = f" where {" and ".join(terms)}" if terms else ""
        for rid, rec in cur.query(
                f"select id, record from log {terms} order by time", args):
            yield logging.makeLogRecord(json.loads(rec)), rid

    def purge(self, where):
        self.update(f"delete from log where {where}", {'now': time.time_ns()})


class LogStore(database.Database):
    WriteConnection = Connection = Connection

    def __init__(self, *, config, aio, stderr=None, **kwargs):
        super().__init__(config=config, type='logs', aio=aio, **kwargs)
        self.stderr = stderr
        self.flush_interval = config.get('flush_interval', 5)
        self.purge_interval = util.timedelta_to_nsec(util.parse_duration(
            config.get('purge_interval', '1h')))
        self.purge_specs = self.parse_retain(config.get('retain', '90d'))
        self.lock = threading.Condition(threading.Lock())
        self.queue = []

    @staticmethod
    def parse_retain(specs):
        if isinstance(specs, str): specs = [{'for': specs}]
        terms = []
        for spec in specs:
            d = util.timedelta_to_nsec(util.parse_duration(spec['for']))
            term = f"time < :now - {d}"
            if (v := spec.get('where')) is not None: term += f" and ({v})"
            terms.append(f"({term})")
        return " or ".join(terms)

    def __enter__(self):
        res = super().__enter__()
        self.flusher = threading.Thread(target=self._flush, name='log:flusher')
        with self.lock: self._stop = self._wake = False
        self.flusher.start()
        return res

    def __exit__(self, typ, value, tb):
        with self.lock:
            self._stop = True
            self.lock.notify()
        self.flusher.join()
        return super().__exit__(typ, value, tb)

    def log(self, rec):
        with self.lock: self.queue.append(rec)

    def flush(self):
        with self.lock:
            self._wake = True
            self.lock.notify()

    def _flush(self):
        recs = None
        next_purge = time.monotonic_ns() \
                     if self.purge_specs and self.purge_interval > 0 else None
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self._stop or self._wake,
                                   timeout=self.flush_interval)
                self._wake = False
                stop = self._stop
                if self.queue: recs, self.queue = self.queue, []
            if recs:
                try:
                    with context.tags.add('log'), self.write as db:
                        db.log(recs)
                except Exception as e:
                    if self.stderr is not None:
                        self.stderr.write(
                            f"Failed to insert {len(recs)} log rows: {e}\n")
                recs = None
            if stop: break
            if next_purge is None or (now := time.monotonic_ns()) < next_purge:
                continue
            try:
                with context.tags.add('purge'), self.write as db:
                    db.purge(self.purge_specs)
            except Exception as e:
                if self.stderr is not None:
                    self.stderr.write(f"Failed to purge log table: {e}\n")
            next_purge = now + self.purge_interval

    def version_1(self, cur, local, now):
        super().version_1(cur, local, now)
        # The log table is intentionally not "without rowid", because it doesn't
        # have a primary key.
        cur.create("""
            create table log (
                time integer not null,
                record text not null,
                level integer,
                message text,
                msg text,
                args text,
                exception text,
                stack_info text,
                logger text,
                ctx text,
                file text,
                line integer,
                function text
            ) strict
        """)
        cur.create("create index log_time on log (time)")

    def version_2(self, cur, local, now):
        # Rename the 'dev' key in meta to 'local'.
        if not any(cur.query("select 1 from meta where key = 'local'")):
            # The 'dev' key used to not be set for logs databases. Assume such
            # databases were local. The few non-local ones will have to be fixed
            # by hand.
            cur.update("""
                insert into meta values (
                    'local',
                    coalesce((select value from meta where key = 'dev'), 1))
            """)
            cur.update("delete from meta where key = 'dev'")

    def version_3(self, cur, local, now):
        # Make the log.rowid column explicit and autoincrement, to ensure
        # monotonicity.
        cur.create("""
            create table log_ (
                id integer primary key autoincrement,
                time integer not null,
                record text not null,
                level integer,
                message text,
                msg text,
                args text,
                exception text,
                stack_info text,
                logger text,
                ctx text,
                file text,
                line integer,
                function text
            ) strict
        """)
        cur.update("""
            insert into log_
                (id, time, record, level, message, msg, args, exception,
                 stack_info, logger, ctx, file, line, function)
            select rowid, time, record, level, message, msg, args, exception,
                   stack_info, logger, ctx, file, line, function
            from log order by rowid
        """)
        cur.update("drop index log_time")
        cur.update("drop table log")
        cur.update("alter table log_ rename to log")
        cur.create("create index log_time on log (time)")
