const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../static/js/admin-audio.js'), 'utf8');
const turn = () => new Promise((resolve) => setImmediate(resolve));

class Element {
    constructor(fragment = false) {
        this.fragment = fragment;
        this.children = [];
        this.events = {};
        this.hidden = false;
        this.disabled = false;
        this.open = false;
    }
    get childElementCount() { return this.children.length; }
    append(...items) {
        for (const item of items) {
            if (item.fragment) { this.append(...[...item.children]); continue; }
            item.remove();
            item.parent = this;
            this.children.push(item);
        }
    }
    remove() {
        if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1);
        this.parent = null;
    }
    replaceChildren(...items) {
        for (const child of [...this.children]) child.remove();
        this.append(...items);
    }
    addEventListener(name, callback) { (this.events[name] ||= []).push(callback); }
    emit(name) { return Promise.all((this.events[name] || []).map((fn) => fn({ preventDefault() {} }))); }
}

function harness({ saved = new Set(), unknown = new Set() } = {}) {
    const form = new Element(), input = new Element(), start = new Element(), stop = new Element();
    const status = new Element(), summary = new Element();
    const list = new Element(), completed = new Element(), completedList = new Element();
    completed.querySelector = () => summary;
    form.querySelector = (selector) => selector === '[type=file]' ? input : status;
    form.querySelectorAll = () => [start, stop];
    form.elements = { csrf_token: { value: 'csrf' } };
    form.dataset = { check: '/check', upload: '/upload', size: '104857600', limit: '30000' };
    const elements = { 'audio-import': form, 'audio-files': list, 'audio-completed': completed, 'audio-completed-files': completedList };
    const sent = [], network = new Set(), checks = [], errors = [];
    let peak = 0;
    class Data {
        constructor() { this.values = new Map(); }
        append(key, value) { this.values.set(key, value); }
        get(key) { return this.values.get(key); }
    }
    class Request {
        constructor() { this.upload = {}; this.status = 0; }
        open() {}
        send(data) {
            this.data = data;
            sent.push(this);
            network.add(this);
            peak = Math.max(peak, network.size);
        }
        finish(code = 200, serverSaved = false) {
            assert(network.has(this));
            network.delete(this);
            this.status = code;
            if (code === 200 || code === 409 || serverSaved) saved.add(this.data.get('path'));
            this.onloadend();
        }
    }
    vm.runInNewContext(source, {
        document: { getElementById: (id) => elements[id], createElement: () => new Element(), createDocumentFragment: () => new Element(true) },
        window: { addEventListener() {}, dispatchEvent(event) { errors.push(event.detail); } },
        CustomEvent: class { constructor(type, options) { this.detail = options.detail; } },
        FormData: Data, XMLHttpRequest: Request,
        fetch: async (url, options) => {
            const paths = JSON.parse(options.body).paths;
            checks.push(paths);
            return { ok: true, json: async () => ({ files: paths.map((p) => ({
                path: p, book: unknown.has(p) ? '' : 'کتاب', part: unknown.has(p) ? '' : p,
                exists: saved.has(p), error: unknown.has(p) ? 'نامشخص' : '', match_token: 'ticket-' + p,
            })) }) };
        },
    });
    const select = async (paths) => {
        input.files = paths.map((p) => ({ name: p.split('/').pop(), webkitRelativePath: p, size: 100 }));
        await input.emit('change');
    };
    async function drain() {
        for (let i = 0; i < 100; i++) {
            await turn();
            if (!network.size) return;
            for (const request of [...network]) request.finish();
        }
        throw new Error('Queue did not drain');
    }
    return { select, submit: () => form.emit('submit'), stop: () => stop.emit('click'), drain,
        network, sent, checks, errors, list, completed, completedList, summary, start, input, status,
        peak: () => peak };
}
const paths = (n) => Array.from({ length: n }, (_, i) => `Blinks/Book/${i}.m4a`);

test('historical recordings are collapsed, hidden from pending and never sent again', async () => {
    const all = paths(4), saved = new Set([all[0]]);
    const h = harness({ saved, unknown: new Set([all[3]]) });
    await h.select(all);
    assert.equal(h.list.childElementCount, 2);
    assert.equal(h.completed.hidden, false);
    assert.equal(h.completed.open, false);
    assert.equal(h.completedList.childElementCount, 0);
    h.completed.open = true;
    await h.completed.emit('toggle');
    assert.equal(h.completedList.childElementCount, 1);
    const run = h.submit();
    await turn();
    assert.equal(h.sent.length, 2);
    [...h.network][0].finish();
    await turn();
    assert.equal(h.list.childElementCount, 1);
    assert.equal(h.completedList.childElementCount, 2);
    await h.drain(); await run;
    assert.equal(h.list.hidden, true);
    assert.equal(h.completedList.childElementCount, 3);
    await h.submit();
    assert.equal(h.sent.length, 2);
    const reload = harness({ saved });
    await reload.select(all.slice(0, 3));
    assert.equal(reload.list.childElementCount, 0);
    assert.equal(reload.start.disabled, true);
    await reload.submit();
    assert.equal(reload.sent.length, 0);
});

test('five slots are filled concurrently and replenished without exceeding five', async () => {
    const h = harness();
    await h.select(paths(12));
    const run = h.submit();
    await turn();
    assert.equal(h.network.size, 5);
    [...h.network][0].finish();
    await turn();
    assert.equal(h.network.size, 5);
    assert.equal(h.sent.length, 6);
    await h.drain(); await run;
    assert.equal(h.sent.length, 12);
    assert.equal(h.peak(), 5);
    assert.equal(new Set(h.sent.map((r) => r.data.get('path'))).size, 12);
    for (const request of h.sent) {
        assert.equal(request.data.get('file').webkitRelativePath, request.data.get('path'));
        assert.equal(request.data.get('replace'), undefined);
    }
});

test('stop drains current uploads and resume rechecks the remaining destinations', async () => {
    const saved = new Set(), all = paths(12), h = harness({ saved });
    await h.select(all);
    const run = h.submit(); await turn();
    await h.stop();
    assert.equal(h.network.size, 5);
    for (const request of [...h.network]) request.finish();
    await run;
    assert.equal(h.sent.length, 5);
    assert.equal(h.input.disabled, false);
    saved.add(all[8]); // Another page uploads a file while this queue is stopped.
    const resumed = h.submit(); await turn();
    await h.drain(); await resumed;
    assert.equal(h.sent.length, 11);
    assert(!h.sent.some((r) => r.data.get('path') === all[8]));
    assert.equal(h.peak(), 5);
});

test('a saved upload with a lost response is found on resume and not resent', async () => {
    const h = harness();
    await h.select(paths(8));
    const run = h.submit(); await turn();
    const lost = [...h.network][0];
    lost.finish(0, true);
    await turn();
    for (const request of [...h.network]) request.finish();
    await run;
    assert.equal(h.sent.length, 5);
    const resumed = h.submit(); await turn();
    await h.drain(); await resumed;
    assert.equal(h.sent.length, 8);
    assert.equal(h.sent.filter((r) => r.data.get('path') === lost.data.get('path')).length, 1);
});

test('a concurrent 409 is completed and failed uploads can be retried', async () => {
    const h = harness();
    await h.select(paths(2));
    const run = h.submit(); await turn();
    const [existing, failed] = [...h.network];
    existing.finish(409);
    failed.finish(500);
    await run;
    assert.equal(h.list.childElementCount, 1);
    assert.equal(h.start.disabled, false);
    const retry = h.submit(); await turn();
    assert.equal(h.network.size, 1);
    assert.equal([...h.network][0].data.get('path'), failed.data.get('path'));
    await h.drain(); await retry;
    assert.equal(h.list.hidden, true);
});

test('a storage failure is reported and the remaining files continue with five slots', async () => {
    const h = harness();
    await h.select(paths(9));
    const run = h.submit(); await turn();
    const request = [...h.network][0];
    request.response = { diagnostic: { id: 'trace-123', stage: 'upload_write' } };
    request.finish(503);
    await turn();
    assert.equal(h.network.size, 5);
    await h.drain(); await run;
    assert.equal(h.sent.length, 9);
    assert.equal(h.peak(), 5);
    assert.equal(h.errors.length, 1);
    assert.equal(h.errors[0].http_status, 503);
    assert.equal(h.errors[0].diagnostic.id, 'trace-123');
    assert.equal(h.errors[0].transport, 'http');
    assert.equal(h.start.disabled, false);
});

test('five HTTP 500 failures do not block the next five uploads or retry themselves', async () => {
    const h = harness();
    await h.select(paths(10));
    const run = h.submit(); await turn();
    assert.equal(h.network.size, 5);
    for (const request of [...h.network]) request.finish(500);
    await turn();
    assert.equal(h.sent.length, 10);
    assert.equal(h.network.size, 5);
    await h.drain(); await run;
    assert.equal(h.sent.length, 10);
    assert.equal(h.peak(), 5);
    assert.equal(h.errors.length, 5);
    assert.equal(h.list.childElementCount, 5);
    assert.equal(h.start.disabled, false);
    assert.equal(new Set(h.sent.map((r) => r.data.get('path'))).size, 10);
});
