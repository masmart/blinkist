// Completed destinations stay out of the queue; at most five uploads run at once.
(() => {
    'use strict';
    const form = document.getElementById('audio-import');
    const list = document.getElementById('audio-files');
    const completed = document.getElementById('audio-completed');
    const completedList = document.getElementById('audio-completed-files');
    const completedTitle = completed.querySelector('summary');
    const input = form.querySelector('[type=file]');
    const [start, stop] = form.querySelectorAll('button');
    const status = form.querySelector('[role=status]');
    const token = form.elements.csrf_token.value;
    const fa = (number) => number.toLocaleString('fa-IR');
    const size = Number(form.dataset.size);
    const active = new Set();
    const concurrency = 5;
    let rows = [], running = false, stopping = false, latest = 0;
    let completedCount = 0, finished = 0, total = 0;
    const waiting = () => rows.filter((row) => !row.done && !row.exists && !row.error);
    const matched = (row) => !row.error && row.book && row.part;

    function show(row) {
        if (!row.note) return;
        row.note.textContent = row.done || row.exists ? 'تکمیل شده ✓'
            : row.error || row.uploadError || (row.percent !== undefined ? `${fa(row.percent)}٪` : 'آماده');
        row.note.className = row.error || row.uploadError ? 'text-red-800' : 'text-mid-grey';
    }
    function draw(row) {
        if (row.element) { show(row); return row.element; }
        const item = document.createElement('li');
        const names = document.createElement('div');
        const place = document.createElement('strong');
        const path = document.createElement('div');
        row.note = document.createElement('span');
        item.className = 'flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-6 py-3';
        names.className = 'min-w-0';
        place.textContent = [row.book, row.part].filter(Boolean).join('، ');
        path.dir = 'ltr';
        path.className = 'break-all text-right text-xs text-mid-grey';
        path.textContent = row.path;
        names.append(place, path);
        item.append(names, row.note);
        row.element = item;
        show(row);
        return item;
    }
    function updateLists() {
        list.hidden = !list.childElementCount;
        completed.hidden = completedCount === 0;
        completedTitle.textContent = `تکمیل‌شده‌ها (${fa(completedCount)})`;
    }
    function renderCompleted() {
        completedList.replaceChildren();
        if (!completed.open) return;
        const fragment = document.createDocumentFragment();
        rows.filter((row) => row.done || row.exists).forEach((row) => fragment.append(draw(row)));
        completedList.append(fragment);
    }
    function renderRows() {
        const fragment = document.createDocumentFragment();
        completedCount = 0;
        rows.forEach((row) => {
            if (row.done || row.exists) completedCount += 1;
            else fragment.append(draw(row));
        });
        list.replaceChildren(fragment);
        renderCompleted();
        updateLists();
    }
    function complete(row) {
        if (row.done || row.exists) return;
        row.done = row.exists = true;
        row.uploadError = '';
        completedCount += 1;
        if (row.element) row.element.remove();
        if (completed.open) completedList.append(draw(row));
        updateLists();
    }
    function controls() {
        input.disabled = running;
        start.disabled = running || !waiting().length;
        stop.hidden = !running;
        stop.disabled = stopping;
    }
    function progress() {
        status.textContent = stopping ? 'در حال توقف؛ فایل‌های در حال ارسال تکمیل می‌شوند.'
            : `${fa(finished)} از ${fa(total)} فایل تکمیل شد؛ ${fa(active.size)} فایل در حال آپلود است. این صفحه را نبندید.`;
    }
    async function check(paths) {
        const response = await fetch(form.dataset.check, {
            method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token }, body: JSON.stringify({ paths }),
        });
        const answer = await response.json().catch(() => null);
        if (!response.ok || !answer || !Array.isArray(answer.files) || answer.files.length !== paths.length) {
            throw new Error((answer && answer.message) || 'بررسی انجام نشد. دوباره امتحان کنید.');
        }
        return answer.files;
    }
    async function choose() {
        if (running) return;
        const mine = ++latest;
        rows = [];
        completed.open = false;
        renderRows();
        controls();
        const files = [...input.files].filter((file) => {
            const path = file.webkitRelativePath || file.name;
            return !path.split('/').some((part) => part.startsWith('.')) && /\.(m4a|mp3|wav)$/i.test(file.name);
        });
        if (!files.length) { status.textContent = input.files.length ? 'در این پوشه فایل صوتی M4A، MP3 یا WAV پیدا نشد.' : ''; return; }
        if (files.length > Number(form.dataset.limit)) {
            status.textContent = `این پوشه ${fa(files.length)} فایل دارد. هر بار تا ${fa(Number(form.dataset.limit))} فایل انتخاب کنید.`;
            return;
        }
        status.textContent = 'در حال بررسی نام‌ها و صوت‌های قبلی…';
        try {
            const answer = await check(files.map((file) => file.webkitRelativePath || file.name));
            if (mine !== latest) return;
            rows = answer.map((row, place) => ({ ...row, file: files[place], done: Boolean(row.exists) })).filter(matched);
            rows.forEach((row) => {
                if (!row.done && row.file.size > size - 4096) row.error = `بزرگ‌تر از ${fa(Math.floor(size / 1048576))} مگابایت است.`;
            });
            rows.sort((one, two) => one.path.localeCompare(two.path, 'fa', { numeric: true }));
            renderRows();
            controls();
            status.textContent = `${fa(waiting().length)} فایل آمادهٔ آپلود است؛ ${fa(completedCount)} فایل از قبل تکمیل شده و دوباره ارسال نمی‌شود.`;
        } catch (error) {
            if (mine === latest) status.textContent = error.message || 'ارتباط قطع شد. دوباره پوشه را انتخاب کنید.';
        }
    }
    function send(row) {
        return new Promise((resolve) => {
            const data = new FormData();
            const request = new XMLHttpRequest();
            data.append('csrf_token', token);
            data.append('path', row.path);
            if (row.match_token) data.append('match_token', row.match_token);
            data.append('file', row.file);
            request.open('POST', form.dataset.upload);
            request.responseType = 'json';
            request.timeout = 180000;
            const started = Date.now();
            let transport = null;
            request.onerror = () => { transport = 'network'; };
            request.ontimeout = () => { transport = 'timeout'; };
            request.onabort = () => { transport = 'aborted'; };
            row.uploadError = '';
            row.percent = 0;
            request.upload.onprogress = (event) => {
                if (event.lengthComputable && event.total) row.percent = Math.floor(100 * event.loaded / event.total);
                show(row);
            };
            let settled = false;
            const finish = () => {
                if (settled) return;
                settled = true;
                active.delete(request);
                delete row.percent;
                // A 409 means another import already filled this destination.
                if (request.status === 200 || request.status === 409) complete(row);
                else {
                    row.uploadError = (request.response && request.response.message) || `آپلود نشد (HTTP ${request.status || 'بدون پاسخ'})؛ دوباره امتحان کنید.`;
                    if (window.dispatchEvent && (!request.status || request.status >= 500)) {
                        window.dispatchEvent(new CustomEvent('storage-upload-error', { detail: {
                            time: new Date().toISOString(), path: row.path, http_status: request.status,
                            elapsed_ms: Date.now() - started, bytes: row.file.size,
                            transport: transport || (request.status ? 'http' : 'no_response'),
                            diagnostic: request.response && request.response.diagnostic || null,
                        } }));
                    }
                }
                show(row);
                resolve(request.status);
            };
            request.onloadend = finish;
            active.add(request);
            show(row);
            progress();
            try { request.send(data); } catch (error) { finish(); }
        });
    }
    input.addEventListener('change', choose);
    completed.addEventListener('toggle', renderCompleted);
    stop.addEventListener('click', () => {
        if (!running) return;
        stopping = true;
        controls();
        progress();
    });
    window.addEventListener('beforeunload', (event) => { if (running) event.preventDefault(); });
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (running || !waiting().length) return;
        running = true;
        stopping = false;
        finished = total = 0;
        controls();
        let ended = '';
        try {
            // Recheck on every start/resume, including uploads whose response was lost.
            status.textContent = 'در حال بررسی مجدد فایل‌های باقی‌مانده…';
            const pending = waiting();
            const answer = await check(pending.map((row) => row.path));
            const fresh = new Map(answer.map((row) => [row.path, row]));
            rows = rows.filter((row) => {
                if (row.done || row.exists || row.error) return true;
                const match = fresh.get(row.path);
                if (!match || !matched(match)) return false;
                Object.assign(row, match, {
                    done: Boolean(match.exists), uploadError: match.exists ? '' : row.uploadError,
                    element: null, note: null,
                });
                return true;
            });
            renderRows();
            const queue = waiting();
            total = queue.length;
            let next = 0;
            async function worker() {
                while (!stopping && next < queue.length) {
                    const row = queue[next++];
                    const code = await send(row);
                    if (code === 200 || code === 409) finished += 1;
                    // A file-specific 5xx stays visible for retry; the next file
                    // fills this slot. Only connection/auth failures pause the queue.
                    if (!code || code === 401 || code === 403) {
                        stopping = true;
                        ended = ' ارسال فایل‌های بعدی متوقف شد؛ گزارش فایل‌سرور را بررسی و سپس ادامه دهید.';
                    }
                    progress();
                }
            }
            await Promise.all(Array.from({ length: Math.min(concurrency, queue.length) }, worker));
            if (stopping && !ended) ended = ' متوقف شد؛ فایل‌های باقی‌مانده را می‌توانید ادامه دهید.';
            const failed = queue.filter((row) => row.uploadError).length;
            status.textContent = `${fa(finished)} فایل تکمیل شد؛ ${fa(completedCount)} فایل در تکمیل‌شده‌ها${failed ? ` و ${fa(failed)} فایل نیازمند تلاش دوباره است` : ''}.${ended}`;
        } catch (error) {
            status.textContent = error.message || 'بررسی انجام نشد؛ دوباره «آپلود و اتصال» را بزنید.';
        } finally {
            running = false;
            stopping = false;
            controls();
        }
    });
})();
