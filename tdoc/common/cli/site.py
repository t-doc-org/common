# Copyright 2024 Remy Blank <remy@c-space.org>
# SPDX-License-Identifier: MIT

import asyncio
import contextlib
import contextvars
import errno
import html
import io
import itertools
import json
import mimetypes
import os
import pathlib
import posixpath
import re
import secrets
import shutil
import signal
import socket
import socketserver
import stat
import sys
import threading
import time
from urllib import parse
import webbrowser
from wsgiref import simple_server

import pygments
from pygments import formatters, lexers

from .. import __project__, api, cli, context, deps, fixes, http, logs, util, \
               ws, wsgi

_log = logs.logger(__name__)
api_base = '_api'
rc_build_failure = 1
rc_source_change = 123
esc = html.escape


def add_commands(parser):
    p = parser.add_parser('site', help="Site-related commands.")
    sp = p.add_subparsers(title="Sub-commands")
    sp.required = True

    p = sp.add_parser('build', help="Build a site.")
    p.set_defaults(handler=cmd_build)
    arg = p.add_argument
    arg('target', metavar='TARGET', nargs='+', help="The build targets to run.")
    add_sphinx_options(p)
    cli.add_common_options(p)

    p = sp.add_parser('clean', help="Clean the build products of a site.")
    p.set_defaults(handler=cmd_clean)
    add_sphinx_options(p)
    cli.add_common_options(p)

    p = sp.add_parser('serve', help="Serve a site locally.")
    p.set_defaults(handler=cmd_serve)
    p.set_defaults(default_port=int(os.environ.get('TDOC_DEFAULT_PORT', 8000)))
    arg = p.add_argument
    arg('--bind', metavar='ADDRESS', dest='bind',
        default='ALL' if 'TDOC_SANDBOX' in os.environ else 'localhost',
        help="The address to bind the server to (default: %(default)s). "
             "Specify ALL to bind to all interfaces.")
    arg('--cache', metavar='PATH', dest='cache', type='path', default='_cache',
        help="The path to the cache directory (default: %(default)s).")
    arg('--delay', metavar='DURATION', dest='delay', type=float, default=1.0,
        help="The delay in seconds between detecting a source change and "
             "triggering a build (default: %(default)s).")
    arg('--exit-on-change', action='store_true', dest='exit_on_change',
        help="Terminate the server on changes.")
    arg('--exit-on-failure', action='store_true', dest='exit_on_failure',
        help="Terminate the server on build failure.")
    arg('--exit-on-idle', metavar='DURATION', dest='exit_on_idle', type=float,
        default=0.0,
        help="The time in seconds after the last watch connection closes when "
             "the server terminates (default: %(default)s).")
    arg('--ignore', metavar='REGEXP', dest='ignore', type='regexp',
        default=f'(^|{re.escape(os.sep)})__pycache__$',
        help="A regexp matching files and directories to ignore from watching "
             "(default: %(default)s).")
    arg('--full-builds', action='store_true', dest='full_builds',
        help="Perform full builds on source changes.")
    arg('--interval', metavar='DURATION', dest='interval', type=float,
        default=1.0,
        help="The interval in seconds at which to check for source changes "
             "(default: %(default)s).")
    arg('--open', action='store_true', dest='open',
        help="Open the site in a browser tab after the first build completes.")
    arg('--port', metavar='PORT', dest='port', type=int, default=0,
        help="The port to bind the server to (default: first unused port "
             f"starting at {p.get_default('default_port')}).")
    arg('--restart-on-change', action='store_true', dest='restart_on_change',
        help="Restart the server on changes.")
    arg('--watch', metavar='PATH', dest='watch', type='path', action='append',
        default=[],
        help="Additional directories to watch for changes.")
    add_sphinx_options(p)
    cli.add_common_options(p)

    p = sp.add_parser('setup', help="Set up the database for a site.")
    p.set_defaults(handler=cmd_setup)
    arg = p.add_argument
    arg('--clone', metavar='ORIGIN', dest='clone', default=None,
        help="Clone relevant data from the given origin.")
    for name in ('group', 'groups'):
        arg(f'--{name}', metavar="GROUP,...", dest='groups',
            help="A comma-separated list of groups to add newly-created users "
                 "to.")
    arg('--no-token', action='store_false', dest='token', default=True,
        help="Don't create tokens for the new users.")
    arg('--origin', metavar='URL', dest='origin', default=None,
        help="The origin of the site to set up.")
    for name in ('user', 'users'):
        arg(f'--{name}', metavar="USER,...", dest='users',
            help="A comma-separated list of users to create as site owners.")
    cli.add_common_options(p)


def add_sphinx_options(parser):
    arg = parser.add_argument_group("Sphinx options").add_argument
    arg('--build', metavar='PATH', dest='build', type='path',
        help="The path to the build directory (default: _build at the root of "
             "the site repository).")
    arg('--source', metavar='PATH', dest='source', type='path',
        help="The path to the source files (default: docs at the root of the "
             "site repository).")
    arg('--sphinx-opt', metavar='OPT', action='append', dest='sphinx_opts',
        default=[], help="Additional options to pass to sphinx-build.")


def set_sphinx_option_defaults(opts):
    if opts.build is None: opts.build = opts.site_repo / '_build'
    if opts.source is None: opts.source = opts.site_repo / 'docs'


def cmd_build(opts):
    set_sphinx_option_defaults(opts)
    for target in opts.target:
        res = sphinx_build(opts, target, build=opts.build)
        if res.returncode != 0: return res.returncode


def cmd_clean(opts):
    set_sphinx_option_defaults(opts)
    return sphinx_build(opts, 'clean', build=opts.build).returncode


def pre_serve(opts):
    if not opts.restart_on_change: return
    argv = ['--exit-on-change' if a == '--restart-on-change' else a
            for a in sys.orig_argv]
    while True:
        opts.stderr.write("Starting server as a subprocess\n")
        p = util.run(*argv, stdin=opts.stdin, success=None,
                     monitor=util.terminate_on(signal.SIGTERM))
        if p.returncode != rc_source_change: return p.returncode
        time.sleep(0.1)


@cli.pre_run(pre_serve)
def cmd_serve(opts):
    opts.local = True
    set_sphinx_option_defaults(opts)
    addr = (opts.bind if opts.bind != 'ALL' else '', opts.port)
    families = {info[0] for info in socket.getaddrinfo(
                    addr[0] or None, opts.port, type=socket.SOCK_STREAM,
                    flags=socket.AI_PASSIVE)}

    class Server(ServerBase):
        address_family = socket.AF_INET6 if socket.AF_INET6 in families \
                         else socket.AF_INET
        default_port = opts.default_port

    dep = opts.cfg.sub('deployment')
    with ws.Server(aio=opts.aio, host='127.0.0.1', port=0,
                   scheme=dep.get('scheme', 'http'), origins='.*',
                   remote_addr_header='X-Remote-Addr', local=True) as ws_srv, \
            Server(addr, RequestHandler, ws_srv.port) as srv, \
            cli.get_store(opts, allow_mem=True) as st, \
            api.Api(config=opts.cfg, store=st, aio=opts.aio,
                    base_path=f'/{api_base}') as api_, \
            Application(opts, srv, api_) as app:
        disp = http.Dispatcher()
        disp.add(app.endpoints(disp))
        try:
            ws_srv.start_serving(disp)
            srv.serve_forever(disp)
        except KeyboardInterrupt:
            opts.stderr.write("Interrupted, exiting\n")
    return app.returncode


def cmd_setup(opts):
    with cli.write_db(opts) as db:
        if opts.clone is not None:
            if opts.origin is None: raise Exception('No origin specified')
            db.groups.clone(opts.clone, opts.origin)
        uids, tokens = [], []
        if (users := cli.comma_separated(opts.users)):
            uids = db.users.create(users)
            tokens = db.tokens.create(uids) if opts.token else []
            for uid in uids: db.repo.enable_auth(uid, True)
            if groups := cli.comma_separated(opts.groups):
                if opts.origin is None: raise Exception('No origin specified')
                db.groups.modify(opts.origin, groups, add_users=uids)
    wuser = max((len(u) for u in users), default=0)
    origin = cli.root_origin(opts.cfg)
    o = opts.stdout
    for uid, user, token in itertools.zip_longest(uids, users, tokens):
        t = f"  {o.LBLUE}{origin}#?token={token}{o.NORM}" if token is not None \
            else ""
        o.write(f"{o.CYAN}{user:{wuser}}{o.NORM}  0x{uid:016x}{t}\n")


def sphinx_build(opts, target, *, build, tags=(), capture_build_errors=False,
                 **kwargs):
    # Prevent building untrusted sites outside of a sandbox.
    if 'TDOC_SANDBOX' not in os.environ \
            and not opts.cfg.get('site.trusted', False) \
            and ((base := os.environ.get('TDOC_RUN_BASE')) is None
                 or not opts.source.is_relative_to(base)):
        raise Exception(
            "Refusing to build an untrusted site outside of a sandbox")

    # Run sphinx.
    mod = 'tdoc.common.ext.build' if capture_build_errors else 'sphinx'
    argv = [sys.executable, '-P', '-m', mod, 'build', '-M', target, opts.source,
            build, '--fail-on-warning', '--jobs=auto']
    if opts.debug: argv += ['--show-traceback']
    argv += [f'--tag={tag}' for tag in tags]
    argv += opts.sphinx_opts
    return util.run(*argv, success=None, **kwargs)


class ServerBase(socketserver.ThreadingMixIn, simple_server.WSGIServer):
    daemon_threads = True

    # SO_REUSEADDR is enabled on POSIX platforms to work around the TIME_WAIT
    # issue after the process terminates. On these platforms, the option still
    # doesn't allow multiple processes to listen on the exact same address
    # simultaneously. Windows does, though, and this interferes with automatic
    # port selection. But Windows doesn't have the TIME_WAIT issue, so
    # SO_REUSEADDR is disabled there.
    # https://stackoverflow.com/questions/14388706/how-do-so-reuseaddr-and-so-reuseport-differ/14388707#14388707
    allow_reuse_address = os.name not in ('nt', 'cygwin')

    def __init__(self, addr, req_cls, ws_port, **kwargs):
        self.ws_port = ws_port
        super().__init__(addr, req_cls, **kwargs)

    @property
    def host_port(self): return self.bind_address[:2]

    def server_bind(self):
        with contextlib.suppress(Exception):
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        addr = self.server_address
        port = addr[1]
        if auto_port := port == 0: port = self.default_port
        while True:
            # server_bind() sets server_address to the socket's name.
            self.server_address = self.bind_address = addr = \
                addr[:1] + (port,) + addr[2:]
            try:
                return super().server_bind()
            except OSError as e:
                if not auto_port or e.errno != errno.EADDRINUSE: raise
                if (port := port + 1) > 65535: raise

    def serve_forever(self, disp):
        self.set_app(disp['wsgi'].handle)
        super().serve_forever()


class RequestHandler(simple_server.WSGIRequestHandler):
    # TODO: This would enable automatic keepalive; check if it's worth doing
    # protocol_version = "HTTP/1.1"

    def log_request(self, code='-', size='-'): pass

    def log_message(self, format, *args):
        _log.debug((format % args).translate(self._control_char_table))

    def parse_request(self):
        rl = self.raw_requestline.decode('iso-8859-1').rstrip('\r\n').split()
        if len(rl) == 3 and rl[0] == 'GET' and rl[2].startswith('HTTP/'):
            vp = rl[2][5:].split('.')
            if len(vp) == 2 and all(p.isdigit() and len(p) <= 10 for p in vp):
                v = tuple(int(p) for p in vp)
                if (1, 1) <= v < (2, 0) and rl[1] == f'/{api_base}/ws':
                    self.forward_ws(rl[1])
                    return False
        return super().parse_request()

    def forward_ws(self, path):
        self.close_connection = True
        token = context.ctx.set('wsf:' + secrets.token_hex(8))
        _log.info("Connecting websocket at %(path)s", path=path)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.connect(('127.0.0.1', self.server.ws_port))
                # TODO(py-3.14): Use the context= argument of Thread
                with util.Thread(
                        target=lambda c: c.run(self.forward_ws_out, sock),
                        args=(contextvars.copy_context(),)):
                    self.forward_ws_in(sock)
        except Exception as e:
            _log.exception("Exception in websocket forwarder")
        finally:
            _log.info("Disconnected websocket at %(path)s", path=path)
            context.ctx.reset(token)

    def forward_ws_in(self, sock):
        try:
            sock.sendall(self.raw_requestline)
            sock.sendall(
                f'X-Remote-Addr: {self.client_address[0]}\r\n'.encode())
            while data := self.rfile.read1(): sock.sendall(data)
            sock.shutdown(socket.SHUT_WR)
        except Exception as e:
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)
            if not isinstance(e, ConnectionError):
                _log.exception("Exception in incoming websocket forwarding")
        finally:
            self.rfile.close()

    def forward_ws_out(self, sock):
        try:
            while data := sock.recv(1 << 16): self.wfile.write(data)
        except Exception as e:
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)
            if not isinstance(e, ConnectionError):
                _log.exception("Exception in outgoing websocket forwarding")
        finally:
            self.wfile.close()


def try_stat(path):
    with contextlib.suppress(OSError):
        return path.stat()


def prefix_read(fname):
    return (pathlib.Path(sys.prefix) / fname).read_text('utf-8')


version_re = re.compile(f'(?m)^{re.escape(__project__)}==([^\\s;]+)(?:\\s|$)')

def project_version(reqs):
    if (m := version_re.search(reqs)) is not None: return m.group(1)
    return 'unknown'


class BuildStatus(dict):
    def __init__(self, status='success'):
        super().__init__(status=status, messages=[])

    def message(self, level, html):
        self['messages'].append({'level': level, 'html': html})

    def error(self, html): self.message('error', html)
    def warning(self, html): self.message('warning', html)
    def info(self, html): self.message('info', html)

    def normalize(self):
        if (st := self['status']) != 'success': return
        ms = self['messages']
        self['status'] = min((m['level'] for m in ms), key=util.level_key,
                             default=st)
        ms.sort(key=lambda m: util.level_key(m['level']))


class Application:
    def __init__(self, opts, server, api_):
        self.opts = opts
        self.server = server
        self.api = api_
        self.exec = opts.exec
        self.timers = opts.timers
        self.lock = threading.Condition(threading.Lock())
        self.stop = False
        self.directory = self.build_dir(0) / 'html'
        self.min_mtime = time.time_ns()
        self.returncode = 0
        self.opened = False

        self.build_mtime = None
        self.build = api.ValueObservable('build', None)
        self.api.events.add_observable(self.build)
        self.build_status = api.ValueObservable('build/status', {})
        self.api.events.add_observable(self.build_status)

        self.incoming = None

    def endpoints(self, disp):
        @disp['wsgi'].pre
        def pre_wsgi(ctx, endpoint):
            ctx.env['wsgi.multithread'] = True
            ctx.local = True
        yield from http.endpoints(self)
        yield from http.sub_endpoints(self.api.endpoints(disp), wsgi=api_base)

    def __enter__(self):
        self.builder = threading.Thread(target=self.watch_and_build,
                                        name='builder')
        self.builder.start()
        self.incoming_timer = self.timers.repeat(15 * 60, self.poll_incoming)
        return self

    def __exit__(self, typ, value, tb):
        self.timers.remove(self.incoming_timer)
        with self.lock:
            self.stop = True
            self.lock.notify_all()
        self.builder.join()

    def sleep(self, duration):
        with self.lock:
            if duration >= 0:
                self.lock.wait_for(lambda: self.stop, timeout=duration)
            if self.stop: return True

    def watch_and_build(self):
        self.remove_all()
        interval = self.opts.interval * 1_000_000_000
        delay = self.opts.delay * 1_000_000_000
        idle = self.opts.exit_on_idle * 1_000_000_000
        prev, prev_mtime, build_mtime = 0, 0, None
        build_next = self.build_dir('next')
        # TODO: Use monotonic clock for delays
        # TODO: Avoid looping at 10Hz
        while True:
            if self.sleep(0.1 if prev != 0 else 0): break
            now = time.time_ns()
            if (idle > 0 and (lw := self.api.events.last_watcher) is not None
                    and now > lw + idle):
                self.server.shutdown()
                break
            if now < prev + interval: continue
            mtime = self.latest_mtime()
            if mtime <= prev_mtime:
                prev = now
                continue
            if now < mtime + delay and prev_mtime != 0:
                prev = mtime + delay - interval
                continue
            if prev_mtime != 0:
                if self.opts.exit_on_change:
                    self.opts.stderr.write(
                        "\nSource change detected, exiting\n")
                    self.returncode = rc_source_change
                    self.server.shutdown()
                    break
                self.opts.stderr.write(
                    "\nSource change detected, rebuilding\n")
            prev_mtime = mtime
            self.build_status.set({'status': 'building'})
            incoming = self.check_incoming()
            unknown = self.check_unknown()
            status = BuildStatus()
            ok, errors, fixes = self.build_site(build_next, mtime)
            if ok:
                with self.lock:
                    self.build_mtime = mtime
                    self.directory = self.build_dir(mtime) / 'html'
                self.build.set(str(mtime))
                self.print_serving()
                if build_mtime is not None:
                    self.remove(self.build_dir(build_mtime))
                build_mtime = mtime
            else:
                self.render_build_errors(status, errors)
                self.remove(build_next)
            if not self.opts.full_builds and build_mtime is not None:
                try:
                    shutil.copytree(self.build_dir(build_mtime), build_next,
                                    symlinks=True)
                except Exception as e:
                    _log.warning("Failed to prepare next build directory; "
                                 "falling back to full build: %(exc)s", exc=e)
                    status.warning(f"""\
<p><b>Failed to prepare the next build directory.</b> Falling back to a full \
build.</p><p><b>Reason:</b> {esc(str(e))}</p>""")
                    self.remove(build_next)
            self.render_fix_messages(status, fixes)
            self.render_incoming(status, incoming())
            self.render_unknown(status, unknown())
            self.render_upgrade(status)
            self.render_python_upgrade(status)
            status.normalize()
            self.build_status.set(status)
            prev = time.time_ns()
        if build_mtime is not None: self.remove(self.build_dir(build_mtime))
        self.remove(build_next)

    def latest_mtime(self):
        mtime = self.min_mtime
        pred = lambda path, root: self.opts.ignore.search(str(path)) is None
        for path in itertools.chain([self.opts.source], self.opts.watch):
            for _, t in self.find_files(path.resolve(), file_pred=pred,
                                        dir_pred=pred, missing_ok=True):
                mtime = max(mtime, t)
        for _, srcs, _, _ in self.list_imports():
            for _, t in srcs: mtime = max(mtime, t)
        return mtime

    def find_files(self, root, *, file_pred=lambda p, r: True, dir_pred=None,
                   missing_ok=False):
        def on_error(e): _log.error("Scan: %(exc)s", exc=e)
        try:
            st = root.stat()
            if stat.S_ISREG(st.st_mode):
                if file_pred(root, root): yield root, st.st_mtime_ns
                return
        except FileNotFoundError as e:
            if not missing_ok: on_error(e)
            return
        except Exception as e:
            on_error(e)
            return
        for parent, dirs, files in root.walk(on_error=on_error):
            for fn in files:
                path = parent / fn
                if not file_pred(path, root): continue
                try:
                    st = path.stat()
                    if stat.S_ISREG(st.st_mode): yield path, st.st_mtime_ns
                except Exception as e:
                    on_error(e)
            if dir_pred is not None:
                dirs[:] = [d for d in dirs if dir_pred(parent / d, root)]

    def build_dir(self, mtime):
        return self.opts.build / f'serve-{self.server.host_port[1]}-{mtime}'

    def build_site(self, build_next, mtime):
        ok, errors, fixes = False, [], {}
        try:
            self.update_imports(mtime)
            res = sphinx_build(self.opts, 'html', build=build_next,
                               tags=['tdoc-local'], capture_build_errors=True)
            ok = res.returncode == 0

            # Read build errors.
            if (be := build_next / util.build_errors).is_file():
                data = be.read_text('utf-8', errors='replace') \
                         .replace(str(self.opts.source.parent) + os.sep, '')
                errors.extend(r for e in data.split('\0') if (r := e.strip()))

            # Read fixes.
            if (p := build_next / util.fixes).is_file():
                with open(p, 'rb') as f: fixes = json.load(f)

            # Rename the finished build directory to its final location.
            if ok:
                build = self.build_dir(mtime)
                util.retry_on_win(lambda: build_next.rename(build), duration=5)
        except Exception as e:
            _log.error("Build: %(exc)s", exc=e)
            errors.append(str(e).strip())
        ok = ok and not errors
        if not ok and self.opts.exit_on_failure:
            self.returncode = rc_build_failure
            self.server.shutdown()
        return ok, errors, fixes

    _import = '_import'
    _import_glob = f'{_import}/**'

    def list_imports(self):
        import_files = self.opts.cfg.sub('import-files')
        for dst in import_files.keys():
            if isinstance(src := import_files.get(dst), str):
                include = ['**/*.export/**', '**/*.export.*']
                exclude = [self._import_glob]
            else:
                spec = import_files.sub(dst)
                src = spec.get('src')
                include = spec.get('include', [])
                exclude = [self._import_glob] + spec.get('exclude', [])
            src = import_files.as_path(src)
            if not src.exists(): continue
            dst = (self.opts.source / self._import / dst).resolve()
            def pred(path, root):
                path = path.relative_to(root)
                return any(path.full_match(p) for p in include) \
                       and not any(path.full_match(p) for p in exclude)
            srcs = self.find_files(src, file_pred=pred)
            dsts = self.find_files(dst, missing_ok=True)
            yield src, srcs, dst, dsts

    def update_imports(self, mtime):
        for src, srcs, dst, dsts in self.list_imports():
            dsts = set(p for p, _ in dsts)

            # Copy files but don't overwrite if the content hasn't changed.
            for sp, _ in srcs:
                dp = dst / sp.relative_to(src)
                dsts.discard(dp)
                try:
                    cur = dp.read_bytes() if dp.is_file() else None
                    new = util.read_stable(sp)
                    if new != cur:
                        dp.parent.mkdir(parents=True, exist_ok=True)
                        dp.write_bytes(new)
                        os.utime(dp, ns=(dp.stat().st_atime_ns, mtime))
                except Exception as e:
                    _log.error("Copy: %(src)s -> %(dst)s: %(exc)s", src=sp,
                               dst=dp, exc=e)

            # Remove stale files.
            for dp in dsts:
                try:
                    dp.unlink()
                    for p in dp.parents:
                        if p == dst: break
                        try: p.rmdir()
                        except OSError: break
                except Exception as e:
                    _log.error("Remove: %(path)s: %(exc)s", path=dp, exc=e)

    def remove(self, build):
        build.relative_to(self.opts.build)  # Ensure we're below the build dir
        if not build.exists(): return
        def on_error(fn, path, e):
            _log.error("Remove: %(func)s: %(path)s: %(exc)s", func=fn,
                       path=path, exc=e)
        shutil.rmtree(build, onexc=on_error)

    def remove_all(self):
        for build in self.opts.build.glob(
                f'serve-{self.server.host_port[1]}-*'):
            self.remove(build)

    def print_serving(self):
        host, port = self.server.host_port
        if host in ('', '::', '0.0.0.0'):
            host = 'localhost' if 'TDOC_SANDBOX' in os.environ \
                   else socket.getfqdn()
        if ':' in host: host = f'[{host}]'
        o = self.opts.stderr
        o.write(f"Serving at <{o.LBLUE}http://{host}:{port}/{o.NORM}>\n")
        o.flush()
        if self.opts.open and not self.opened:
            self.opened = True
            webbrowser.open_new_tab(f'http://{host}:{port}/')

    def render_build_errors(self, status, errors):
        out = io.StringIO()
        if not errors:
            out.write("""\
<p><b>The build has failed.</b> Please check the terminal output.</p>""")
        else:
            out.write("""\
<p><b>The build has failed.</b> Additional information and context may be \
available in the terminal output.</p>""")
            out.write('<pre class="log m-0 border-1 p-2">')
        for err in errors: self.render_log_record(err, out)
        if errors: out.write('</pre>')
        status.error(out.getvalue())

    _log_prefix_re = re.compile(
        r'^(?:(.+?)(?::(\d+))?: )?(WARNING|ERROR|CRITICAL): ')
    _exc_prefix_re = re.compile(r'^([A-Z][A-Za-z0-9_]+): ')
    _tb_lexer = lexers.PythonTracebackLexer(encoding='utf-8')
    _html_formatter = formatters.HtmlFormatter(nowrap=True)

    def render_log_record(self, err, out):
        out.write('<div>')
        if m := self._log_prefix_re.search(err):
            if v := m[1]:
                out.write(f'<span class="path">{esc(v)}</span>')
                if v := m[2]: out.write(f':<span class="line">{esc(v)}</span>')
                out.write(': ')
            if v := m[3]:
                out.write(f'<span class="lvl-{esc(v[0])}">{esc(v)}</span>: ')
            err = err[len(m[0]):]
        elif m := self._exc_prefix_re.search(err):
            out.write(f'<span class="exc">{esc(m[1])}</span>: ')
            err = err[len(m[0]):]
        if (i := err.find('\nTraceback (most recent call last):\n')) >= 0:
            out.write(esc(err[:i + 1]))
            hl = pygments.highlight(err[i + 1:], self._tb_lexer,
                                    self._html_formatter)
            out.write(f'<div class="highlight">{hl}</div>')
            err = ''
        if err: out.write(esc(err))
        out.write('</div>')

    def render_fix_messages(self, status, fxs):
        if not fxs: return
        for level, fs in sorted(fixes.group(fxs).items(),
                                key=lambda it: util.level_key(it[0])):
            self.render_fix_message(status, level, fs)

    def render_fix_message(self, status, level, fxs):
        out = io.StringIO()
        out.write("""\
<p><b><a href="https://common.t-doc.org/fixes.html">Fixes</a> need to be \
applied.</b> Please check the documentation for each fix and apply them to \
the site.</p>\
<ul class="m-0">""")
        for name, locs in sorted(fxs.items()):
            deadline, title = fixes.attrs(name, 'deadline', 'title')
            out.write(f"""\
<li><a class="mono" href="https://common.t-doc.org/fixes.html#{esc(name)}">\
{esc(name)}</a>""")
            if deadline is not None:
                out.write(f"""\
 [deadline: <span class="deadline">{esc(deadline)}</span>]""")
            if locs: out.write(f' ({len(locs)} locations)')
            if title is not None: out.write(f": {title}")
            if not locs: continue
            out.write(f'<ul class="mono pt-1">')
            for src, line in sorted(locs):
                out.write(f'<li><code class="path">{esc(src)}</code>')
                if line:
                    out.write(f':<code class="line">{esc(str(line))}</code>')
                out.write('</code></li>')
            out.write('</ul>')
        out.write('</ul>')
        status.message(level, out.getvalue())

    def poll_incoming(self):
        incoming = {}
        for repo, name in self.list_remote_repos():
            incoming[name] = set(self.hg_incoming(repo))
        with self.lock: self.incoming = incoming

    @util.tasks
    def check_incoming(self):
        for repo, name in self.list_remote_repos():
            @context.ctx.set_default(f'incoming:{name}')
            @util.suppress(
                lambda name=name: (name, []),
                log=_log.p.exception("Incoming check on %(repo)s", repo=name,
                                     debug=True))
            def task(repo=repo, name=name):
                # Get local revs only if poll_incoming() has never completed yet
                # or if there are incoming revs.
                with self.lock:
                    if (i := self.incoming) is not None and not i.get(name):
                        return name, []
                # Delay the set difference computation to the result function,
                # in the hope that the first round of poll_incoming() completes
                # until then.
                return name, self.hg_log(repo)
            yield task

    @check_incoming.result
    def check_incoming(self, results):
        revs, res = dict(results), {}
        with self.lock:
            for name, rs in revs.items():
                if inc := self.incoming.get(name):
                    inc.difference_update(rs)
                    if inc: res[name] = inc.copy()
        return res

    def hg_incoming(self, repo):
        proc = self.hg(f'--repository={repo}', 'incoming',
                       '--template=\\0{node}', success=None)
        if proc.returncode not in (0, 1): return []
        return proc.stdout.split('\0')[1:]

    def hg_log(self, repo, *args):
        proc = self.hg(f'--repository={repo}', 'log', '--template=\\0{node}',
                       *args, success=None)
        return proc.stdout.split('\0')[1:] if proc.returncode == 0 else []

    def render_incoming(self, status, incoming):
        if not incoming: return
        out = io.StringIO()
        out.write("""\
<p><b>Remote changes are available.</b> Please pull, update and merge the \
following repositories as soon as possible.</p>\
<ul class="m-0">""")
        for repo, revs in sorted(incoming.items()):
            out.write(f"""\
<li><code class="path">{esc(repo)}</code>: {len(revs)} changes</li>""")
        out.write('</ul>')
        status.warning(out.getvalue())

    @util.task
    @util.suppress(list, log=_log.p.exception("Unknown file check", debug=True))
    def check_unknown(self):
        for repo in self.list_repos(imports=False):
            return self.hg_status(repo, '--unknown')
        return []

    def hg_status(self, repo, *args):
        proc = self.hg(f'--repository={repo}', 'status', '--template=\\0{path}',
                       *args, success=None, errors='replace')
        return proc.stdout.split('\0')[1:] if proc.returncode == 0 else []

    def render_unknown(self, status, unknown):
        if not unknown: return
        out = io.StringIO()
        out.write(f"""\
<p><b>The working directory contains {len(unknown)} unknown files.</b> If they \
are needed to build the site, add them to version control (<code>hg \
add</code>). Otherwise, move them to an ignored directory (see \
<code class="path">.hgignore</code>, e.g. <code class="path">tmp</code>), or \
add patterns to <code class="path">.hgignore</code> to ignore them.</p>\
<ul class="m-0">""")
        for path in sorted(unknown):
            out.write(f"""<li><code class="path">{esc(path)}</code></li>""")
        out.write('</ul>')
        status.info(out.getvalue())

    def render_upgrade(self, status):
        if sys.prefix == sys.base_prefix: return  # Not running in a venv
        try:
            reqs = prefix_read('requirements.txt')
            reqs_up = prefix_read('requirements-upgrade.txt')
            if reqs_up == reqs: return
            cur, new = project_version(reqs), project_version(reqs_up)
        except Exception:
            return
        o = self.opts.stderr
        o.write(f"""\
{o.LYELLOW}An upgrade is available:{o.NORM}\
 {o.CYAN}{cur}{o.NORM}{f" => {o.CYAN}{new}{o.NORM}" if new != cur else ""}
Release notes: <{o.LBLUE}https://common.t-doc.org/release-notes.html\
#release-{new.replace('.', '-')}{o.NORM}>
{o.LWHITE}Restart the server to upgrade.{o.NORM}
""")
        status.info(f"""\
<p><b>An upgrade is available:</b> <span class="version">{esc(cur)}</span>\
{f' &rarr; <span class="version">{esc(new)}</span>' if new != cur else ""}. \
Please check the <a href="https://common.t-doc.org/release-notes.html\
#release-{esc(new.replace('.', '-'))}">release notes</a> and restart \
the server to upgrade.</p>""")

    @util.suppress(log=_log.p.exception("Python upgrade check", debug=True))
    def render_python_upgrade(self, status):
        vr = self.opts.cfg.get('python.recommend')
        if not vr or sys.version_info >= (vrt := util.version_tuple(vr)): return
        out = io.StringIO()
        out.write(f"""\
<p><b>Python >=<span class="version">{esc(vr)}</span> is recommended.</b> \
You are currently using Python <span class="version">\
{esc('.'.join(str(v) for v in sys.version_info[:3]))}</span>. \
Please <a href="https://common.t-doc.org/manual/install.html#requirements">""")
        if sys.version_info[:2] == vrt[:2]:
            level = 'info'
            out.write("upgrade</a> to a more recent version.</p>")
        else:
            level = 'warning'
            out.write("install</a> a more recent version.</p>")
        status.message(level, out.getvalue())

    def list_remote_repos(self):
        for repo in self.list_repos():
            if (url := self.hg_path(repo, 'default')) is None: continue
            if not url.startswith(('https://', 'file://')): continue
            name = url.rsplit('/', 1)[-1]
            yield repo, name

    def list_repos(self, site=True, imports=True):
        if site and (p := self.find_repo(self.opts.source)) is not None: yield p
        if imports:
            for src, *_ in self.list_imports():
                if (p := self.find_repo(src)) is not None: yield p

    def find_repo(self, path):
        if (path / '.hg').is_dir(): return path
        for p in path.parents:
            if (p / '.hg').is_dir(): return p

    hg_paths_re = re.compile(r'^paths\.([^=]+)=(.*)$')

    def hg_path(self, repo, name):
        paths = {}
        proc = self.hg(f'--repository={repo}', 'config', 'paths', success=None)
        if proc.returncode != 0: return
        for line in proc.stdout.splitlines():
            if (m := self.hg_paths_re.fullmatch(line)) is None: continue
            paths[m[1]] = m[2]
        while True:
            if (p := paths.get(name)) is None: return
            if (n := p.removeprefix('path://')) == p: return p
            name = n

    def hg(self, *args, **kwargs):
        return util.run('hg', *args, capture_output=True, text=True, **kwargs)

    @wsgi.endpoint('_cache', methods=(http.GET, http.HEAD), final=False,
                   authn=False, refresh_client=False, csrf=False,
                   log_level=logs.DEBUG)
    def wsgi_cache(self, ctx):
        yield from self.serve_file(ctx, self.opts.cache,
                                   self.fix_cache_path_info,
                                   self.on_cache_not_found)

    def _split_cache_path(self, path_info):
        parts = path_info.split('/', 2)
        if parts[0] != '' or len(parts) < 3: return None, None, None
        nv = parts[1].split('@', 1)
        return parts, nv[0], nv[1] if len(nv) > 1 else None

    def fix_cache_path_info(self, path_info):
        parts, name, version = self._split_cache_path(path_info)
        if parts is None or version is not None: return path_info
        if (info := deps.info.get(parts[1])) is None: return path_info
        parts[1] = f'{parts[1]}@{info['version']}'
        return '/'.join(parts)

    def on_cache_not_found(self, path_info, path):
        url = ''
        try:
            parts, name, version = self._split_cache_path(path_info)
            if parts is None or version is None: return
            if (cdn_url := deps.cdn_url(name, version)) is None: return
            url = f'{cdn_url}/{parts[2]}'
            _log.debug("Caching: %(url)s", url=url)
            with util.urlopen(url) as f: data = f.read()
            path.parent.mkdir(parents=True, exist_ok=True)
            with util.write_atomic(path, 'wb') as f: f.write(data)
        except Exception as e:
            _log.error("Cache [%(url)s]: %(exc)s", url=url, exc=e)

    @wsgi.endpoint('', methods=(http.GET, http.HEAD), final=False, authn=False,
                   refresh_client=False, csrf=False, log_level=logs.DEBUG)
    def wsgi_default(self, ctx):
        with self.lock: base = self.directory
        yield from self.serve_file(ctx, base)

    def serve_file(self, ctx, base, fix_path_info=None, on_not_found=None):
        method = ctx.method
        path_info = ctx.path
        if fix_path_info is not None: path_info = fix_path_info(path_info)
        path = self.file_path(path_info, base)
        path.relative_to(base)  # Ensure we're below base
        if (st := try_stat(path)) is None:
            if on_not_found is None: raise http.Error(http.NOT_FOUND)
            on_not_found(path_info, path)
            if (st := try_stat(path)) is None:
                raise http.Error(http.NOT_FOUND)

        if stat.S_ISDIR(st.st_mode):
            parts = parse.urlsplit(path_info)
            if not parts.path.endswith('/'):
                location = parse.urlunsplit(
                    (parts[:2] + (parts[2] + '/',) + parts[3:]))
                ctx.redirect(location, http.MOVED_PERMANENTLY)
                return
            path = path / 'index.html'
            if (st := try_stat(path)) is None:
                raise http.Error(http.NOT_FOUND)

        if not stat.S_ISREG(st.st_mode):
            raise http.Error(http.NOT_FOUND)
        mime_type = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        ctx.respond(http.OK, [
            # TODO: Document why the Access-Control-* headers are needed
            ('Access-Control-Allow-Origin', '*'),
            ('Access-Control-Expose-Headers', '*'),
            ('Content-Type', mime_type),
            ('Content-Length', str(st.st_size)),
        ])
        if method == http.HEAD: return
        yield from ctx.file_wrapper(open(path, 'rb'))

    def file_path(self, path, base):
        trailing = path.rstrip().endswith('/')
        try:
            path = parse.unquote(path, errors='surrogatepass')
        except UnicodeDecodeError:
            path = parse.unquote(path)
        res = base
        for part in filter(None, posixpath.normpath(path).split('/')):
            if pathlib.Path(part).parent.name or part in (os.curdir, os.pardir):
                continue
            res = res / part
        return res / '' if trailing else res

    @wsgi.endpoint(f'{api_base}/terminate', methods=http.POST)
    def wsgi_terminate(self, ctx):
        rc = ctx.json.get('rc', 0)
        yield from ctx.respond_json({})
        try:
            self.returncode = int(rc)
        except ValueError:
            self.returncode = 1
        self.server.shutdown()
