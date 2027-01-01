// Copyright 2024 Remy Blank <remy@c-space.org>
// SPDX-License-Identifier: MIT

import * as api from './api.js';
import * as cm from './codemirror.js';
import * as core from './core.js';
const {elmt, on, qs} = core;

// React to theme changes and update all editor themes as well.
const theme = new cm.state.Compartment();
const lightTheme = cm.view.EditorView.theme({}, {dark: false});
const darkTheme = cm.oneDark;

function currentTheme() {
    return document.documentElement.dataset.theme === 'dark' ?
           darkTheme : lightTheme;
}

document.addEventListener('themechange', e => {
    const curTheme = currentTheme();
    for (const div of document.querySelectorAll('div.cm-editor')) {
        cm.view.EditorView.findFromDOM(div).dispatch(
            {effects: theme.reconfigure(curTheme)});
    }
});

// The default extensions appended to the user-provided ones.
const defaultExtensions = [
    cm.autocomplete.autocompletion({defaultKeymap: false}),
    cm.autocomplete.closeBrackets(),
    cm.language.bracketMatching(),
    cm.language.indentOnInput(),
    cm.language.indentUnit.of('  '),
    cm.language.syntaxHighlighting(cm.language.defaultHighlightStyle,
                                   {fallback: true}),
    cm.search.highlightSelectionMatches(),
    cm.state.EditorState.allowMultipleSelections.of(true),
    cm.state.EditorState.tabSize.of(2),
    cm.view.crosshairCursor(),
    cm.view.drawSelection(),
    cm.view.dropCursor(),
    cm.view.highlightSpecialChars(),
    cm.view.keymap.of([
        {key: 'Mod-e', run: cm.commands.deleteLine},
        ...cm.autocomplete.closeBracketsKeymap,
        ...cm.autocomplete.completionKeymap.map(
            k => k.key === 'Enter' ? {...k, key: 'Tab'} : k),
        ...cm.commands.defaultKeymap.map(
            k => k.key === 'Home' ? {
                ...k,
                run: cm.commands.cursorLineStart,
                shift: cm.commands.selectLineStart,
            } : k
        ),
        ...cm.commands.historyKeymap,
        cm.commands.indentWithTab,
        ...cm.language.foldKeymap,
        ...cm.lint.lintKeymap,
        ...cm.search.searchKeymap,
    ]),
    cm.view.rectangularSelection(),
    cm.view.EditorView.lineWrapping,
];

export const readOnly = [
    cm.state.EditorState.readOnly.of(true),
    cm.view.EditorView.editorAttributes.of({class: 'read-only'}),
];
const editable = [
    cm.view.highlightActiveLine(),
    cm.view.highlightActiveLineGutter(),
    cm.commands.history({minDepth: 1000}),
];
const lineNos = [
    cm.language.foldGutter(),
    cm.view.lineNumbers(),
];

// Create a new editor.
export function create(config) {
    const extensions = [
        theme.of(currentTheme()),
        config.readOnly ? readOnly : editable,
        config.lineNos ? lineNos : [],
        config.style ?
            cm.view.EditorView.editorAttributes.of({style: config.style}) : [],
        defaultExtensions,
    ];
    if (config.language) {
        const lang = cm.languages[config.language];
        if (lang) extensions.push(lang());
    }
    return new cm.view.EditorView({
        ...config,
        extensions: [...config.extensions, ...extensions],
    });
}

// Find an editor in or below the given element. Returns null if no editor is
// found.
export function find(el) {
    const dom = el.querySelector('div.cm-editor');
    return dom ? cm.view.EditorView.findFromDOM(dom) : null;
}

// An array of transactions. Each transaction must be based on the previous
// state; using add() ensures this is the case.
export class Transactions extends Array {
    constructor(state) {
        super();
        this.state = state;
    }

    add(...specs) {
        for (const s of specs) {
            const tr = this.state.update(s);
            this.push(tr);
            this.state = tr.state;
        }
    }
}

// A view plugin calling fn() when the view is destroyed.
export function onDestroy(fn) {
    return cm.view.ViewPlugin.define((v, a) => ({destroy: fn}));
}

// A panel with a "close" button at the top right that destroys the view.
function viewPanel(fn) {
    return cm.view.showPanel.of(view => {
        const res = fn(view);
        res.dom.classList.add('view-panel');
        const close =
            elmt`<button name="close" aria-label="close">&times;</button>`;
        on(close).click(e => { view.destroy(); });
        res.dom.prepend(close);
        return res;
    });
}

// Returns a new configuration facet.
function configFacet() {
    return cm.state.Facet.define({
        combine(configs) { return cm.state.combineConfig(configs, {}); },
    });
}

// A Facet holding the configuration for a Store.
const storeConfig = configFacet();

// A base class for an editor backend store.
class Store {
    static instances = new Map();
    static ro = new cm.state.Compartment();

    static extensions(plugin) {
        return [this.ro.of(readOnly)];
    }

    static define() {
        const cls = this;
        return cm.view.ViewPlugin.fromClass(cls, {
            eventObservers: {
                blur() { this.storer.flush(); },
            },
            provide(plugin) { return cls.extensions(plugin); },
        });
    }

    get config() { return this.view.state.facet(storeConfig); }

    constructor(view) {
        this.view = view;
        this.storer = new core.RateLimited({min: 1000, max: 5000});
        Store.instances.set(this.config.id, this);
    }

    destroy() {
        this.flush();
        Store.instances.delete(this.config.id);
    }

    update(update) {
        if (!update.docChanged) return;
        for (const tr of update.transactions) {
            if (tr.annotation(cm.state.Transaction.remote)) return;
        }
        this.onLocalChange(update.state.doc);
    }

    schedule(fn) { this.storer.schedule(fn); }
    flush() { this.storer.flush(); }
    status(status, msg) { this.config.onStatus?.(status, msg); }

    setText(text, history = false) {
        return {
            changes: {from: 0, to: this.view.state.doc.length, insert: text},
            annotations: [cm.state.Transaction.remote.of(true),
                          cm.state.Transaction.addToHistory.of(history)],
        };
    }

    readOnly(value) {
        return {
            effects: this.constructor.ro.reconfigure(value ? readOnly : []),
        };
    }
}

// Ensure that the text of editors is stored before navigating away.
// TODO: Flush in visibilitychange, block in beforeunload
on(window).beforeunload(() => {
    for (const store of Store.instances.values()) store.flush();
    // TODO: Ask for confirmation if there are unsaved changes
});

// A backend store using localStorage.
class LocalStore extends Store {
    static prefix = 'tdoc:editor:';
    static extension = this.define();

    static get(id) { return localStorage.getItem(this.prefix + id); }
    static set(id, value) { localStorage.setItem(this.prefix + id, value); }
    static del(id) { localStorage.removeItem(this.prefix + id); }

    constructor(view) {
        super(view);
        this.status('local',
                    "The editor content is saved locally in this browser.");
        queueMicrotask(() => {  // State cannot be changed in constructor
            const config = this.config;
            const text = this.constructor.get(config.id);
            this.view.dispatch(text != null ? this.setText(text) : {},
                               this.readOnly(false));
            config.onReady?.();
        });
    }

    onLocalChange(doc) {
        this.schedule(() => {
            const config = this.config;
            if (!doc.eq(config.initial)) {
                this.constructor.set(config.id, doc.toString());
            } else {
                this.constructor.del(config.id);
            }
        });
    }
}

export function localStore(config) {
    return [storeConfig.of(config), LocalStore];
}

export function localStoreText(id) { return LocalStore.get(id); }

export function localView(id, config) {
    return create({
        ...config, readOnly: true,
        extensions: [
            ...config.extensions,
            localStore({id}),
            cm.view.keymap.of([{key: "Escape", preventDefault: true,
                                run: v => v.destroy()}]),
            cm.state.Prec.lowest(viewPanel(view => ({
                dom: elmt`\
<div class="message warning text-end">\
Locally-stored editor content (can be edited when logged out).\
</div>`,
            }))),
        ],
    });
}

// Update the text of editors when their stored content changes.
on(window).storage(e => {
    if (e.storageArea !== localStorage) return;
    if (!e.key.startsWith(LocalStore.prefix)) return;
    const store = Store.instances.get(e.key.slice(LocalStore.prefix.length));
    if (store instanceof LocalStore) {
        store.view.dispatch(store.setText(e.newValue, true));
    }
});

const backoffCfg = {min: 1000, max: 10000};

// A collaborative backend store using the API.
class CollabStore extends Store {
    static collab = new cm.state.Compartment();
    static extension = this.define();

    static extensions(plugin) {
        return [super.extensions(plugin), this.collab.of([])];
    }

    constructor(view) {
        super(view);
        this.poke = new core.CondVar();
        this.status('init', "Loading...");
        this.sync();  // Background
    }

    destroy() {
        this._stop = true;
        this.poke.notify();
        super.destroy();
    }

    saved() {
        this.status('saved', "The editor content is saved in the cloud.");
    }

    onLocalChange(doc) {
        this.status('push', "Saving...");
        this.schedule(() => {
            this._push = true;
            this.poke.notify();
        });
        this.lastLocalChange = Date.now();
    }

    async sync() {
        // Fetch the initial editor text.
        const version = await core.withBackoff(
            backoffCfg, () => this.init(),
            e => { this.status('error', e.toString()); });
        this.saved();

        // Start the remote watcher.
        let remoteVersion = version;
        this.watch = new api.Watch(
            {name: 'editor', editor: this.config.id},
            data => {
                remoteVersion = data.version;
                this._pull = true;
                this.poke.notify();
            });
        api.events.sub({add: [this.watch]});  // Background

        // Whenever poked, pull remote updates until synchronized, then push
        // if requested. Pulling is prioritized because pushes fail if there are
        // remote updates.
        try {
            const wakeup = () => this._stop || this._pull || this._push;
            const wakeupErr = () => this._stop;
            let wargs = [wakeup], pushing = false;
            for (let retries = 0;;) {
                await this.poke.wait(...wargs);
                if (this._stop) break;
                wargs = [wakeup];
                try {
                    // Keep pulling as long as there are remote updates.
                    this._pull = false;
                    let pulled = false;
                    for (;;) {
                        const v = cm.collab.getSyncedVersion(this.view.state);
                        if (v === remoteVersion) break;
                        if (core.debug('editor')) {
                            console.log(`Pulling ${v} => ${remoteVersion}`);
                        }
                        await this.pull();
                        pulled = true;
                    }

                    // Push local updates if there are any.
                    const push = this._push;
                    this._push = false;
                    if (cm.collab.sendableUpdates(this.view.state).length > 0) {
                        if (pulled || push || pushing) {
                            if (core.debug('editor')) {
                                const st = this.view.state;
                                const v = cm.collab.getSyncedVersion(st);
                                const u = cm.collab.sendableUpdates(st).length;
                                console.log(`Pushing ${v} => ${v + u}`);
                            }
                            pushing = true;
                            await this.push();
                            pushing = false;
                        }
                    } else {
                        this.saved();
                    }
                    retries = 0;
                } catch (e) {
                    if (core.debug('editor')) console.error(e)
                    wargs = [wakeupErr, core.backoff(backoffCfg, retries++)];
                    this.status('error', e.toString());
                }
            }
        } finally {
            api.events.sub({remove: [this.watch]});  // Background
        }
    }

    editor(req) { return api.unary({path: '/editor'}, req); }

    async init() {
        const config = this.config;
        const {version, text} = await this.editor({init: config.id});
        const trs = new Transactions(this.view.state);
        // This needs to be a separate transaction, otherwise the change is
        // reported to the collab plugin.
        if (text !== null) trs.add(this.setText(cm.state.Text.of(text)));
        trs.add({
            effects: this.constructor.collab.reconfigure(cm.collab.collab({
                startVersion: version, clientID: await core.randomId(6),
            })),
        }, this.readOnly(false));
        this.view.dispatch(trs);
        config.onReady?.();
        return version;
    }

    async pull() {
        const version = cm.collab.getSyncedVersion(this.view.state);
        const resp = await this.editor({pull: this.config.id, version});
        if (this._stop) return;
        if (version === 0 && resp.initial_text != null) {
            const initial = cm.state.Text.of(resp.initial_text);
            if (!initial.eq(this.config.initial)) {
                this.view.dispatch(this.readOnly(true));
                this._stop = true;  // We can't recover from this
                throw new Error(`\
Initial editor content mismatch.
Please copy the current editor content, reload the page and merge manually.`);
            }
        }
        const up = [];
        for (const [c, us] of resp.updates) {
            for (const u of us) {
                up.push({clientID: c, changes: cm.state.ChangeSet.fromJSON(u)});
            }
        }
        this.view.dispatch(cm.collab.receiveUpdates(this.view.state, up));
    }

    async push() {
        const st = this.view.state;
        const version = cm.collab.getSyncedVersion(st);
        const {success} = await this.editor({
            push: this.config.id, version, client: cm.collab.getClientID(st),
            updates: cm.collab.sendableUpdates(st).map(u => u.changes.toJSON()),
            text: st.doc.toJSON(),
            ...version === 0 ? {
                initial_text: this.config.initial.toJSON(),
            } : undefined,
        });
        return success;
    }

    async history() {
        const state = this.view.state;
        const version = cm.collab.getSyncedVersion(state);
        const updates = cm.collab.sendableUpdates(state).slice();
        const lastLocalChange = this.lastLocalChange;
        let initial_version, users, doc;
        const history = await api.server_stream(
            {path: '/editor/history', timeout: 15000},
            {editor: this.config.id, version},
            async rpc => {
                const us = [];
                for await (const resp of rpc.resps) {
                    if (doc == null) {
                        initial_version = resp.initial_version ?? 0;
                        users = resp.users ?? [];
                        doc = resp.initial_text != null ?
                              cm.state.Text.of(resp.initial_text) :
                              this.config.initial;
                        continue;
                    }
                    for (const u of resp.u) {
                        const c = cm.state.ChangeSet.fromJSON(u);
                        us.push({t: resp.t * 1e3, c, i: c.invert(doc),
                                 u: users[resp.i]});
                        doc = c.apply(doc);
                    }
                }
                return us;
            });
        for (const u of updates) {
            const c = u.changes, user = api.auth.name;
            history.push({t: lastLocalChange, c, i: c.invert(doc),
                          u: user, p: true});
            doc = c.apply(doc);
        }
        const wantLen = version + updates.length - initial_version;
        if (history.length !== wantLen) {
            throw new Error(`\
Unexpected editor history length: got ${history.length}, want ${wantLen}`);
        }
        if (!doc.eq(state.doc)) {
            throw new Error(
                `Text derived from history differs from editor content`);
        }
        return {initial_version, history};
    }
}

export function collabStore(config) {
    return [storeConfig.of(config), CollabStore];
}

export async function historyView(view, config) {
    const doc = view.state.doc;
    const store = view.plugin(CollabStore.extension);
    // TODO: Fetch history in the background, with disabled controls
    const {initial_version, history} = await store.history();
    const last_version = initial_version + history.length;
    let version = last_version;
    const panel = viewPanel(view => {
        const dom = elmt`\
<div class="history"><div class="info">\
<label>Version \
<input class="tdoc-version-num" type="number" min="${initial_version}"\
 max="${last_version}" value="${version}"></label>\
<div class="time fill"></div><div class="user"></div>\
</div><div>\
<input class="tdoc-version fill" type="range" min="${initial_version}"\
max="${last_version}" value="${version}">\
</div></div>`;
        on(dom).keydown(e => { cm.view.runScopeHandlers(view, e, 'history'); });
        const time = qs(dom, '.time'), user = qs(dom, '.user');
        const describe = v => {
            if (v === 0) {
                // The initial text is from the same user as the first change.
                time.textContent = "initial content";
                user.textContent = history[0]?.u ?? "";
            } else if (v === initial_version) {
                time.textContent = "first available version";
                user.textContent = "";
            } else {
                const entry = history[version - 1 - initial_version];
                time.textContent = `\
${core.localIsoDateTime(new Date(entry.t))}${entry.p ? ", unsaved" : ""}`;
                user.textContent = entry.u ?? "";
            }
        };
        describe(version);
        const versionSlider = qs(dom, '.tdoc-version');
        const versionNum = qs(dom, '.tdoc-version-num');
        const toVersion = v => {
            if (v instanceof Event) v = +v.target.value;
            if (v < initial_version || v > last_version) return;
            versionNum.value = versionSlider.value = v;
            let changes;
            while (version < v) {
                const c = history[version - initial_version].c;
                changes = changes == null ? c : changes.compose(c);
                ++version;
            }
            while (version > v) {
                --version;
                const c = history[version - initial_version].i;
                changes = changes == null ? c : changes.compose(c);
            }
            if (changes != null) {
                view.dispatch(view.state.update({changes}));
                describe(version);
                const fn = config.onVersion;
                if (fn != null) fn(version, version == last_version);
            }
        };
        const page = Math.floor((last_version - initial_version + 9) / 10);
        on(versionSlider).input(toVersion).change(toVersion).keydown(e => {
            switch (e.key) {
            case 'ArrowUp':
                toVersion(version - 1);
                e.preventDefault();
                break;
            case 'ArrowDown':
                toVersion(version + 1);
                e.preventDefault();
                break;
            case 'PageUp':
                toVersion(Math.max(initial_version, version - page));
                e.preventDefault();
                break;
            case 'PageDown':
                toVersion(Math.min(last_version, version + page));
                e.preventDefault();
                break;
            }
        });
        on(versionNum).input(toVersion).change(toVersion).keydown(e => {
            switch (e.key) {
            case 'PageUp':
                toVersion(Math.max(initial_version, version - page));
                e.preventDefault();
                break;
            case 'PageDown':
                toVersion(Math.min(last_version, version + page));
                e.preventDefault();
                break;
            }
        });
        const cv = core.clamp(config.version ?? version,
                              initial_version, last_version);
        if (cv !== version) queueMicrotask(() => toVersion(cv));
        return {dom, top: true, mount() { versionSlider.focus(); }};
    });
    return create({
        ...config, readOnly: true, doc,
        extensions: [
            ...config.extensions,
            cm.state.Prec.highest(panel),
            cm.view.keymap.of([{key: "Escape", scope: 'editor history',
                                preventDefault: true, run: v => v.destroy()}]),
        ],
    });
}
