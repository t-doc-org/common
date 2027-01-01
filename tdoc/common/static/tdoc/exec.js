// Copyright 2024 Remy Blank <remy@c-space.org>
// SPDX-License-Identifier: MIT

import * as api from './api.js';
import * as cm from './codemirror.js';
import * as core from './core.js';
import * as editor from './editor.js';
const {elmt, on, qs, qsa} = core;

// An error that is caused by the user, and that doesn't need to be logged.
export class UserError extends Error {
    toString() { return this.message; }
}

// Walk an {exec} :after: graph and yield nodes in depth-first order. Then walk
// the :after: graph of :then: references. Remove duplicates.
function* walkNodes(node, seen) {
    const isRoot = !seen;
    if (!seen) seen = new Set();
    if (seen.has(node)) return;
    seen.add(node);
    const after = node.runner.after;
    for (const name of after ? after.split(/\s+/) : []) {
        const n = nodeByName(node.runner.constructor.name, name);
        if (!n) {
            console.error(`:after: node not found: ${name}`);
            continue;
        }
        yield* walkNodes(n, seen);
    }
    yield node;
    if (!isRoot) return;
    const then_ = node.runner.then;
    for (const name of then_ ? then_.split(/\s+/) : []) {
        const n = nodeByName(node.runner.constructor.name, name);
        if (!n) {
            console.error(`:then: node not found: ${name}`);
            continue;
        }
        yield* walkNodes(n, seen);
    }
}

// Return the {exec} node with the given runner and name.
function nodeByName(runner, name) {
    return qs(document, `\
tdoc-exec[runner="${CSS.escape(runner)}"][name="${CSS.escape(name)}"]`)
}

// Move the content of .lineno nodes to the data-n attribute. It is added back
// in CSS, but won't appear in text content.
function fixLineNos(node) {
    for (const ln of qsa(node, '.linenos')) {
        ln.dataset.n = ln.textContent;
        ln.replaceChildren();
    }
}

const runners = core.asyncProps({}, {name: 'exec.runners'});

export class ExecElement extends core.TdocElement {
    async onInit() {
        try {
            const cls = await runners[this.getAttribute('runner')];
            const runner = this.runner = new cls(this);
            await runner.init();
            await this._ready();

            // Execute immediately if requested.
            if (runner.when.includes('load')) runner.doRun(true);  // BG
        } catch (e) {
            console.error(e);
            await core.showAlert(e);
        }
    }
}

customElements.define('tdoc-exec', ExecElement);

// A base class for {exec} block handlers.
export class Runner extends EventTarget {
    static next_run_id = 0;
    static readOnly = new cm.state.Compartment();

    // Register a runner class.
    static register(cls) {
        cls.ready = cls.init(tdoc.exec?.[cls.name] ?? {});  // Background
        runners[cls.name] = cls;
    }

    // Initialize the runner class.
    static async init(config) {}

    constructor(node) {
        super();
        this.node = node;
        fixLineNos(node);
        this.pre = qs(this.node, 'pre');
        this.controls = this.node.appendChild(
            elmt`<div class="tdoc-exec-controls"></div>`);
        this.view = this.addEditor();
    }

    async init() {
        await this.constructor.ready;
        // Wait for dependencies to be ready.
        await core.domLoaded;
        let safe = true;
        for (const node of walkNodes(this.node)) {
            safe = safe && node.runner.safe;
            if (node !== this.node) await node.ready;
        }
        // Set the recursive safe status.
        if (!safe) this.node.classList.add('unsafe');
        // Wait for the editor text to be loaded from the store (if any).
        await this.textReady;
        this.onReady();
    }

    // Add an element to the controls bar.
    addControl(order, el) {
        el.tdocOrder = order;
        for (const c of this.controls.children) {
            if (c.tdocOrder > order) {
                c.before(el);
                return el;
            }
        }
        this.controls.appendChild(el);
        return el;
    }

    // Add a menu item to the menu.
    menuItem(group, order, label, {cls, title, icon}, onClick) {
        if (this.menu == null) {
            const menuCtrl = this.addControl(300, elmt`
<div class="dropstart">\
<button class="tdoc fa-bars" title="Menu"\
 data-bs-toggle="dropdown" data-bs-offset="-7,4"></button>\
<ul class="dropdown-menu"></ul>\
</div>`);
            this.menu = qs(menuCtrl, 'ul');
            on(menuCtrl)['show.bs.dropdown'](e => {
                this.dispatchEvent(new CustomEvent('menuShow'));
            });
        }
        order += group * 1000;
        const li = elmt`\
<li><a class="dropdown-item${cls ? ` ${cls}` : ''}">\
<span class="btn__icon-container tdoc${icon ? ` fa-${icon}` : ''}"></span>\
<span class="btn__text-container"></span>\
</a></li>`;
        li.tdocOrder = order;
        if (typeof label === 'string') label = core.text(label);
        const a = qs(li, 'a');
        if (title != null) a.title = title;
        qs(a, '.btn__text-container').appendChild(label);
        on(a).click(onClick);
        for (const c of this.menu.children) {
            if (order < c.tdocOrder) {
                c.before(li);
                const cg = Math.floor(c.tdocOrder / 1000);
                if (group != cg && qs(c, '.dropdown-divider') == null) {
                    c.before(this.menuSeparator(cg));
                }
                return li.firstChild;
            }
        }
        const lc = this.menu.lastChild;
        if (lc != null) {
            const lcg = Math.floor(lc.tdocOrder / 1000);
            if (group != lcg && qs(lc, '.dropdown-divider') == null) {
                this.menu.appendChild(this.menuSeparator(group));
            }
        }
        this.menu.appendChild(li);
        return li.firstChild;
    }

    menuSeparator(group) {
        const hr = elmt`<li><hr class="dropdown-divider"></li>`;
        hr.tdocOrder = group * 1000;
        return hr;
    }

    menuToggle(item, cls, enable) {
        if (item == null) return;
        item.classList.toggle(cls, enable);
    }

    attr(name) { return this.node.getAttribute(name); }

    // Attribute accessors.
    get after() { return this.attr('after'); }
    get consoleStyle() { return this.attr('console-style'); }
    get editor() { return this.attr('editor'); }

    get editorConfig() {
        const e = this.attr('editor-config');
        return e != null ? JSON.parse(e) : {};
    }

    get env() { return this.attr('env'); }
    get linenos() { return this.attr('linenos'); }
    get outputStyle() { return this.attr('output-style'); }
    get then() { return this.attr('then'); }

    get when() {
        const v = this.attr('when');
        return v ? v.split(' ') : [];
    }

    // The configuration for the runner.
    get config() { return tdoc.exec?.[this.constructor.name] ?? {}; }

    // True iff the {exec} block has a (non read-only) editor.
    get editable() { return this.editor != null; }

    baseEditorConfig() {
        const config = {
            extensions: [],
            lineNos: this.linenos != null,
            style: this.pre.getAttribute('style'),
            language: this.constructor.highlight,
            parent: qs(this.node, 'div.highlight'),
        };
        if (this.when.includes('click')) {
            config.extensions.push(cm.view.keymap.of([
                {key: "Shift-Enter", run: () => this.doRun() || true },
            ]));
        }
        return config;
    }

    // Add an editor to the {exec} block.
    addEditor() {
        this.origText = cm.state.Text.of(
            this.pre.textContent.trimEnd().split(/\r\n?|\n/));
        const config = {
            ...this.baseEditorConfig(),
            readOnly: !this.editable,
            doc: this.origText,
        };

        // Set up the editor store.
        if (this.editor) {
            this.editorStatus = this.addControl(400, elmt`<i></i>`);
            const cfg = {
                id: this.editor, initial: this.origText,
                onStatus: (status, msg) => {
                    this.editorStatus.className =
                        `tfa tdoc-editor-status ${status}`;
                    this.editorStatus.setAttribute('title', msg);
                },
            };
            this.textReady = new Promise(r => { cfg.onReady = r; });
            const ec = this.editorConfig, store = ec.store ?? 'local';
            const localFallback = ec.localFallback ?? true;
            if (store === 'cloud' && api.auth.loggedIn) {
                config.extensions.push(
                    editor.collabStore(cfg),
                    cm.view.keymap.of([{
                        key: "Ctrl-Shift-h", preventDefault: true,
                        run: v => this.showHistoryView(),
                    }]));
                const eh = this.menuItem(
                    2, 0, "Editor history",
                    {icon: 'clock-rotate-left', title: "Ctrl+Shift+H"},
                    () => this.showHistoryView());
                on(this).menuShow(e => {
                    this.menuToggle(eh, 'active', this.curViewIs('history'));
                });
                if (api.auth.impersonated) {
                    this.locked = true;
                    config.extensions.push(
                        this.constructor.readOnly.of(editor.readOnly));
                    const mi = this.menuItem(
                        2, 0, "Edit", {icon: 'pen'}, () => {
                            this.locked = !this.locked;
                            this.view.dispatch({
                                effects: this.constructor.readOnly.reconfigure(
                                    this.locked ? editor.readOnly : []),
                            });
                        });
                    on(this).menuShow(e => {
                        this.menuToggle(mi, 'active', !this.locked);
                    })
                } else if (localFallback) {
                    const lec = this.menuItem(
                        2, 0, "Local editor content",
                        {icon: 'floppy-disk', cls: 'tfar'},
                        () => this.showLocalView());
                    on(this).menuShow(e => {
                        const active = this.curViewIs('local');
                        this.menuToggle(lec, 'active', active);
                        this.menuToggle(
                            lec, 'hidden',
                            !active && editor.localStoreText(cfg.id) == null);
                    });
                }
            } else if (store === 'cloud' && !localFallback) {
                delete this.textReady;
                config.readOnly = true;
                config.extensions.push(
                    cm.state.Prec.lowest(cm.view.showPanel.of(view => ({
                        dom: elmt`\
<div class="message text-end">Log in to enable editing.</div>`,
                    }))));
            } else {
                config.extensions.push(editor.localStore(cfg));
            }
            if (!config.readOnly && !this.origText.eq(cm.state.Text.empty)) {
                const re = this.menuItem(
                    2, 0, "Reset editor", {icon: 'trash'},
                    () => {
                        if (confirm(`\
Are you sure you want to reset the editor to its initial content?

You can undo the reset as long as the page hasn't been reloaded.`)) {
                            this.setEditorText(this.origText);
                        }
                    });
                on(this).menuShow(e => {
                    this.menuToggle(re, 'hidden', !!this.locked);
                    this.menuToggle(re, 'disabled',
                                    this.view.state.doc.eq(this.origText));
                });
            }
        }

        // Create the editor.
        config.extensions.push(...this.editorExtensions);
        return editor.create(config);
    }

    get editorExtensions() { return []; }

    // Dispatch a transaction that updates the editor state.
    updateEditorState(fn) {
        const state = this.view.state;
        let specs = fn(state);
        if (!Array.isArray(specs)) specs = [specs];
        this.view.dispatch(state.update(...specs));
    }

    // Replace the text of the editor, attaching the given annotations to the
    // transaction.
    setEditorText(text, annotations) {
        this.updateEditorState(state => {
            return {changes: {from: 0, to: state.doc.length, insert: text},
                    annotations};
        });
    }

    get curView() {
        return cm.view.EditorView.findFromDOM(
            qs(this.node, 'div.highlight > div.cm-editor:last-child'));
    }

    curViewIs(name) { return this.curView.dom.dataset.aux === name; }

    auxEditorConfig(name) {
        const config = this.baseEditorConfig();
        config.extensions.push(
            cm.view.EditorView.editorAttributes.of({'data-aux': name}),
            editor.onDestroy(() => {
                queueMicrotask(() => { this.view.focus(); });
            }),
        );
        return config;
    }

    destroyAuxView(name) {
        const v = this.curView;
        const res = v.dom.dataset.aux === name;
        if (v !== this.view) v.destroy();
        return res;
    }

    async showHistoryView() {
        if (this.destroyAuxView('history')) return;
        const config = {
            ...this.auxEditorConfig('history'),
            version: this.historyVersion,
            onVersion: (v, last) => {
                if (last) {
                    delete this.historyVersion;
                } else {
                    this.historyVersion = v;
                }
            },
        };
        await editor.historyView(this.view, config);
    }

    showLocalView() {
        if (this.destroyAuxView('local')) return;
        const config = this.auxEditorConfig('local');
        editor.localView(this.editor, config).focus();
    }

    // Create a "Run" control.
    runControl() {
        const ctrl = elmt`\
<button class="fa-play tdoc-run" title="Run (Shift+Enter)"></button>`;
        on(ctrl).click(() => this.doRun());
        return ctrl;
    }

    // Return true iff a run control is available to the user.
    hasRunControl() {
        const el = qs(this.node, '.tdoc-run');
        // Check visibility of the parent, as the run control itself may be
        // temporarily hidden (e.g. replaced by the stop control).
        return el && core.isVisible(el.parentNode);
    }

    // Create a "Stop" control.
    stopControl() {
        const ctrl =
            elmt`<button class="fa-stop tdoc-stop" title="Stop"></button>`;
        on(ctrl).click(() => this.doStop());
        return ctrl;
    }

    // True iff executing is safe.
    get safe() {
        return !api.auth.impersonated || !this.editor
               || this.editorConfig.store !== 'cloud';
    }

    // Called after init() terminates.
    onReady() {}

    // Called just before run().
    preRun() {}

    // Called just after run().
    postRun() {}

    // Return the text content of the editor.
    get text() { return this.curView.state.doc.toString(); }

    // Yield the code from the nodes in the :after: and :then: chain of the
    // {exec} block.
    *codeBlocks() {
        for (const node of walkNodes(this.node)) {
            yield {code: node.runner.text, node};
        }
    }

    // Run the code in the {exec} block.
    async run(run_id) { throw new Error("not implemented"); }

    // Stop the running code.
    async stop(run_id) {}

    // Run the code in the {exec} block.
    async doRun(load = false) {
        await this.node.ready;
        if (load && this.node.classList.contains('unsafe')) return;
        while (this.running) await this.doStop();
        const {promise, resolve} = Promise.withResolvers();
        this.running = promise;
        const run_id = this.run_id = Runner.next_run_id;
        Runner.next_run_id = core.nextInt(run_id);
        try {
            this.preRun(run_id);
            try {
                await this.run(run_id);
            } finally {
                this.postRun(run_id);
            }
        } catch (e) {
            if (!(e instanceof UserError)) console.error(e);
            this.appendErrorOutput().appendChild(core.text(` ${e.toString()}`));
        } finally {
            delete this.run_id;
            resolve();
            delete this.running;
        }
    }

    // Stop the code in the {exec} block if it is running.
    async doStop() {
        if (!this.running) return;
        try {
            await this.stop(this.run_id);
        } catch (e) {
            console.error(e);
        } finally {
            if (this.running) await this.running;
        }
    }

    // Return the block wrapper if there is one, or the node itself if not.
    get wrapper() {
        const parent = this.node.parentNode;
        return parent.classList.contains('literal-block-wrapper') ? parent
                                                                  : this.node;
    }

    // Append output nodes associated with the {exec} block.
    appendOutputs(...outputs) {
        let prev = this.wrapper;
        for (;;) {
            const next = prev.nextElementSibling;
            if (!next || !next.classList.contains('tdoc-exec-output')) break;
            prev = next;
        }
        prev.after(...outputs);
    }

    // Replace the output nodes associated with the {exec} block.
    replaceOutputs(...outputs) {
        let prev = this.wrapper, i = 0;
        for (;; ++i) {
            const next = prev.nextElementSibling;
            if (!next || !next.classList.contains('tdoc-exec-output')) break;
            if (i < outputs.length) {
                prev = outputs[i];
                next.replaceWith(prev);
            } else {
                next.remove();
            }
        }
        prev.after(...outputs.slice(i));
    }

    // Append an error output node associated with the {exec} block.
    appendErrorOutput() {
        const output = elmt`\
<div class="tdoc-exec-output tdoc-error"><b>Error:</b></div>`;
        this.addOutputRemove(output);
        this.appendOutputs(output);
        return output;
    }

    setOutputStyle(el) {
        const style = this.outputStyle;
        if (style) el.setAttribute('style', style);
    }

    sectionedOutput() { return new SectionedOutput(this); }

    // Add a "Remove" control to allow the user to remove generated output.
    addOutputRemove(output, parent = output) {
        if (this.hasRunControl()) {
            on(parent.appendChild(elmt`\
<button class="fa-xmark tdoc-remove" title="Remove"></button>`))
                .click(() => output.remove());
        }
    }
}

class SectionedOutput {
    constructor(runner) { this.runner = runner; }

    remove() {
        if (this.output) this.output.remove();
    }

    render(name, el) {
        el.tdocName = name;
        if (!this.output?.parentNode) {
            this.output =
                elmt`<div class="tdoc-exec-output tdoc-sectioned"></div>`;
            this.runner.appendOutputs(this.output);
        }
        for (const c of this.output.children) {
            if (c.tdocName > name) {
                c.before(el);
                return el;
            }
            if (c.tdocName === name) {
                c.replaceWith(el);
                return el;
            }
        }
        this.output.appendChild(el);
        return el;
    }

    consoleOut(name) { return new ConsoleOut(this, name); }

    input(name, prompt) {
        const div = this.render(name, elmt`<div class="tdoc-input"></div>`);
        if (prompt) {
            div.appendChild(elmt`<div class="prompt">${prompt}</div>`);
        }
        return div;
    }

    lineInput(name, prompt, onSend) {
        const div = this.input(name, prompt);
        const input = div.appendChild(elmt`\
<input type="text" class="input" autocapitalize="off" autocomplete="off"\
 autocorrect="off" spellcheck="false">`);
        const btn = div.appendChild(elmt`\
<button class="tdoc-send" title="Send input (Enter)">Send</button>`);
        on(btn).click(() => onSend(input));
        on(input).keydown(e => {
            if (e.key === 'Enter' && !e.altKey && !e.ctrlKey && !e.metaKey) {
                e.preventDefault();
                btn.click();
            }
        });
        return {div, input};
    }

    multilineInput(name, prompt, onSend) {
        const div = this.input(name, prompt);
        const input = qs(div.appendChild(elmt`\
<div class="input tdoc-autosize">\
<textarea rows="1" autocapitalize="off" autocomplete="off"\
 autocorrect="off" spellcheck="false"\
 oninput="this.parentNode.dataset.text = this.value"></textarea>\
</div>`), 'textarea');
        const btn = div.appendChild(elmt`\
<button class="tdoc-send" title="Send input (Shift+Enter)">Send</button>`);
        on(btn).click(() => onSend(input));
        on(input).keydown(e => {
            if (e.key === 'Enter' && e.shiftKey && !e.altKey &&
                    !e.ctrlKey && !e.metaKey) {
                e.preventDefault();
                btn.click();
            }
        });
        return {div, input};
    }
}

const form_feed = '\x0c';

class ConsoleOut {
    constructor(output, name) {
        this.output = output;
        this.name = name;
        this.decoders = new Map();
    }

    clear() {
        if (!this.out) return;
        this.out.remove();
        delete this.out;
        this.decoders.clear();
    }

    write(stream, data, done) {
        // Convert to string if necessary.
        if (typeof data !== 'string') {
            let dec = this.decoders.get(stream);
            if (!dec) {
                dec = new TextDecoder();
                this.decoders.set(stream, dec);
            }
            data = dec.decode(data, {stream: !done});
        }

        // Handle form feed characters by clearing the output.
        const i = data.lastIndexOf(form_feed);
        if (i >= 0) {
            data = data.slice(i + 1);
            if (this.out) {
                if (data.length > 0) {
                    qs(this.out, 'pre').replaceChildren();
                } else {
                    this.out.remove();
                    delete this.out;
                }
            }
        }

        // Create the output node if necessary.
        if (data.length === 0) return;
        if (!this.out?.isConnected) {
            const div = this.out = this.output.render(
                this.name,
                elmt`<div class="tdoc-console highlight"><pre></pre></div>`);
            this.output.runner.addOutputRemove(div);
            const style = this.output.runner.consoleStyle;
            if (style) qs(div, 'pre').setAttribute('style', style);
        }
        const out = qs(this.out, 'pre');

        // Append the text and scroll if at the bottom.
        let node = core.text(data);
        if (stream) {
            const el = elmt`<span class="${stream}"></span>`;
            el.appendChild(node);
            node = el;
        }
        const atBottom = Math.abs(
            out.scrollHeight - out.scrollTop - out.clientHeight) <= 1;
        out.appendChild(node);
        if (atBottom) out.scrollTo(out.scrollLeft, out.scrollHeight);
    }
}
