// Copyright 2024 Remy Blank <remy@c-space.org>
// SPDX-License-Identifier: MIT

import * as core from './core.js';
import * as exec from './exec.js';
const {elmt, on, qs} = core;

let promiser;

class Database {
    static async config() {
        return (await promiser('config-get', {})).result;
    }

    static async open(filename) {
        let {dbId} = await promiser('open', {filename});
        return new Database(dbId);
    }

    constructor(dbId) {
        this.dbId = dbId;
    }

    async close() {
        if (this.dbId) {
            await promiser('close', {dbId: this.dbId, unlink: true});
            delete this.dbId;
        }
    }

    async exec(sql, on_result) {
        if (!sql) sql = ' ';  // Avoid exception on empty statements
        await promiser('exec', {dbId: this.dbId, sql, callback: on_result});
    }
}

class SqlRunner extends exec.Runner {
    static name = 'sql';
    static highlight = 'sqlite';

    static async init(config) {
        if (config._envs === undefined) return;

        // Web worker URLs must satisfy the same-origin policy, and the default
        // config creates a worker from sqlite3-worker1.mjs, which may be served
        // from a different origin. So we start the worker on a data: URL that
        // imports the worker module.
        const {sqlite3Worker1Promiser: sqlite3_init} = await import(
            `${tdoc.versions.sqlite}/dist/index.mjs`);
        promiser = await sqlite3_init({
            worker: () => {
                const url = import.meta.resolve(
                    `${tdoc.versions.sqlite}/dist/sqlite3-worker1.mjs`);
                const mod = `import ${JSON.stringify(url)};`;
                return new Worker(core.dataUrl('application/javascript', mod),
                                  {type: 'module'});
            },
            // debug: console.debug,
        });
        const cfg = await Database.config();
        console.info(`[t-doc] SQLite ${cfg.version.libVersion}`);
    }

    constructor(node) {
        super(node);
        if (this.when.includes('click')) {
            this.runCtrl = this.addControl(0, this.runControl());
            this.runCtrl.disabled = true;
        }
    }

    get safe() { return true; }

    onReady() {
        if (this.runCtrl) this.runCtrl.disabled = false;
    }

    preRun(run_id) {
        if (this.runCtrl) this.runCtrl.disabled = true;
    }

    postRun(run_id) {
        if (this.runCtrl) this.runCtrl.disabled = false;
    }

    async run(run_id) {
        let db;
        try {
            this.replaceOutputs();
            db = await Database.open('file:db?mode=memory');
            await db.exec(`\
pragma journal_mode = memory;
pragma foreign_keys = on;
pragma synchronous = normal;
pragma cache_size = -2000;
pragma temp_store = memory;
`);
            let output, tbody;
            for (const {code} of this.codeBlocks()) {
                await db.exec(code, res => {
                    if (res.columnNames.length === 0) return;
                    if (!output) {
                        output = this.outputTable(res.columnNames);
                        tbody = qs(output, 'tbody');
                        this.appendOutputs(output);
                    }
                    if (res.row) {
                        tbody.appendChild(this.resultRow(res.row));
                    } else {
                        if (tbody.children.length === 0) {
                            tbody.appendChild(
                                this.noResultsRow(res.columnNames));
                        }
                        output = undefined;
                        tbody = undefined;
                    }
                });
            }
        } catch (e) {
            if (e.dbId !== db.dbId) throw e;
            throw new exec.UserError(
                /^(SQLITE_[A-Z0-9_]+: sqlite3 result code \d+: )?(.*)$/
                    .exec(e.result.message)[2]);
        } finally {
            if (db) await db.close();
        }
    }

    outputTable(columns) {
        const output = elmt`\
<div class="tdoc-exec-output"><div class="pst-scrollable-table-container">\
<table class="table"><thead><tr></tr></thead><tbody></tbody></table>\
</div></div>`;
        const container = qs(output, '.pst-scrollable-table-container');
        this.setOutputStyle(container);
        const tr = qs(output, 'tr');
        for (const col of columns) {
            tr.appendChild(elmt`<th class="text-center">${col}</th>`);
        }
        this.addOutputRemove(output, container);
        return output;
    }

    resultRow(row) {
        const tr = elmt`<tr></tr>`;
        for (const val of row) {
            tr.appendChild(elmt`<td class="text-center"></td>`)
                .appendChild(val === null ? elmt`<code>NULL</code>`
                                          : core.text(val));
        }
        return tr;
    }

    noResultsRow(columns) {
        return elmt`\
<tr class="tdoc-no-results">\
<td colspan="${columns.length}">No results</td>\
</tr>`;
    }
}

exec.Runner.register(SqlRunner);
