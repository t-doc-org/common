# Copyright 2024 Remy Blank <remy@c-space.org>
# SPDX-License-Identifier: MIT

import asyncio
import base64
import collections
from concurrent import futures
import contextlib
import contextvars
import functools
import gzip
import hashlib
import json
import pathlib
import re
import secrets
import threading
import time
from urllib import error, parse, request

import jwt
import prometheus_client as pc
from prometheus_client import exposition as pce

from . import config as _config, context, database, http, logs, metrics, \
              store, util, ws, wsgi

_log = logs.logger(__name__)

metrics.gauge(
    name='python_threads',
    documentation="The number of Python threads in the process.")
metrics.gauge(
    name='process_threads',
    documentation="The number of threads in the process.")
event_observables = pc.Gauge(
    subsystem='event', name='observables', labelnames=('name',),
    documentation="The number of active observables.")
event_watches = pc.Gauge(
    subsystem='event', name='watches', labelnames=('name',),
    documentation="The number of active watches placed on observables.")
event_observable_notifications = pc.Counter(
    subsystem='event', name='observable_notifications',
    labelnames=('name', 'kind'),
    documentation="A count of notifications sent by observables.")
event_watcher_notifications = pc.Counter(
    subsystem='event', name='watcher_notifications', labelnames=('name',),
    documentation="A count of notifications received by watchers.")


def handle_db_errors(fn):
    if (et := fn._endpoint_type) == 'wsgi':
        @functools.wraps(fn)
        def dfn(*args):
            try:
                yield from fn(*args)
            except database.client_errors:
                _log.exception("Store client error", exc_limit=-1,
                               exc_chain=False, event='store:error:client')
                raise http.Error(http.BAD_REQUEST)
            except database.Error as e:
                _log.exception("Store error", exc_limit=-1, exc_chain=False,
                               event='store:error')
                raise http.Error(http.BAD_REQUEST,
                                 e.args[0] if e.args else None)
    elif et == 'ws':
        @functools.wraps(fn)
        async def dfn(*args):
            try:
                return await fn(*args)
            except database.client_errors:
                _log.exception("Store client error", exc_limit=-1,
                               exc_chain=False, event='store:error:client')
                raise ws.Error(ws.INVALID_ARGUMENT)
            except database.Error as e:
                _log.exception("Store error", exc_limit=-1, exc_chain=False,
                               event='store:error')
                raise ws.Error(ws.INVALID_ARGUMENT,
                               e.args[0] if e.args else None)
    else:
        dfn = fn
    return dfn


def voter_id(ctx):
    return f'u:{uid:016x}' if (uid := ctx.user) is not None \
           else f'c:{cid}' if (cid := ctx.client) is not None else None


static_files = {
    '/robots.txt': ('text/plain', """\
User-agent: *
Disallow: /
"""),
}


class Api:
    def __init__(self, *, config, store, aio, base_path=''):
        self.config = config
        self.store = store
        self.aio = aio
        self.domain = config.get('deployment.domain')
        self.client_config = _config.Client(config.sub('client'))
        self.cache = http.Cache()
        self.events = EventsApi(self, config.sub('events'))
        self.auth = OidcAuthApi(self, config.sub('oidc'),
                                base_path=f'{base_path}/auth')

    def __enter__(self):
        self.on_exit = contextlib.ExitStack()
        self.on_exit.enter_context(self.events)
        self.on_exit.callback(metrics.collect(self.set_metrics))
        return self

    def __exit__(self, typ, value, tb):
        _log.debug("Api: stopping")
        self.on_exit.close()
        _log.debug("Api: done")

    def set_metrics(self, metrics):
        metrics['python_threads'].add_metric((), threading.active_count())
        with contextlib.suppress(OSError):
            stat = pathlib.Path('/proc/self/stat').read_text('utf-8')
            parts = stat.rsplit(')')[-1].split()
            metrics['process_threads'].add_metric((), int(parts[17]))

    @http.wrap_endpoints(handle_db_errors)
    def endpoints(self, disp):
        disp['wsgi'].pre(self.pre_wsgi)
        disp['ws'].connected(self.connected_ws)
        yield from http.endpoints(self)
        yield from http.sub_endpoints(self.events.endpoints(disp),
                                      wsgi='events', ws='events')
        yield from http.sub_endpoints(self.auth.endpoints(disp),
                                      wsgi='auth', ws='auth')

    def pre_wsgi(self, ctx, endpoint):
        if not ctx.local: ctx.domain = self.domain
        if endpoint._refresh_client: ctx.set_client_cookie()
        if not endpoint._authn: return
        if token := ctx.token:
            user = None
            try:
                with context.tags.add('auth'), self.store.read() as db:
                    user = db.tokens.authenticate(token)
            except Exception:
                _log.exception("Authentication failure", event='auth:error')
            if user is None: raise http.Error(http.UNAUTHORIZED)
            ctx.user = user
        if endpoint._refresh_token:  # Update cookie expiry
            ctx.set_token_cookie(ctx.token if ctx.user is not None else None)

    async def connected_ws(self, ctx):
        if not ctx.local: ctx.domain = self.domain
        ctx.set_client_cookie()
        if token := ctx.token:
            user = None
            try:
                async with util.in_thread():
                    with context.tags.add('auth'), self.store.read() as db:
                        user = db.tokens.authenticate(token)
            except Exception:
                _log.exception("Authentication failure", event='auth:error')
            if user is None: raise http.Error(http.UNAUTHORIZED)
            ctx.user = user
            ctx.set_token_cookie(token)  # Update cookie expiry
        else:
            ctx.set_token_cookie(None)

    def has_perm(self, ctx, db, perm, *, origin=None):
        if origin is None: origin = ctx.required_origin
        return db.users.has_perm(origin, ctx.user, perm)

    @wsgi.endpoint('', methods=(http.GET, http.HEAD), final=False, authn=False,
                   refresh_client=False, csrf=False)
    def wsgi_default(self, ctx):
        if (sf := static_files.get(ctx.path)) is None:
            raise http.Error(http.NOT_FOUND)
        mime_type, content = sf
        if isinstance(content, str): content = content.encode()
        ctx.respond(http.OK, [
            # TODO: Document why the Access-Control-* headers are needed
            ('Access-Control-Allow-Origin', '*'),
            ('Access-Control-Expose-Headers', '*'),
            ('Content-Type', mime_type),
            ('Content-Length', str(len(content))),
        ])
        return [b'' if ctx.method == http.HEAD else content]

    @wsgi.json_endpoint('health', methods=(http.GET, http.POST), csrf=False)
    def wsgi_health(self, ctx, req):
        return {'auth': ctx.user is not None}

    @ws.unary('health')
    async def ws_health(self, ctx, req):
        return {'auth': ctx.user is not None}

    @wsgi.endpoint('metrics', methods=(http.GET, http.OPTIONS),
                   require_authn=True, csrf=False)
    @context.tags.add('ep:metrics')
    def wsgi_metrics(self, ctx):
        origin = '' if ctx.local else o if (o := ctx.origin) is not None \
                 else ctx.server_origin
        with self.store.read() as db:
            ctx.check(self.has_perm(ctx, db, 'metrics:read', origin=origin))
        if ctx.method == http.OPTIONS:
            ctx.respond(http.OK, [('Allow', 'OPTIONS,GET')])
            return [b'']
        qs = parse.parse_qs(ctx.query)
        registry = pc.REGISTRY
        if (v := qs.get('name[]')) is not None:
            registry = registry.restricted_registry(v)
        encode, content_type = pce.choose_encoder(ctx.accept)
        headers = [('Cache-Control', 'no-store'),
                   ('Content-Type', content_type)]
        out = encode(registry)
        if pce.gzip_accepted(ctx.accept_encoding):
            headers.append(('Content-Encoding', 'gzip'))
            out = gzip.compress(out)
        ctx.respond(http.OK, headers)
        return [out]

    # TODO(1.3): Remove
    @wsgi.json_endpoint('editor', require_authn=True)
    @context.tags.add('ep:editor')
    def wsgi_editor(self, ctx, req):
        origin = ctx.required_origin
        instance = f'u:{ctx.user:016x}'
        if editor := req.get('init'):
            with self.store.read() as db:
                version, text = db.editors.text(origin, editor, instance)
                return {'version': version, 'text': text, 'instance': instance}
        elif editor := req.get('pull'):
            with self.store.read() as db:
                version = ctx.arg(req, 'version')
                initial_text, updates = db.editors.pull(origin, editor,
                                                        instance, version)
            resp = {'updates': updates}
            if initial_text is not None: resp['initial_text'] = initial_text
            return resp
        elif editor := req.get('push'):
            version, client, updates, text = ctx.args(
                req, 'version', 'client', 'updates', 'text')
            initial_text = req.get('initial_text')
            with self.store.write as db:
                success = db.editors.push(
                    origin, editor, instance, version, client,
                    updates, text, ctx.user, initial_text)
            return {'success': success}
        raise http.Error(http.BAD_REQUEST)

    @ws.unary('editor', require_authn=True, tags='ep:editor')
    async def ws_editor(self, ctx, req):
        origin = ctx.required_origin
        instance = f'u:{ctx.user:016x}'
        if editor := req.get('init'):
            async with util.in_thread():
                with self.store.read() as db:
                    version, text = db.editors.text(origin, editor, instance)
            return {'version': version, 'text': text, 'instance': instance}
        elif editor := req.get('pull'):
            version = ctx.arg(req, 'version')
            async with util.in_thread():
                with self.store.read() as db:
                    initial_text, updates = db.editors.pull(
                        origin, editor, instance, version)
            resp = {'updates': updates}
            if initial_text is not None: resp['initial_text'] = initial_text
            return resp
        elif editor := req.get('push'):
            version, client, updates, text = ctx.args(
                req, 'version', 'client', 'updates', 'text')
            initial_text = req.get('initial_text')
            async with util.in_thread():
                with self.store.write as db:
                    success = db.editors.push(
                        origin, editor, instance, version, client,
                        updates, text, ctx.user, initial_text)
            return {'success': success}
        raise ws.Error(ws.INVALID_ARGUMENT)

    @ws.server_stream('editor/history', require_authn=True, tags='ep:editor')
    async def ws_editor_history(self, ctx, req):
        origin = ctx.required_origin
        instance = f'u:{ctx.user:016x}'
        editor, version = ctx.args(req, 'editor', 'version')
        async with util.in_thread():
            with self.store.read() as db:
                initial_version, initial_text, updates = db.editors.history(
                    origin, editor, instance, version)
        await ctx.send({'initial_version': initial_version,
                        'initial_text': initial_text})
        last = len(updates) - 1
        for i, (dt, us) in enumerate(updates):
            await ctx.send({'t': dt.timestamp(), 'u': us}, final=i == last)

    # TODO(1.3): Remove
    @wsgi.json_endpoint('poll')
    @context.tags.add('ep:poll')
    def wsgi_poll(self, ctx, req):
        origin = ctx.required_origin
        with self.store.write as db:
            if polls := req.get('open'):
                ctx.check(self.has_perm(ctx, db, 'polls:control'))
                for poll in polls:
                    mode = ctx.arg(poll, 'mode',
                                   lambda v: v in ('single', 'multi'))
                    expires = None if (exp := poll.get('exp')) is None \
                              else time.time_ns() + exp * 1_000_000
                    db.polls.open(origin, ctx.arg(poll, 'id'), mode,
                                  ctx.arg(poll, 'answers'), expires)
            if ids := req.get('close'):
                ctx.check(self.has_perm(ctx, db, 'polls:control'))
                db.polls.close(origin, ids)
            if ids := req.get('results'):
                ctx.check(self.has_perm(ctx, db, 'polls:control'))
                db.polls.results(origin, ids, ctx.arg(req, 'value'))
            if ids := req.get('solutions'):
                ctx.check(self.has_perm(ctx, db, 'polls:control'))
                db.polls.solutions(origin, ids, ctx.arg(req, 'value'))
            if ids := req.get('clear'):
                ctx.check(self.has_perm(ctx, db, 'polls:control'))
                db.polls.clear(origin, ids)
            if 'vote' in req:
                id, answer, vote = ctx.args(req, 'id', 'answer', 'vote')
                if (voter := voter_id(ctx)) is None:
                    raise http.Error(http.BAD_REQUEST)
                db.polls.vote(origin, id, voter, answer, vote)
        return {}

    @ws.unary('poll', tags='ep:poll')
    async def ws_poll(self, ctx, req):
        origin = ctx.required_origin
        async with util.in_thread():
            with self.store.write as db:
                if polls := req.get('open'):
                    ctx.check(self.has_perm(ctx, db, 'polls:control'))
                    for poll in polls:
                        mode = ctx.arg(poll, 'mode',
                                       lambda v: v in ('single', 'multi'))
                        expires = None if (exp := poll.get('exp')) is None \
                                  else time.time_ns() + exp * 1_000_000
                        db.polls.open(origin, ctx.arg(poll, 'id'), mode,
                                      ctx.arg(poll, 'answers'), expires)
                if ids := req.get('close'):
                    ctx.check(self.has_perm(ctx, db, 'polls:control'))
                    db.polls.close(origin, ids)
                if ids := req.get('results'):
                    ctx.check(self.has_perm(ctx, db, 'polls:control'))
                    db.polls.results(origin, ids, ctx.arg(req, 'value'))
                if ids := req.get('solutions'):
                    ctx.check(self.has_perm(ctx, db, 'polls:control'))
                    db.polls.solutions(origin, ids, ctx.arg(req, 'value'))
                if ids := req.get('clear'):
                    ctx.check(self.has_perm(ctx, db, 'polls:control'))
                    db.polls.clear(origin, ids)
                if 'vote' in req:
                    id, answer, vote = ctx.args(req, 'id', 'answer', 'vote')
                    if (voter := voter_id(ctx)) is None:
                        raise ws.Error(ws.INVALID_ARGUMENT)
                    db.polls.vote(origin, id, voter, answer, vote)
        return {}

    # TODO(1.3): Remove
    @wsgi.json_endpoint('repo', require_authn=True)
    @context.tags.add('ep:repo')
    def wsgi_repo(self, ctx, req):
        if req.get('info'):
            with self.store.read() as db:
                enabled, prefix = db.repo.auth(ctx.user)
            return {'user': f'0x{ctx.user:016x}', 'enabled': enabled,
                    'prefix': prefix}
        if req.get('reset'):
            with self.store.write as db:
                if not db.repo.auth(ctx.user)[0]:
                    raise http.Error(http.FORBIDDEN)
                rounds = self.config.get('repo.bcrypt_rounds', 10)
                password = db.repo.new_password(ctx.user, rounds=rounds)
            return {'user': f'0x{ctx.user:016x}', 'password': password}
        raise http.Error(http.BAD_REQUEST)

    @ws.unary('repo', require_authn=True, tags='ep:repo')
    async def ws_repo(self, ctx, req):
        if req.get('info'):
            async with util.in_thread():
                with self.store.read() as db:
                    enabled, prefix = db.repo.auth(ctx.user)
            return {'user': f'0x{ctx.user:016x}', 'enabled': enabled,
                    'prefix': prefix}
        if req.get('reset'):
            async with util.in_thread():
                with self.store.write as db:
                    if not db.repo.auth(ctx.user)[0]:
                        raise ws.Error(ws.PERMISSION_DENIED)
                    rounds = self.config.get('repo.bcrypt_rounds', 10)
                    password = db.repo.new_password(ctx.user, rounds=rounds)
            return {'user': f'0x{ctx.user:016x}', 'password': password}
        raise ws.Error(ws.INVALID_ARGUMENT)

    # TODO(1.3): Remove
    @wsgi.json_endpoint('solutions', require_authn=True)
    @context.tags.add('ep:solutions')
    def wsgi_solutions(self, ctx, req):
        origin = ctx.required_origin
        page = ctx.arg(req, 'page')
        show = ctx.arg(req, 'show', lambda v: v in ('show', 'hide'))
        with self.store.write as db:
            ctx.check(self.has_perm(ctx, db, 'solutions:write'))
            db.solutions.set_show(origin, page, show)
        return {}

    @ws.unary('solutions', require_authn=True, tags='ep:solutions')
    async def ws_solutions(self, ctx, req):
        origin = ctx.required_origin
        page = ctx.arg(req, 'page')
        show = ctx.arg(req, 'show', lambda v: v in ('show', 'hide'))
        async with util.in_thread():
            with self.store.write as db:
                ctx.check(self.has_perm(ctx, db, 'solutions:write'))
                db.solutions.set_show(origin, page, show)
        return {}

    # TODO(1.3): Remove
    @wsgi.json_endpoint('user', require_authn=True)
    @context.tags.add('ep:user')
    def wsgi_user(self, ctx, req):
        origin = ctx.required_origin
        with self.store.read() as db: info = db.users.info(origin, ctx.user)
        return info

    @ws.unary('user', require_authn=True, tags='ep:user')
    async def ws_user(self, ctx, req):
        origin = ctx.required_origin
        async with util.in_thread():
            with self.store.read() as db:
                return db.users.info(origin, ctx.user)

    # TODO(1.4): Remove
    @wsgi.json_endpoint('config')
    def wsgi_config(self, ctx, req):
        return self.client_config.get(ctx.local, ctx.version,
                                      ctx.required_origin, ctx.client, ctx.user)

    @ws.unary('config')
    async def ws_config(self, ctx, req):
        return self.client_config.get(ctx.local, ctx.version,
                                      ctx.required_origin, ctx.client, ctx.user)


class EventsApi:
    def __init__(self, api, config):
        self.api = api
        self.config = config
        self.exec = self.odb = None
        self.db_affinity = config.get('observable_db_affinity', 'none')
        self.lock = threading.Lock()
        self.observables = {}
        self.watchers = {}
        self._stop_watchers = False
        self._last_watcher = None

    def endpoints(self, disp):
        yield from http.endpoints(self)

    def __enter__(self):
        self.on_exit = contextlib.ExitStack()
        if (size := self.config.get('thread_pool', 0)) > 0:
            self.exec = self.on_exit.enter_context(
                futures.ThreadPoolExecutor(max_workers=size,
                                           thread_name_prefix='events'))
        if self.db_affinity == 'single' and size == 1:
            self.odb = self.on_exit.enter_context(
                self.api.store.connect(mode='ro'))
        return self

    def __exit__(self, typ, value, tb):
        with self.lock:
            self._stop_watchers = True
            watchers = list(self.watchers.values())
        for w in watchers: w.stop()
        self.on_exit.close()

    def add_observable(self, obs):
        with self.lock:
            if (o := self.observables.get(obs.key)) is not None:
                event_observables.labels(o.name).dec()
            self.observables[obs.key] = obs
            event_observables.labels(obs.name).inc()

    def remove_observable(self, obs):
        with self.lock:
            if self.observables.get(obs.key) is not obs: return
            self.observables.pop(obs.key, None)
            event_observables.labels(obs.name).dec()

    def find_observable(self, req, ctx):
        if (cls := DynObservable.lookup(req['name'])) is not None:
            cls.normalize(req, ctx)
        key = Observable.hash(req)
        with self.lock:
            if (obs := self.observables.get(key)) is not None:
                if not obs.stopping: return obs
            if cls is not None:
                new_obs = cls(key, req, self)
                if obs is not None:
                    event_observables.labels(obs.name).dec()
                self.observables[new_obs.key] = new_obs
                event_observables.labels(new_obs.name).inc()
                return new_obs
        raise Exception("Observable not found")

    @property
    def last_watcher(self):
        with self.lock: return self._last_watcher

    @contextlib.contextmanager
    def watcher(self):
        with Watcher() as watcher:
            sid = secrets.token_urlsafe(8)
            with self.lock:
                if self._stop_watchers:
                    raise http.Error(http.REQUEST_TIMEOUT)
                while sid in self.watchers:
                    sid = secrets.token_urlsafe(8)
                watcher.sid = sid
                self.watchers[sid] = watcher
                self._last_watcher = None
            try:
                yield watcher
            finally:
                with self.lock:
                    del self.watchers[sid]
                    if not self.watchers:
                        self._last_watcher = time.time_ns()

    # TODO(1.3): Remove
    @wsgi.endpoint('watch', methods=http.POST, refresh_token=True)
    def wsgi_watch(self, ctx):
        req = ctx.json
        with self.watcher() as watcher:
            ctx.respond(http.OK, [
                ('Cache-Control', 'no-store'),
                ('Content-Type', 'text/plain; charset=utf-8'),
            ])
            resp = {'sid': watcher.sid}
            if failed := self.watch(watcher, req.get('add', []), ctx):
                resp['failed'] = failed
            yield util.to_json(resp).encode() + b'\n'
            yield from watcher

    # TODO(1.3): Remove
    @wsgi.json_endpoint('sub')
    def wsgi_sub(self, ctx, req):
        sid = ctx.arg(req, 'sid')
        with self.lock: watcher = self.watchers.get(sid)
        if watcher is None:
            raise http.Error(http.BAD_REQUEST, "Unknown stream ID")
        resp = {}
        for wid in req.get('remove', []): watcher.unwatch(wid)
        if failed := self.watch(watcher, req.get('add', []), ctx):
            resp['failed'] = failed
        return resp

    def watch(self, watcher, adds, ctx):
        failed = []
        for add in adds:
            if (wid := add.get('wid')) is None: continue
            try:
                watcher.watch(wid, self.find_observable(add['req'], ctx))
            except Exception:
                failed.append(wid)
        return failed

    @ws.stream('watch', kind='stream:long')
    async def ws_watch(self, ctx):
        async with util.TaskGroup(first_exc=True) as workers:
            with AsyncWatcher() as watcher:
                with self.lock:
                    if self._stop_watchers: raise ws.Error(ws.CANCELLED)
                    self.watchers[watcher] = watcher
                    self._last_watcher = None
                try:
                    workers.create_task(self.subscribe(ctx, watcher))
                    async for ev in watcher: await ctx.send(ev)
                finally:
                    with self.lock:
                        del self.watchers[watcher]
                        if not self.watchers:
                            self._last_watcher = time.time_ns()

    async def subscribe(self, ctx, watcher):
        async for req in ctx.reqs:
            for wid in req.get('remove', []): watcher.unwatch(wid)
            failed = []
            for add in req.get('add', []):
                if (wid := add.get('wid')) is None: continue
                try:
                    obs = self.find_observable(add['req'], ctx)
                    await watcher.watch(wid, obs)
                except Exception:
                    failed.append(wid)
            if failed: await ctx.send({'failed': failed})


class AsyncWatcher:
    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.watches = {}
        self.lock = asyncio.Condition()
        self.queue = {}  # Use a dict to keep insertion order
        self._stop = False

    def stop(self):
        async def fn():
            async with self.lock:
                self._stop = True
                self.lock.notify()
        # Don't wait for completion to avoid deadlocks.
        asyncio.run_coroutine_threadsafe(fn(), self.loop)

    def notify(self, wid):
        async def fn():
            async with self.lock:
                self.queue[wid] = 0
                self.lock.notify()
        # Don't wait for completion to avoid deadlocks.
        asyncio.run_coroutine_threadsafe(fn(), self.loop)

    async def __aiter__(self):
        queue = self.queue
        cond = lambda: self._stop or queue
        while True:
            async with self.lock:
                await self.lock.wait_for(cond)
                if self._stop: return
                queue.pop(wid := next(iter(queue)))
            if (obs := self.watches.get(wid)) is None: continue
            if (data := obs.data) is None: continue
            event_watcher_notifications.labels(obs.name).inc()
            yield {'wid': wid, 'data': data}

    def __enter__(self): return self

    def __exit__(self, typ, value, tb):
        for wid, obs in self.watches.items(): obs.unwatch(self, wid)
        self.watches = {}

    async def watch(self, wid, obs):
        if wid in self.watches: return
        self.watches[wid] = obs
        async with self.lock:
            self.queue[wid] = 0
            self.lock.notify()
        event_observable_notifications.labels(obs.name, 'unicast').inc()
        obs.watch(self, wid)

    def unwatch(self, wid):
        if (obs := self.watches.pop(wid, None)) is not None:
            obs.unwatch(self, wid)


class Watcher:
    def __init__(self):
        self.lock = threading.Condition()
        self.watches = {}
        self.queue = {}  # Use a dict to keep insertion order
        self._stop = False

    def stop(self):
        with self.lock:
            self._stop = True
            self.lock.notify()

    def notify(self, wid):
        with self.lock:
            self.queue[wid] = 0
            self.lock.notify()

    def __iter__(self):
        queue = self.queue
        cond = lambda: self._stop or queue
        while True:
            with self.lock:
                if not self.lock.wait_for(cond, timeout=1):
                    yield b'\n'
                    continue
                if self._stop: return
                queue.pop(wid := next(iter(queue)))
                if (obs := self.watches.get(wid)) is None: continue
            if (data := obs.data) is None: continue
            event_watcher_notifications.labels(obs.name).inc()
            yield b'{"wid":%d,"data":' % wid
            yield util.to_json(data).encode()
            yield b'}\n'

    def __enter__(self): return self

    def __exit__(self, typ, value, tb):
        with self.lock:
            watches, self.watches = self.watches, {}
        for wid, obs in watches.items(): obs.unwatch(self, wid)

    def watch(self, wid, obs):
        with self.lock:
            if wid in self.watches: return
            self.watches[wid] = obs
            self.queue[wid] = 0
            self.lock.notify()
        event_observable_notifications.labels(obs.name, 'unicast').inc()
        obs.watch(self, wid)

    def unwatch(self, wid):
        with self.lock: obs = self.watches.pop(wid, None)
        if obs is not None: obs.unwatch(self, wid)


class ReqAttr:
    def __init__(self, optional=False):
        self.optional = optional

    def __set_name__(self, owner, name):
        self.name = name
        if (a := owner.__dict__.get('_req_attrs')) is None:
            a = owner._req_attrs = set()
            for b in owner.__bases__: a.update(getattr(b, '_req_attrs', ()))
        a.add(name)

    def __get__(self, inst, owner=None):
        return inst.req[self.name] if inst is not None else self


class Observable:
    name = ReqAttr()

    @classmethod
    def normalize(cls, req, ctx):
        req_attrs = cls._req_attrs
        for k in list(req):
            if k not in req_attrs: del req[k]
        for k in req_attrs:
            if not getattr(cls, k).optional: ctx.arg(req, k)

    @staticmethod
    def hash(req):
        return hashlib.sha256(util.to_json_sorted(req).encode()).digest()

    def __init__(self, key, req, data=None):
        self.key = key
        self.req = req
        self.lock = threading.Condition(threading.Lock())
        self._data = data
        self.watches = set()

    @property
    def data(self):
        with self.lock: return self._data

    def set(self, data):
        with self.lock: self.set_locked(data)

    def set_locked(self, data):
        if data == self._data: return
        self._data = data
        for watcher, wid in self.watches: watcher.notify(wid)
        event_observable_notifications.labels(self.name, 'broadcast').inc()

    stopping = False

    def stop_locked(self): pass

    def watch(self, watcher, wid):
        key = (watcher, wid)
        with self.lock:
            if key in self.watches: return
            self.watches.add(key)
            event_watches.labels(self.name).inc()

    def unwatch(self, watcher, wid):
        key = (watcher, wid)
        with self.lock:
            if key not in self.watches: return
            self.watches.discard(key)
            event_watches.labels(self.name).dec()
            if not self.watches: self.stop_locked()


class ValueObservable(Observable):
    def __init__(self, name, data):
        req = {'name': name}
        super().__init__(self.hash(req), req, data)


class DynObservable(Observable):
    _observables = {}

    def __init_subclass__(cls, /, **kwargs):
        if (name := kwargs.pop('name', None)) is not None:
            DynObservable._observables[name] = cls
        super().__init_subclass__(**kwargs)

    @classmethod
    def lookup(cls, name): return cls._observables.get(name)

    def __init__(self, key, req, events, data=None):
        super().__init__(key, req, data)
        self.events = events

    def unwatch(self, watcher, wid):
        super().unwatch(watcher, wid)
        if self.stopping: self.remove()

    def remove(self):
        self.events.remove_observable(self)


def limit_interval(interval, burst=1):
    interval = int(interval * 1_000_000_000)
    count, prev = 0, time.monotonic_ns()

    def limit():
        nonlocal count, prev
        now = time.monotonic_ns()
        count = count - min(count, (now - prev) // interval) + 1
        if count < burst:
            prev = now
            return 0
        count = burst
        prev = now + interval
        return interval / 1_000_000_000

    return limit


class DbObservable(DynObservable):
    def __init__(self, key, req, events, data=None, limit=None):
        super().__init__(key, req, events, data)
        self._affinity = self.key if (a := events.db_affinity) == 'instance' \
                         else self.name.encode() if a == 'type' \
                         else None
        self._limit = limit if limit is not None else limit_interval(1, burst=4)
        self._stopping = False
        # TODO: Call directly once WSGI watching is gone
        self._poller = events.api.aio.create_task(
            self.poll(), name=f'obs:{self.key.hex()}',
            context=contextvars.Context())

    @property
    def stopping(self):
        with self.lock: return self._stopping

    def stop_locked(self):
        self._stopping = True
        # TODO: Call directly once WSGI watching is gone
        self.events.api.aio.cancel_task(self._poller)

    def wake_keys(self): return None

    async def _connect(self):
        if (db := self.events.odb) is not None:
            return contextlib.nullcontext(db)
        if self.events.db_affinity != 'isolated':
            return contextlib.nullcontext()
        async with util.in_thread(self.events.exec):
            return self.events.api.store.connect(mode='ro')

    async def poll(self):
        token = context.ctx.set(f'obs:{self.key.hex()}')
        _log.debug("Begin: %(name)s", event='obs:begin', name=self.name)
        try:
            store = self.events.api.store
            with (await self._connect()) as pdb, \
                    context.tags.add(f'obs:{self.name}'):
                async with store.waker(self.wake_keys(), self._limit) as waker:
                    while True:
                        queried, until = False, None
                        try:
                            async with util.in_thread(self.events.exec):
                                with (pdb or store.read(self._affinity)) as db:
                                    data, until = self.query(db)
                            queried = True
                        except Exception:
                            _log.exception("Query exception", event='obs:error')
                        if queried:
                            with self.lock: self.set_locked(data)
                        await waker.wait(until)
        except Exception:
            _log.exception("Uncaught exception", event='obs:exception',
                           cls=self.__class__.__name__)
        finally:
            with self.lock: self._stopping = True
            self.remove()
            _log.debug("End: %(name)s", event='obs:end', name=self.name)
            context.ctx.reset(token)

    def query(self, db):
        raise NotImplementedError()


class SolutionsObservable(DbObservable, name='solutions'):
    _origin = ReqAttr()
    page = ReqAttr()

    @classmethod
    def normalize(cls, req, ctx):
        req['_origin'] = ctx.required_origin
        super().normalize(req, ctx)

    def wake_keys(self):
        return [store.Solutions.show_key(self._origin, self.page)]

    def query(self, db):
        return {'show': db.solutions.get_show(self._origin, self.page)}, None


class PollObservable(DbObservable, name='poll'):
    _origin = ReqAttr()
    id = ReqAttr()

    @classmethod
    def normalize(cls, req, ctx):
        req['_origin'] = ctx.required_origin
        super().normalize(req, ctx)

    def wake_keys(self):
        return [store.Polls.poll_key(self._origin, self.id)]

    def query(self, db):
        data = db.polls.poll_data(self._origin, self.id)
        if (exp := data.pop('exp')) is not None and exp <= time.time_ns():
            exp = None
        return data, exp


class PollVotesObservable(DbObservable, name='poll/votes'):
    _origin = ReqAttr()
    _voter = ReqAttr()
    # TODO: Accept a single ID, once on websockets
    ids = ReqAttr()

    @classmethod
    def normalize(cls, req, ctx):
        req['_origin'] = ctx.required_origin
        if (v := voter_id(ctx)) is None: raise http.Error(http.BAD_REQUEST)
        req['_voter'] = v
        super().normalize(req, ctx)
        req['ids'].sort()

    def wake_keys(self):
        return [store.Polls.voter_key(self._origin, poll, self._voter)
                for poll in self.ids]

    def query(self, db):
        return db.polls.votes_data(self._origin, self._voter, self.ids), None


class EditorObservable(DbObservable, name='editor'):
    _origin = ReqAttr()
    editor = ReqAttr()
    _instance = ReqAttr()

    @classmethod
    def normalize(cls, req, ctx):
        req['_origin'] = ctx.required_origin
        if (u := ctx.user) is None: raise http.Error(http.FORBIDDEN)
        req['_instance'] = f'u:{u:016x}'
        super().normalize(req, ctx)

    def wake_keys(self):
        return [store.Editors.instance_key(self._origin, self.editor,
                                           self._instance)]

    def query(self, db):
        return {'version': db.editors.version(self._origin, self.editor,
                                              self._instance)}, None


class OidcAuthApi:
    def __init__(self, api, config, base_path):
        self.api = api
        self.config = config
        self.base_path = base_path

    def endpoints(self, disp):
        yield from http.endpoints(self)

    @functools.cached_property
    def issuers(self):
        issuers = self.config.get('issuers', [])
        return {self.discovery(i)['issuer']: i
                for i in issuers if i.get('enabled', True)}

    def issuer(self, issuer):
        if (cfg := self.issuers.get(issuer)) is None: return None, None
        return cfg, self.discovery(cfg)

    def discovery(self, cfg):
        url = f'{cfg['issuer'].rstrip('/')}/.well-known/openid-configuration'
        return json.loads(self.api.cache.get(url, timeout=10))

    def token_issuer(self, id_token):
        if (v := self.issuers.get(id_token['iss'])) is not None: return v
        ti_iss = self.microsoft_tenant_independent_issuer(id_token)
        if ti_iss and (v := self.issuers.get(ti_iss)) is not None: return v

    @staticmethod
    def microsoft_tenant_independent_issuer(id_token):
        # Map a tenant-specific Microsoft issuer to the tenant-independent
        # issuer, as described in
        # <https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens#validate-the-issuer>.
        if (tid := id_token.get('tid')) is None: return
        iss = id_token['iss']
        if (v := iss.replace(tid, '{tenantid}')) != iss: return v

    @staticmethod
    def token_name(id_token):
        if (v := id_token.get('email')) is not None: return v
        if (v := id_token.get('verified_primary_email')) is not None: return v
        if (v := id_token.get('preferred_username')) is not None: return v
        if (v := id_token.get('name')) is not None: return v
        return f'sub:{id_token['sub']}'

    # TODO(1.3): Remove
    @wsgi.json_endpoint('info')
    @context.tags.add('ep:auth/info')
    def wsgi_info(self, ctx, req):
        resp = {'issuers': [{'issuer': i, 'label': icfg.get('label', i)}
                            for i, icfg in self.issuers.items()]}
        if ctx.user is not None:
            resp['logins'] = logins = []
            with self.api.store.read() as db:
                for id_token, updated in db.oidc.logins(ctx.user):
                    if (icfg := self.token_issuer(id_token)) is None: continue
                    name = self.token_name(id_token)
                    logins.append({
                        'name': name,
                        'issuer': icfg['label'],
                        'updated': updated.timestamp(),
                        'iss': id_token['iss'],
                        'sub': id_token['sub'],
                    })
            logins.sort(key=lambda i: (i['name'], i['issuer']))
        return resp

    @ws.unary('info', tags='ep:auth/info')
    async def ws_info(self, ctx, req):
        resp = {'issuers': [{'issuer': i, 'label': icfg.get('label', i)}
                            for i, icfg in self.issuers.items()]}
        if ctx.user is not None:
            resp['logins'] = logins = []
            async with util.in_thread():
                with self.api.store.read() as db:
                    for id_token, updated in db.oidc.logins(ctx.user):
                        if (icfg := self.token_issuer(id_token)) is None:
                            continue
                        name = self.token_name(id_token)
                        logins.append({
                            'name': name,
                            'issuer': icfg['label'],
                            'updated': updated.timestamp(),
                            'iss': id_token['iss'],
                            'sub': id_token['sub'],
                        })
                logins.sort(key=lambda i: (i['name'], i['issuer']))
        return resp

    # TODO(1.3): Remove
    @wsgi.json_endpoint('update', require_authn=True)
    @context.tags.add('ep:auth/update')
    def wsgi_update(self, ctx, req):
        if remove := req.get('remove'):
            iss, sub = ctx.args(remove, 'iss', 'sub')
            with self.api.store.write as db:
                id_token = db.oidc.remove_login(ctx.user, iss, sub)
                count = sum(1 for it, _ in db.oidc.logins(ctx.user)
                            if self.token_issuer(it) is not None)
                if count < 1:
                    raise http.Error(http.FORBIDDEN,
                                     "At least one login is required")
            if id_token is not None:
                _log.info("User 0x%(user)016x removed login %(name)s",
                          user=ctx.user, name=self.token_name(id_token),
                          iss=id_token['iss'], sub=id_token['sub'],
                          event='oidc:login:remove')
        return {}

    @ws.unary('update', require_authn=True, tags='ep:auth/update')
    async def ws_update(self, ctx, req):
        if remove := req.get('remove'):
            iss, sub = ctx.args(remove, 'iss', 'sub')
            async with util.in_thread():
                with self.api.store.write as db:
                    id_token = db.oidc.remove_login(ctx.user, iss, sub)
                    count = sum(1 for it, _ in db.oidc.logins(ctx.user)
                                if self.token_issuer(it) is not None)
                    if count < 1:
                        raise ws.Error(ws.FAILED_PRECONDITION,
                                       "At least one login is required")
            if id_token is not None:
                _log.info("User 0x%(user)016x removed login %(name)s",
                          user=ctx.user, name=self.token_name(id_token),
                          iss=id_token['iss'], sub=id_token['sub'],
                          event='oidc:login:remove')
        return {}

    @wsgi.json_endpoint('token')
    def wsgi_token(self, ctx, req):
        return {}  # The token is set in Api.connected_ws().

    def get_key(self, disc, token):
        header = jwt.get_unverified_header(token)
        alg, kid = header['alg'], header['kid']
        if alg not in self.config.get('token.algorithms', ["RS256"]):
            raise Exception(f"Unsupported signing algorithm: {alg}")
        resp = json.loads(self.api.cache.get(disc['jwks_uri'], timeout=10))
        for key in resp['keys']:
            # 'alg' may be absent if 'kid' is unique.
            if key['kid'] != kid or key.get('alg', alg) != alg: continue
            return jwt.PyJWK(key), key.get('issuer')
        raise Exception("No verification key found")

    def verify_id_token(self, disc, token, audience, nonce):
        key, key_issuer = self.get_key(disc, token)
        id_token = jwt.decode(
            token, key, audience=audience, options={'strict_aud': True},
            leeway=self.config.get('token.verify_leeway_secs', 60))
        self.verify_issuer(id_token, disc['issuer'])
        if key_issuer is not None: self.verify_issuer(id_token, key_issuer)
        if id_token['nonce'] != nonce: raise Exception("Nonce mismatch")
        return id_token

    @staticmethod
    def verify_issuer(id_token, issuer):
        if (iss := id_token['iss']) == issuer: return
        # Handle tenant-independent Microsoft issuers as described in
        # <https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens#validate-the-issuer>.
        if (tid := id_token.get('tid')) is not None:
            if iss == issuer.replace('{tenantid}', tid): return
        raise Exception("Invalid issuer")

    # TODO(1.3): Remove
    @wsgi.json_endpoint('login')
    @context.tags.add('ep:auth/login')
    def wsgi_login(self, ctx, req):
        token = ctx.token
        redirect_uri = f'{ctx.server_origin}{self.base_path}/redirect'
        issuer, cnonce, href = ctx.args(req, 'issuer', 'cnonce', 'href')
        if (href_origin := http.origin(href)) != ctx.origin:
            raise http.Error(http.BAD_REQUEST, "Origin mismatch: href")
        state_id = secrets.token_urlsafe()
        state = {'cnonce': cnonce, 'href': href}
        query = {'state': state_id}
        if ctx.local and issuer.startswith('local:'):
            # Handle "log in as" in local mode.
            if href_origin != http.origin(redirect_uri):
                raise http.Error(http.BAD_REQUEST)
            with self.api.store.read() as db:
                try:
                    uid = db.users.uid(issuer[6:])
                except Exception as e:
                    raise http.Error(http.BAD_REQUEST, str(e))
            state.update(login_as=str(uid))
            url = redirect_uri
        else:
            # Handle OIDC login.
            icfg, disc = self.issuer(issuer)
            if icfg is None: raise http.Error(http.BAD_REQUEST)
            nonce = secrets.token_urlsafe()
            # Create the PKCE challenge as per RFC7636
            # <https://datatracker.ietf.org/doc/html/rfc7636>.
            verifier = secrets.token_urlsafe(32)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(
                verifier.encode('ascii')).digest()).decode('ascii').rstrip('=')
            state.update(issuer=issuer, nonce=nonce, verifier=verifier,
                         user=ctx.user, token=token)
            url = disc['authorization_endpoint']
            query.update(client_id=icfg['client_id'], code_challenge=challenge,
                         code_challenge_method='S256', nonce=nonce,
                         prompt='select_account', redirect_uri=redirect_uri,
                         response_type='code', scope='openid profile email')
        with self.api.store.write as db:
            db.oidc.create_state(state_id, state)
        return {'redirect': http.url_replace(url, query=parse.urlencode(query))}

    @ws.unary('login', tags='ep:auth/login')
    async def ws_login(self, ctx, req):
        token = ctx.token
        redirect_uri = f'{ctx.server_origin}{self.base_path}/redirect'
        issuer, cnonce, href = ctx.args(req, 'issuer', 'cnonce', 'href')
        if (href_origin := http.origin(href)) != ctx.origin:
            raise ws.Error(ws.INVALID_ARGUMENT, "Origin mismatch: href")
        state_id = secrets.token_urlsafe()
        state = {'cnonce': cnonce, 'href': href}
        query = {'state': state_id}
        if ctx.local and issuer.startswith('local:'):
            # Handle "log in as" in local mode.
            if href_origin != http.origin(redirect_uri):
                raise ws.Error(ws.INVALID_ARGUMENT)
            async with util.in_thread():
                with self.api.store.read() as db:
                    try:
                        uid = db.users.uid(issuer[6:])
                    except Exception as e:
                        raise ws.Error(ws.INVALID_ARGUMENT, str(e))
            state.update(login_as=str(uid))
            url = redirect_uri
        else:
            # Handle OIDC login.
            icfg, disc = self.issuer(issuer)
            if icfg is None: raise ws.Error(ws.INVALID_ARGUMENT)
            nonce = secrets.token_urlsafe()
            # Create the PKCE challenge as per RFC7636
            # <https://datatracker.ietf.org/doc/html/rfc7636>.
            verifier = secrets.token_urlsafe(32)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(
                verifier.encode('ascii')).digest()).decode('ascii').rstrip('=')
            state.update(issuer=issuer, nonce=nonce, verifier=verifier,
                         user=ctx.user, token=token)
            url = disc['authorization_endpoint']
            query.update(client_id=icfg['client_id'], code_challenge=challenge,
                         code_challenge_method='S256', nonce=nonce,
                         prompt='select_account', redirect_uri=redirect_uri,
                         response_type='code', scope='openid profile email')
        async with util.in_thread():
            with self.api.store.write as db:
                db.oidc.create_state(state_id, state)
        return {'redirect': http.url_replace(url, query=parse.urlencode(query))}

    @wsgi.endpoint('redirect', methods=http.GET, authn=False, csrf=False,
                   log_query=False)
    @context.tags.add('ep:auth/redirect')
    def wsgi_redirect(self, ctx):
        qs = parse.parse_qs(ctx.query)
        if (state := qs.get('state')) is None:
            raise http.Error(http.BAD_REQUEST, "Missing state")
        state, href, params = state[0], None, None
        try:
            with self.api.store.write as db:
                if (state := db.oidc.state(state)) is None:
                    raise http.Error(http.BAD_REQUEST, "Bad state")
                href, cnonce = state['href'], state['cnonce']
                handle = self._handle_local_redirect \
                         if ctx.local and 'login_as' in state \
                         else self._handle_redirect
                ctx.set_token_cookie(handle(ctx, qs, db, state))
                params = {'auth': cnonce}
        except http.Error:
            raise
        except Exception as e:
            params = {'auth_error': str(e)}
            _log.info("OIDC login error: %(type)s: %(message)s",
                      type=e.__class__.__name__, message=str(e),
                      event='oidc:login:error')
        if href is None or params is None:
            raise http.Error(http.BAD_REQUEST, "Bad state")
        return ctx.redirect(http.with_hash_params(href, params))

    def _handle_local_redirect(self, ctx, qs, db, state):
        uid = db.users.uid(int(state['login_as']))
        if (token := db.tokens.find(uid)) is None:
            token = db.tokens.create([uid])[0]
        return token

    def _handle_redirect(self, ctx, qs, db, state):
        if (err := self.get_error(qs)) is not None:
            raise Exception(err or "Unknown ID issuer error")
        if (code := qs.get('code')) is None: raise Exception("Missing code")

        # Get the ID token from the issuer.
        icfg, disc = self.issuer(state['issuer'])
        if icfg is None: raise Exception("Issuer not found")
        data = parse.urlencode({
            'code': code[0],
            'code_verifier': state['verifier'],
            'client_id': icfg['client_id'],
            'client_secret': icfg['client_secret'],
            'redirect_uri': ctx.uri(),
            'grant_type': 'authorization_code',
        }).encode()
        req = request.Request(disc['token_endpoint'], data, headers={
            'Cache-Control': 'no-store',
            'Content-Type': 'application/x-www-form-urlencoded',
        })
        try:
            with util.urlopen(req, timeout=10) as f: resp = json.load(f)
        except error.HTTPError as e:
            msg = str(e)
            try:
                err = json.load(e.fp)
                msg = err.get('error_description', err.get('error', msg))
            except Exception:
                pass
            raise Exception(f"Failed to get id_token: {msg}")

        # Validate the ID token.
        if (id_token := resp.get('id_token')) is None:
            raise Exception("No id_token returned")
        id_token = self.verify_id_token(disc, id_token, icfg['client_id'],
                                        state['nonce'])

        # Find the user for the returned identity, if it exists.
        user = db.oidc.user(id_token)

        # If the user is logged in, we're adding a new identity or updating an
        # existing one. Check that the identity isn't associated with another
        # user, and remove the existing token, as a new one will be generated.
        if (state_user := state.get('user')) is not None:
            if user is not None and user != state_user:
                raise Exception(
                    "This identity is already associated with another user")
            user = state_user
            if (t := state.get('token')) is not None: db.tokens.remove([t])
            db.after_commit(
                lambda: _log.info("User 0x%(user)016x added login %(name)s",
                                  user=user, name=self.token_name(id_token),
                                  iss=id_token['iss'], sub=id_token['sub'],
                                  event='oidc:login:add'))
        elif user is not None:
            db.after_commit(
                lambda: _log.info("User 0x%(user)016x logged in as %(name)s",
                                  user=user, name=self.token_name(id_token),
                                  iss=id_token['iss'], sub=id_token['sub'],
                                  event='oidc:login'))

        # If no existing user was found, and the identity matches auto-creation
        # claims, create a new user.
        if user is None and (name := self.new_user_name(id_token, icfg)):
            user, = db.users.create([name], unique=False)
            db.after_commit(
                lambda: _log.info(
                    "User 0x%(user)016x was created for login %(name)s",
                     user=user, name=self.token_name(id_token),
                     iss=id_token['iss'], sub=id_token['sub'],
                     event='oidc:login:create'))

        # If we've found or created a user, add or update the identity and
        # generate a new token.
        if user is None: raise Exception("Not authorized")
        db.oidc.add_login(user, id_token)
        return db.tokens.create([user])[0]

    def get_error(self, qs):
        if (err := qs.get('error')) is None: return
        err = err[0]
        if (desc := qs.get('error_description')) is not None:
            err = f"{err}: {desc[0]}"
        return err

    def new_user_name(self, id_token, icfg):
        for spec in icfg.get('create_users', []):
            if not self.match_claims(spec.get('claims', {}), id_token): continue
            if not (k := spec.get('username')): continue
            if not (v := id_token.get(k)): continue
            return v

    def match_claims(self, claims, id_token):
        for k, v in claims.items():
            tv = id_token.get(k)
            if isinstance(v, str):
                if re.fullmatch(v, tv) is None: return False
            elif tv != v:
                return False
        return True

    @wsgi.json_endpoint('logout', refresh_token=False)
    @context.tags.add('ep:auth/logout')
    def wsgi_logout(self, ctx, req):
        ctx.set_token_cookie(None)
        if ctx.user is not None:
            with self.api.store.write as db:
                # Remove the token if the user has at least one login.
                count = sum(1 for id_token, _ in db.oidc.logins(ctx.user)
                            if self.token_issuer(id_token) is not None)
                if count > 0: db.tokens.remove([ctx.token])
        return {}
