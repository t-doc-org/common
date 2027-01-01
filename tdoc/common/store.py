# Copyright 2024 Remy Blank <remy@c-space.org>
# SPDX-License-Identifier: MIT

import asyncio
import collections
import contextlib
import contextvars
import functools
import json
import re
import secrets
import threading
import time

import bcrypt

from . import context, database, logs, util

_log = logs.logger(__name__)
max_id_len = 64  # Maximum length of globally-unique identifiers
max_voters_per_poll = 100  # Maximum number of voters per poll


class Seqs(dict):
    __slots__ = ()
    mask = (1 << 32) - 1
    mask2 = mask >> 1

    @classmethod
    def newer_than(cls, a, b):
        return b is None or 0 < ((a - b) & cls.mask) <= cls.mask2

    def merge(self, it):
        for key, seq in it:
            if self.newer_than(seq, self.get(key)): self[key] = seq


class Connection(database.Connection):
    def notify(self, *keys):
        raise TypeError("Notification on read-only connection")

    def notifications(self, keys):
        with self.cursor() as cur:
            return Seqs(cur.query(f"""
                select key, seq from notifications
                where key in ({database.placeholders(keys)})
            """, keys))

    def check_origin(self, origin):
        if not origin and not self.local:
            raise database.Error("No origin specified")

    @functools.cached_property
    def users(self): return Users(self)

    @functools.cached_property
    def tokens(self): return Tokens(self)

    @functools.cached_property
    def oidc(self): return Oidc(self)

    @functools.cached_property
    def repo(self): return Repo(self)

    @functools.cached_property
    def groups(self): return Groups(self)

    @functools.cached_property
    def solutions(self): return Solutions(self)

    @functools.cached_property
    def polls(self): return Polls(self)

    @functools.cached_property
    def editors(self): return Editors(self)


class WriteConnection(Connection):
    def __enter__(self):
        self._notify = Seqs()
        return super().__enter__()

    def __exit__(self, typ, value, tb):
        res = super().__exit__(typ, value, tb)
        if typ is None and self._notify:
            self.database.notify(self._notify)
        del self._notify
        return res

    def notify(self, *keys):
        with self.cursor() as cur:
            for key in keys:
                self._notify[key] = cur.row("""
                    insert into notifications (key, seq) values (?, 1)
                    on conflict do update set seq = (seq + 1) & ?
                    returning seq
                """, (key, Seqs.mask))[0]


uid_re = re.compile(r'^(0x[0-9a-f]+|[0-9]+)$')


class Users(database.ConnNamespace):
    def has_perm(self, origin, uid, perm):
        if uid is None: return False
        return bool(self.row("""
            select exists(select 1 from user_memberships
                          where (origin, user) = (?, ?) and group_ in (?, '*'))
        """, (origin, uid, perm))[0])

    def impersonate(self, origin, ruid, euid):
        if euid is None or origin is None: return ruid
        if not self.has_perm(origin, ruid, 'users:impersonate'): return ruid
        found = self.row("""
            select m.group_ is null from users
            left join user_memberships as m
            on (m.origin, m.user) = (?, id)
                and m.group_ in ('*', 'users:no-impersonate')
            where id = ?
        """, (origin, euid), default=(False,))[0]
        return euid if found else ruid

    def list_impersonatable(self, origin):
        with self.cursor() as cur:
            cur.query("""
                select id, name, created from users
                left join user_memberships as m
                on (m.origin, m.user) = (?, id)
                    and m.group_ in ('*', 'users:no-impersonate')
                where m.group_ is null
            """, (origin,))
            return [(uid, name, database.to_datetime(created))
                    for uid, name, created in cur]

    def name(self, uid):
        return self.row("select name from users where id = ?", (uid,),
                        default=(None,))[0]

    def info(self, origin, uid):
        with self.cursor() as cur:
            name, = cur.row("select name from users where id = ?", (uid,))
            perms = [g for g, in cur.query("""
                select group_ from user_memberships
                where (origin, user) = (?, ?)
            """, (origin, uid))]
            tags = []
            if cur.row("select enabled from repo_auth where user = ?", (uid,),
                       default=(False,))[0]:
                tags.append('repo-access')
        return {'name': name, 'perms': perms, 'tags': tags}

    def uid(self, name):
        if isinstance(name, int): return name
        if uid_re.fullmatch(name): return int(name, 0)
        with self.cursor() as cur:
            uids = [u for u, in cur.query("select id from users where name = ?",
                                          (name,))]
        if len(uids) == 1: return uids[0]
        if not uids: raise database.Error(f"User not found: {name}")
        uids.sort()
        raise database.Error(
            f"Ambiguous user name '{name}': {" ".join(f"#{u}" for u in uids)}")

    def list(self, user_re='.*'):
        with self.cursor() as cur:
            return [(uid, name, database.to_datetime(created))
                    for uid, name, created in cur.query("""
                        select id, name, created from users
                        where name regexp :user_re
                            or format('0x%016x', id) regexp :user_re
                            or cast(id as text) regexp :user_re
                    """, {'user_re': user_re})]

    def create(self, names, unique=True):
        if invalid := [n for n in names if not n or uid_re.fullmatch(n)]:
            raise database.Error(
                f"Invalid user names: {" ".join(invalid or '<empty>')}")
        with self.cursor() as cur:
            if unique:
                dupes = [d for d, in cur.query(f"""
                    select distinct name from users
                    where name in ({database.placeholders(names)})
                """, names)]
                if dupes:
                    raise database.Error(
                        f"Duplicate user names: {" ".join(dupes)}")
            now = time.time_ns()
            uids = [1 + secrets.randbelow((1 << 63) - 1) for _ in names]
            cur.update_many("""
                insert into users (id, name, created) values (?, ?, ?)
            """, [(uid, name, now) for uid, name in zip(uids, names)])
        return uids

    def memberships(self, origin, user_re='.*', transitive=False):
        self.check_origin(origin)
        with self.cursor() as cur:
            return list(cur.query("""
                select users.id, users.name, group_, transitive
                from user_memberships
                left join users on users.id = user
                where origin = :origin
                    and (users.name regexp :user_re
                         or format('0x%016x', users.id) regexp :user_re
                         or cast(users.id as text) regexp :user_re)
                    and (:transitive or not transitive)
            """, {'origin': origin, 'user_re': user_re,
                  'transitive': transitive}))


class Tokens(database.ConnNamespace):
    min_generated_token_len = 16

    def authenticate(self, token):
        # TODO: Make this ~constant time
        return self.row("""
            select user from user_tokens
            where token = ? and (expires is null or ? < expires)
        """, (token, time.time_ns()), default=(None,))[0]

    def find(self, user):
        return self.row("""
            select token from user_tokens
            where user = ? and  (expires is null or ? < expires)
            order by created limit 1
        """, (user, time.time_ns()), default=(None,))[0]

    def list(self, user_re='.*', expired=False):
        now = time.time_ns()
        with self.cursor() as cur:
            return [(uid, name, token, database.to_datetime(created),
                     database.to_datetime(expires))
                    for token, uid, name, created, expires in cur.query("""
                        select token, users.id, users.name, user_tokens.created,
                               expires
                        from user_tokens
                        left join users on users.id = user_tokens.user
                        where (users.name regexp :user_re
                               or format('0x%016x', users.id) regexp :user_re
                               or cast(users.id as text) regexp :user_re)
                            and (:expired or expires is null or :now < expires)
                    """, {'user_re': user_re, 'expired': expired, 'now': now})]

    def create(self, uids, expires=None, tokens=None):
        now = time.time_ns()
        expires = database.to_nsec(expires)
        tokens = list(tokens) if tokens is not None else []
        tokens.extend(secrets.token_urlsafe()
                      for _ in range(len(uids) - len(tokens)))
        self.update_many("""
            insert into user_tokens (token, user, created, expires)
                values (?, ?, ?, ?)
        """, [(token, user, now, expires)
              for user, token in zip(uids, tokens)])
        return tokens

    def expire(self, *, tokens=(), uids=(), expires=None):
        expires = database.to_nsec(expires)
        with self.cursor() as cur:
            if tokens:
                cur.update_many("""
                    update user_tokens set expires = ? where token = ?
                """, [(expires, token) for token in tokens])
            if uids:
                cur.update_many("""
                    update user_tokens set expires = ? where user = ?
                """, [(expires, uid) for uid in uids])

    def remove(self, tokens):
        # Don't remove non-generated tokens.
        self.update_many("delete from user_tokens where token = ?",
                         [(t,) for t in tokens
                          if len(t) >= self.min_generated_token_len])


class Oidc(database.ConnNamespace):
    state_lifetime = 10 * 60 * 1_000_000_000

    def create_state(self, state, data):
        self.update("""
            insert into oidc_states (state, created, data) values (?, ?, ?)
        """, (state, time.time_ns(), util.to_json(data)))

    def state(self, state):
        with self.cursor() as cur:
            data = cur.row("select data from oidc_states where state = ?",
                           (state,), default=(None,))[0]
            cur.update("""
                delete from oidc_states where state = ? or created < ?
            """, (state, time.time_ns() - self.state_lifetime))
        if data is None: return
        return json.loads(data)

    def user(self, id_token):
        return self.row("""
            select user from oidc_users where (issuer, subject) = (?, ?)
        """, (id_token['iss'], id_token['sub']), default=(None,))[0]

    def logins(self, user):
        with self.cursor() as cur:
            return [(json.loads(id_token), database.to_datetime(updated))
                    for id_token, updated in cur.query("""
                        select id_token, updated from oidc_users
                        where user = ?
                    """, (user,))]

    def add_login(self, user, id_token):
        self.update("""
            insert or replace into oidc_users
                (issuer, subject, user, id_token, updated)
            values (?, ?, ?, ?, ?)
        """, (id_token['iss'], id_token['sub'], user,
              util.to_json(id_token), time.time_ns()))

    def remove_login(self, user, issuer, subject):
        with self.cursor() as cur:
            id_token = cur.row("""
                select id_token from oidc_users
                where (issuer, subject, user) = (?, ?, ?)
            """, (issuer, subject, user), default=(None,))[0]
            if id_token is not None: id_token = json.loads(id_token)
            cur.update("""
                delete from oidc_users where (issuer, subject, user) = (?, ?, ?)
            """, (issuer, subject, user))
        return id_token


class Repo(database.ConnNamespace):
    def auth(self, uid):
        enabled, prefix = self.row("""
            select enabled, prefix from repo_auth where user = ?
        """, (uid,), default=(False, None))
        return bool(enabled), prefix

    def list_users(self, user_re='.*'):
        with self.cursor() as cur:
            return [(uid, name, bool(enabled), prefix)
                    for uid, name, enabled, prefix in cur.query("""
                        select users.id, users.name, repo_auth.enabled,
                            repo_auth.prefix
                        from repo_auth
                        left join users on users.id = repo_auth.user
                        where users.name regexp :user_re
                            or format('0x%016x', users.id) regexp :user_re
                            or cast(users.id as text) regexp :user_re
                    """, {'user_re': user_re})]

    def enable_auth(self, uid, enable):
        self.update("""
            insert into repo_auth (user, enabled) values (:uid, :enable)
            on conflict (user) do update set enabled = :enable
        """, {'uid': uid, 'enable': bool(enable)})

    def reset_password(self, uid):
        self.update("""
            insert into repo_auth (user, password, prefix)
                values (:uid, null, null)
            on conflict (user) do update
                set (user, password, prefix) = (:uid, null, null)
        """, {'uid': uid})

    def new_password(self, uid, *, rounds=None):
        prefix = 4
        password = secrets.token_urlsafe(secrets.DEFAULT_ENTROPY + prefix)[:71]
        kwargs = {'rounds': rounds} if rounds is not None else {}
        hashed = bcrypt.hashpw(password.encode('ascii'),
                               bcrypt.gensalt(**kwargs))
        self.update("""
            insert into repo_auth (user, password, prefix)
                values (:uid, :pw, :prefix)
            on conflict (user) do update
                set (user, password, prefix) = (:uid, :pw, :prefix)
        """, {'uid': uid, 'pw': hashed.decode('ascii'),
              'prefix': password[:prefix]})
        return password


class Groups(database.ConnNamespace):
    def list(self, group_re='.*'):
        with self.cursor() as cur:
            return [g for g, in cur.query("""
                        select distinct group_ from user_memberships
                        where group_ regexp :group_re
                        union
                        select distinct group_ from group_memberships
                        where group_ regexp :group_re
                        union
                        select distinct member from group_memberships
                        where member regexp :group_re
                    """, {'group_re': group_re})]

    def members(self, origin, group_re='.*', transitive=False):
        self.check_origin(origin)
        with self.cursor() as cur:
            return list(cur.query("""
                select group_, 'user', users.name, transitive
                from user_memberships
                left join users on users.id = user
                where origin = :origin and group_ regexp :group_re
                  and (:transitive or not transitive)
                union all
                select group_, 'group', member, false from group_memberships
                where origin = :origin and group_ regexp :group_re
            """, {'origin': origin, 'group_re': group_re,
                  'transitive': transitive}))

    def memberships(self, origin, group_re='.*'):
        self.check_origin(origin)
        with self.cursor() as cur:
            return list(cur.query("""
                select member, group_ from group_memberships
                where origin = ? and member regexp ?
            """, (origin, group_re)))

    def modify(self, origin, groups, add_users=None, add_groups=None,
               remove_users=None, remove_groups=None):
        self.check_origin(origin)
        with self.cursor() as cur:
            if add_users:
                cur.update_many("""
                    insert or replace into user_memberships
                        (origin, user, group_, transitive)
                    values (?, ?, ?, false)
                """, [(origin, self.users.uid(user), group)
                      for user in add_users for group in groups])
            if remove_users:
                cur.update_many("""
                    delete from user_memberships
                    where (origin, user, group_) = (?, ?, ?)
                """, [(origin, self.users.uid(user), group)
                      for user in remove_users for group in groups])
            if add_groups:
                cur.update_many("""
                    insert or ignore into group_memberships
                        (origin, member, group_) values (?, ?, ?)
                """, [(origin, name, group) for name in add_groups
                      for group in groups])
            if remove_groups:
                cur.update_many("""
                    delete from group_memberships
                    where (origin, member, group_) = (?, ?, ?)
                """, [(origin, name, group) for name in remove_groups
                      for group in groups])
        self.compute_transitive_memberships(origin)

    def clone(self, src_origin, dst_origin):
        self.check_origin(src_origin)
        self.check_origin(dst_origin)
        if src_origin == dst_origin:
            raise database.Error(
                "Cloning group memberships within the same origin")
        with self.cursor() as cur:
            cur.update("""
                insert or ignore into user_memberships
                    (origin, user, group_, transitive)
                select ?, user, group_, false from user_memberships
                where origin = ? and not transitive
            """, (dst_origin, src_origin))
            cur.update("""
                insert or ignore into group_memberships (origin, member, group_)
                select ?, member, group_ from group_memberships where origin = ?
            """, (dst_origin, src_origin))
        self.compute_transitive_memberships(dst_origin)

    def compute_transitive_memberships(self, origin):
        with self.cursor() as cur:
            items = list(cur.query("""
                select user, group_ from user_memberships
                where origin = ? and not transitive
            """, (origin,)))
            gm = collections.defaultdict(list)
            for member, group in cur.query("""
                        select member, group_ from group_memberships
                        where origin = ?
                    """, (origin,)):
                gm[member].append(group)
            trans = set()
            while items:
                uid, group = it = items.pop()
                if it in trans: continue
                trans.add(it)
                items.extend((uid, g) for g in gm.get(group, []))
            cur.update("""
                delete from user_memberships where origin = ? and transitive
            """, (origin,))
            cur.update_many("""
                insert or ignore into
                    user_memberships (origin, user, group_, transitive)
                    values (?, ?, ?, true)
            """, [(origin, uid, group) for uid, group in trans])


class Solutions(database.ConnNamespace):
    @staticmethod
    def show_key(origin, page):
        return f'solutions:{origin}:{page}'

    def set_show(self, origin, page, show):
        self.update("""
            insert or replace into solutions (origin, page, show)
                values (?, ?, ?)
        """, (origin, page, show))
        self.notify(self.show_key(origin, page))

    def get_show(self, origin, page):
        return self.row("""
            select show from solutions where (origin, page) = (?, ?)
        """, (origin, page), default=(None,))[0]


class Polls(database.ConnNamespace):
    @staticmethod
    def poll_key(origin, poll):
        return f'polls:{origin}:{poll}'

    @staticmethod
    def voter_key(origin, poll, voter):
        return f'polls:{origin}:{poll}:{voter}'

    def open(self, origin, poll, mode, answers, expires=None):
        self.update("""
            insert into polls
                (origin, id, mode, answers, expires, results, solutions)
                values (:origin, :poll, :mode, :answers, :expires, 0, 0)
            on conflict do update
                set (mode, answers, expires, results, solutions)
                = (:mode, :answers, :expires, 0, 0)
        """, {'origin': origin, 'poll': poll, 'mode': mode,
             'answers': answers, 'expires': expires})
        self.notify(self.poll_key(origin, poll))

    def close(self, origin, ids):
        self.update_many("""
            insert into polls (origin, id, mode) values (?, ?, null)
            on conflict do update set mode = null
        """, [(origin, p) for p in ids])
        self.notify(*(self.poll_key(origin, p) for p in ids))

    def results(self, origin, ids, value):
        value = bool(value)
        self.update_many("""
            insert into polls (origin, id, results)
                values (:origin, :poll, :results)
            on conflict do update set results = :results
        """, [{'origin': origin, 'poll': p, 'results': value} for p in ids])
        self.notify(*(self.poll_key(origin, p) for p in ids))

    def solutions(self, origin, ids, value):
        value = bool(value)
        self.update_many("""
            insert into polls (origin, id, solutions)
                values (:origin, :poll, :solutions)
            on conflict do update set solutions = :solutions
        """, [{'origin': origin, 'poll': p, 'solutions': value} for p in ids])
        self.notify(*(self.poll_key(origin, p) for p in ids))

    def clear(self, origin, ids):
        phs = database.placeholders(ids)
        args = (origin, *ids)
        with self.cursor() as cur:
            voters = list(cur.query(f"""
                select distinct poll, voter from poll_votes
                where origin = ? and poll in ({phs})
            """, args))
            cur.update(f"""
                delete from poll_votes where origin = ? and poll in ({phs})
            """, args)
        self.notify(*(self.poll_key(origin, p) for p in ids),
                    *(self.voter_key(origin, p, v) for p, v in voters))

    def vote(self, origin, poll, voter, answer, vote):
        if len(voter) > max_id_len: raise database.Error("Invalid voter ID")
        mode, exp, answers = self.row("""
            select mode, expires, answers from polls
            where (origin, id) = (?, ?)
        """, (origin, poll), default=(None, None, 0))
        if mode is None or (exp is not None and time.time_ns() >= exp):
            raise database.Error("Voting is closed")
        if answer < 0 or answer >= answers:
            raise database.Error("Invalid answer")
        self.notify(self.poll_key(origin, poll),
                    self.voter_key(origin, poll, voter))
        with self.cursor() as cur:
            if not vote:
                cur.update("""
                    delete from poll_votes
                    where (origin, poll, voter, answer) = (?, ?, ?, ?)
                """, (origin, poll, voter, answer))
                return
            if mode != 'multi':
                cur.update("""
                    delete from poll_votes
                    where (origin, poll, voter) = (?, ?, ?) and answer != ?
                """, (origin, poll, voter, answer))
            cur.update("""
                insert or replace into poll_votes
                    (origin, poll, voter, answer) values (?, ?, ?, ?)
            """, (origin, poll, voter, answer))
            voters = cur.row("""
                select count(distinct voter) from poll_votes
                where (origin, poll) = (?, ?)
            """, (origin, poll))[0]
        if voters > max_voters_per_poll: raise database.Error("Too many voters")

    def poll_data(self, origin, poll, force_results=False):
        with self.cursor() as cur:
            mode, exp, results, solutions = cur.row("""
                select mode, expires, results, solutions from polls
                where (origin, id) = (?, ?)
            """, (origin, poll), default=(None, None, False, False))
            if exp is not None and time.time_ns() >= exp: mode = None
            voters, votes = cur.row("""
                select count(distinct voter), count(*) from poll_votes
                where (origin, poll) = (?, ?)
            """, (origin, poll))
            data = {'open': mode is not None, 'results': bool(results),
                    'solutions': bool(solutions), 'voters': voters,
                    'votes': votes, 'exp': exp}
            if results or force_results:
                data['answers'] = dict(cur.query("""
                    select answer, count(*) from poll_votes
                    where (origin, poll) = (?, ?)
                    group by answer order by answer
                """, (origin, poll)))
        return data

    def votes_data(self, origin, voter, pids):
        with self.cursor() as cur:
            votes = collections.defaultdict(list)
            for p, a in cur.query(f"""
                        select poll, answer from poll_votes
                        where (origin, voter) = (?, ?)
                          and poll in ({database.placeholders(pids)})
                        order by poll, answer
                    """, (origin, voter, *pids)):
                votes[p].append(a)
        return {'votes': votes}


class Editors(database.ConnNamespace):
    # Text versioning:
    #  - Version 0 is the initial text of the editor.
    #  - Version N has N changes applied on top of the initial text.
    #  - Change N mutates version N-1 to N. Changes are numbered from 1 to N.
    #  - The version in editor_histories is the version when all changes of the
    #    row have been applied.

    @staticmethod
    def instance_key(origin, editor, instance):
        return f'editor:{origin}:{editor}:{instance}'

    def version(self, origin, editor, instance):
        return self.row("""
            select version from editor_instances
            where (origin, editor, instance) = (?, ?, ?)
        """, (origin, editor, instance), default=(0,))[0]

    def text(self, origin, editor, instance):
        version, text = self.row("""
            select version, text from editor_instances
            where (origin, editor, instance) = (?, ?, ?)
        """, (origin, editor, instance), default=(0, None))
        return version, json.loads(text) if text is not None else None

    def pull(self, origin, editor, instance, version):
        with self.cursor() as cur:
            if version == 0:
                iid, initial_version, initial_text = cur.row("""
                    select id, initial_version, initial_text
                    from editor_instances
                    where (origin, editor, instance) = (?, ?, ?)
                """, (origin, editor, instance), default=(None, None, None))
                if initial_version != 0: initial_text = None
            else:
                iid = cur.row("""
                    select id from editor_instances
                    where (origin, editor, instance) = (?, ?, ?)
                """, (origin, editor, instance), default=(None,))[0]
                initial_text = None
            if iid is None: return None, []
            updates, wv = [], version
            for v, c, us in cur.query("""
                        select version, client, updates from editor_histories
                        where instance = ? and version > ?
                        order by version
                    """, (iid, version)):
                us = json.loads(us)
                if not updates and (lu := v - version) < len(us):
                    us = us[-lu:]  # Cut exceeding updates from head
                wv += len(us)
                if v != wv:
                    raise database.Error(
                        f"Inconsistent editor history entry at version {v}")
                updates.append((c, us))
        if initial_text is not None: initial_text = json.loads(initial_text)
        return initial_text, updates

    def push(self, origin, editor, instance, version, client, updates,
             text, user, initial_text):
        if len(editor) > max_id_len: raise database.Error("Invalid editor ID")
        if len(client) > max_id_len: raise database.Error("Invalid client ID")
        if not isinstance(updates, list):
            raise database.Error("Invalid type for updates")
        if len(updates) == 0: return True
        with self.cursor() as cur:
            iid, v = cur.row("""
                select id, version from editor_instances
                where (origin, editor, instance) = (?, ?, ?)
            """, (origin, editor, instance), default=(None, 0))
            if version != v:
                if version > v:
                    raise database.Error(
                        f"Editor update version too large: {version} > {v}")
                return False
            version += len(updates)
            if iid is None:
                initial_version = 0
                if initial_text is None:  # TODO(1.4): Turn this into an error
                    # The initial text wasn't provided (old client); use the
                    # current text as the initial one.
                    initial_version = version
                    initial_text = text
                cur.update("""
                    insert into editor_instances
                        (origin, editor, instance, version, text,
                         initial_version, initial_text)
                    values (?, ?, ?, ?, ?, ?, ?)
                """, (origin, editor, instance, version, util.to_json(text),
                      initial_version, util.to_json(initial_text)))
                iid = cur.lastrowid
            else:
                cur.update("""
                    update editor_instances set (version, text) = (?, ?)
                    where id = ?
                """, (version, util.to_json(text), iid))
            cur.update("""
                insert into editor_histories
                    (instance, version, client, updates, count, time, user)
                values (?, ?, ?, ?, ?, ?, ?)
            """, (iid, version, client, util.to_json(updates), len(updates),
                  time.time_ns(), user))
        self.notify(self.instance_key(origin, editor, instance))
        return True

    def history(self, origin, editor, instance, version):
        with self.cursor() as cur:
            iid, initial_version, initial_text = cur.row("""
                select id, initial_version, initial_text from editor_instances
                where (origin, editor, instance) = (?, ?, ?)
            """, (origin, editor, instance), default=(None, None, None))
            if iid is None: return None, None, [], []
            updates, users, wv = [], {}, None
            for v, t, us, user in cur.query("""
                        select version, time, updates, users.name
                        from editor_histories
                        left join users on users.id = user
                        where instance = ?
                            and version > ? and version - count + 1 <= ?
                        order by version
                    """, (iid, initial_version, version)):
                us = json.loads(us)
                if wv is None:
                    wv = v
                    if (lu := v - initial_version) < len(us):
                        us = us[-lu:]  # Cut exceeding updates from head
                else:
                    wv += len(us)
                    if v != wv:
                        raise database.Error(
                            f"Inconsistent editor history entry at version {v}")
                if v > version:
                    us = us[:version - v]  # Cut exceeding updates from tail
                    v = version
                if (ui := users.get(user)) is None:
                    ui = users[user] = len(users)
                updates.append((database.to_datetime(t), us, ui))
        return initial_version, json.loads(initial_text), updates, list(users)


class Waker:
    def __init__(self, limit):
        self.limit = limit
        self._wake = asyncio.Event()

    async def wait(self, until=None):
        if self.limit is not None and (d := self.limit()) > 0:
            await asyncio.sleep(d)
        timeout = None
        if until is not None:
            timeout = until - time.time_ns()
            if timeout <= 0: return
            timeout /= 1_000_000_000
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(timeout):
                await self._wake.wait()
        self._wake.clear()

    def wake(self):
        self._wake.set()


class WakerSet(set):
    __slots__ = ('seq',)

    def __init__(self, seq=None):
        super().__init__()
        self.seq = seq


class Store(database.Database):
    Connection = Connection
    WriteConnection = WriteConnection

    def __init__(self, *, config, aio, **kwargs):
        super().__init__(config=config, type='store', aio=aio, **kwargs)
        self.poll_interval = config.get('poll_interval', 1)
        self.wakers = {}
        self._wake = Seqs()
        self._notify = asyncio.Event()

    def __enter__(self):
        _log.debug("Store: %(path)s",
                   path=self.path if self.path is not None else ':memory:')
        res = super().__enter__()
        self.dispatcher = self.aio.create_task(
            self.dispatch(), name='store:dispatcher',
            context=contextvars.Context())
        return res

    def __exit__(self, typ, value, tb):
        _log.debug("Store: stopping")
        self.aio.cancel_task(self.dispatcher)
        self.aio.join_task(self.dispatcher)
        res = super().__exit__(typ, value, tb)
        _log.debug("Store: done")
        return res

    @contextlib.asynccontextmanager
    async def waker(self, keys, limit=None):
        seqs = None
        if self.poll_interval > 0:
            async with util.in_thread():
                with self.read() as db: seqs = db.notifications(keys)
        w = Waker(limit)
        for key in keys:
            if (ws := self.wakers.get(key)) is None:
                ws = self.wakers[key] = WakerSet(
                    seqs.get(key) if seqs is not None else None)
            ws.add(w)
        try:
            yield w
        finally:
            for key in keys:
                ws = self.wakers[key]
                ws.remove(w)
                if not ws: del self.wakers[key]

    def notify(self, seqs):
        def notify():
            self._wake.merge(seqs.items())
            self._notify.set()
        self.aio.call_soon(notify)

    async def dispatch(self):
        # TODO: Make more resilient against DB errors
        next_poll = None
        if self.poll_interval > 0:
            loop = asyncio.get_running_loop()
            next_poll = loop.time() + self.poll_interval
        with context.tags.add('db:notification'):
            while True:
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout_at(next_poll):
                        await self._notify.wait()
                self._notify.clear()
                wakers = set()
                self._update_waker_seqs(self._wake, wakers)
                self._wake.clear()
                if next_poll is not None and (t := loop.time()) >= next_poll:
                    if self.wakers:
                        keys = list(self.wakers)
                        async with util.in_thread():
                            with self.read() as db:
                                seqs = db.notifications(keys)
                        self._update_waker_seqs(seqs, wakers)
                    next_poll = t + self.poll_interval
                for w in wakers: w.wake()

    def _update_waker_seqs(self, seqs, updated):
        for key, seq in seqs.items():
            if (ws := self.wakers.get(key)) is not None \
                    and Seqs.newer_than(seq, ws.seq):
                ws.seq = seq
                updated.update(ws)

    def version_1(self, cur, local, now):
        super().version_1(cur, local, now)
        cur.create("""
            create table auth (
                token text primary key,
                perms text not null
            ) strict
        """)
        cur.create("""
            create table log (
                time integer not null,
                location text not null,
                session text,
                data text
            ) strict
        """)
        if not local: return
        cur.update("insert into auth (token, perms) values ('*', '*')")

    def version_2(self, cur, local, now):
        # Convert the meta table to "without rowid".
        cur.create("""
            create table meta_ (
                key text primary key,
                value any
            ) strict, without rowid
        """)
        cur.update("insert into meta_ select * from meta")
        cur.update("drop table meta")
        cur.update("alter table meta_ rename to meta")

        # Create tables for user management.
        cur.create("""
            create table users (
                id integer primary key,
                name text not null unique,
                created integer not null
            ) strict
        """)
        cur.create("""
            create table user_tokens (
                token text primary key,
                user integer not null,
                created integer not null,
                expires integer,
                foreign key (user) references users (id)
            ) strict, without rowid
        """)

        # Create tables for group management.
        cur.create("""
            create table user_memberships (
                origin text not null,
                user integer not null,
                group_ text not null,
                transitive integer not null,
                primary key (origin, user, group_),
                foreign key (user) references users (id)
            ) strict, without rowid
        """)
        cur.create("""
            create table group_memberships (
                origin text not null,
                member text not null,
                group_ text not null,
                primary key (origin, member, group_)
            ) strict, without rowid
        """)

        # Create table for solutions state management.
        cur.create("""
            create table solutions (
                origin text not null,
                page text not null,
                show text not null,
                primary key (origin, page)
            ) strict, without rowid
        """)

        if not local: return
        cur.update("""
            insert into users (id, name, created) values (1, 'admin', ?)
        """, (now,))
        cur.update("""
            insert into user_tokens (token, user, created)
                values ('admin', 1, ?)
        """, (now,))
        cur.update("""
            insert into user_memberships (origin, user, group_, transitive)
                values ('', 1, '*', false)
        """)

    def version_3(self, cur, local, now):
        # Create tables for poll state.
        # TODO: Add an integer primary key to polls, and reference it from
        # poll_votes. Convert the latter to "without rowid".
        cur.create("""
            create table polls (
                origin text not null,
                id text not null,
                mode text,
                answers integer not null default 0,
                expires integer,
                results integer not null default 0,
                solutions integer not null default 0,
                primary key (origin, id)
            ) strict
        """)
        cur.create("""
            create table poll_votes (
                origin text not null,
                poll text not null,
                voter text not null,
                answer integer not null,
                primary key (origin, poll, voter, answer),
                foreign key (origin, poll) references polls (origin, id)
            ) strict
        """)

    def version_4(self, cur, local, now):
        cur.create("""
            create table notifications (
                key text primary key,
                seq integer not null
            ) strict, without rowid
        """)

    def version_5(self, cur, local, now):
        # Remove the uniqueness constraint on user names.
        cur.create("""
            create table users_ (
                id integer primary key,
                name text not null,
                created integer not null
            ) strict
        """)
        cur.update("insert into users_ select * from users")
        cur.update("drop table users")
        cur.update("alter table users_ rename to users")

        # Create tables for OIDC.
        # The oidc_users table is intentionally not "without rowid", because the
        # id_token can be large.
        cur.create("""
            create table oidc_states (
                state text primary key,
                created integer not null,
                data text not null
            ) strict, without rowid
        """)
        cur.create("""
            create table oidc_users (
                issuer text not null,
                subject text not null,
                user integer not null,
                id_token text not null,
                updated integer not null,
                primary key (issuer, subject),
                foreign key (user) references users (id)
            ) strict
        """)
        cur.create("create index user_oidcs on oidc_users (user)")

    def version_6(self, cur, local, now):
        # Drop unused tables.
        cur.update("drop table auth")
        cur.update("drop table log")

    def version_7(self, cur, local, now):
        # Create table for repository authentication.
        cur.create("""
            create table repo_auth (
                user integer primary key,
                password text not null,
                prefix text,
                foreign key (user) references users (id)
            ) strict
        """)

    def version_8(self, cur, local, now):
        # Add the "enabled" column and allow rows without a password.
        cur.create("""
            create table repo_auth_ (
                user integer primary key,
                enabled integer not null default 0,
                password text,
                prefix text,
                foreign key (user) references users (id)
            ) strict
        """)
        cur.update("""
            insert into repo_auth_ (user, enabled, password, prefix)
            select user, 1, password, prefix from repo_auth
        """)
        cur.update("drop table repo_auth")
        cur.update("alter table repo_auth_ rename to repo_auth")

    def version_9(self, cur, local, now):
        # Rename the 'dev' key in meta to 'local'.
        if not any(cur.query("select 1 from meta where key = 'local'")):
            cur.update("""
                insert into meta values (
                    'local',
                    coalesce((select value from meta where key = 'dev'), 0))
            """)
            cur.update("delete from meta where key = 'dev'")

    def version_10(self, cur, local, now):
        # Create tables for editor content.
        cur.create("""
            create table editor_instances (
                id integer primary key,
                origin text not null,
                editor text not null,
                instance text not null,
                version integer not null,
                text text not null
            ) strict
        """)
        cur.create("""
            create unique index editor_instances_oei
            on editor_instances (origin, editor, instance)
        """)
        cur.create("""
            create table editor_histories (
                instance integer not null,
                version integer not null,
                client text not null,
                updates text not null,
                time integer not null,
                user integer,
                primary key (instance, version),
                foreign key (instance) references editor_instances (id),
                foreign key (user) references users (id)
            ) strict, without rowid
        """)

    def version_11(self, cur, local, now):
        # Add the "initial_version" and "initial_text" columns to the
        # editor_instances table, setting them to the current version and text.
        # Renumber versions from [0..N-1] to [1..N].
        cur.create("""
            create table editor_instances_ (
                id integer primary key,
                origin text not null,
                editor text not null,
                instance text not null,
                version integer not null,
                text text not null,
                initial_version integer not null,
                initial_text text not null
            ) strict
        """)
        cur.update("""
            insert into editor_instances_
                (id, origin, editor, instance, version, text,
                 initial_version, initial_text)
            select id, origin, editor, instance, version + 1, text,
                   version + 1, text
            from editor_instances
        """)
        cur.update("drop index editor_instances_oei")
        cur.update("drop table editor_instances")
        cur.update("alter table editor_instances_ rename to editor_instances")
        cur.create("""
            create unique index editor_instances_oei
            on editor_instances (origin, editor, instance)
        """)

        # Add the "count" column to the editor_histories table. Renumber
        # versions from [0..N-1] to [1..N].
        cur.create("""
            create table editor_histories_ (
                instance integer not null,
                version integer not null,
                client text not null,
                updates text not null,
                count integer not null,
                time integer not null,
                user integer,
                primary key (instance, version),
                foreign key (instance) references editor_instances (id),
                foreign key (user) references users (id)
            ) strict, without rowid
        """)
        cur.update("""
            insert into editor_histories_
                (instance, version, client, updates, count, time, user)
            select instance, version + 1, client, updates,
                   json_array_length(updates), time, user
            from editor_histories
        """)
        cur.update("drop table editor_histories")
        cur.update("alter table editor_histories_ rename to editor_histories")
