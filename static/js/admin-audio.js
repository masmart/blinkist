// Upload a folder of recordings, one file at a time, after showing where each one goes.
(() => {
    'use strict';
    const form = document.getElementById('audio-import');
    const list = document.getElementById('audio-files');
    const input = form.querySelector('[type=file]');
    const replace = form.elements.replace;
    const [start, stop] = form.querySelectorAll('button');
    const status = form.querySelector('[role=status]');
    const token = form.elements.csrf_token.value;
    const fa = (number) => number.toLocaleString('fa-IR');
    const size = Number(form.dataset.size);
    let rows = [];
    let running = null;
    let latest = 0;

    const waiting = () => rows.filter((row) => !row.done && !row.error && (replace.checked || !row.exists));

    function show(row) {
        let text = 'آماده';
        if (row.done) text = 'وصل شد ✓';
        else if (row.error) text = row.error;
        else if (row.percent !== undefined) text = `${fa(row.percent)}٪`;
        else if (row.exists) text = replace.checked ? 'جای صوت قبلی را می‌گیرد' : 'از قبل صوت دارد؛ رد می‌شود';
        row.note.textContent = text;
        row.note.className = row.error ? 'text-red-800' : 'text-mid-grey';
    }
    function refresh() {
        rows.forEach(show);
        start.disabled = Boolean(running) || !waiting().length;
    }
    function draw(row) {
        const item = document.createElement('li');
        const names = document.createElement('div');
        const place = document.createElement('strong');
        const path = document.createElement('div');
        row.note = document.createElement('span');
        item.className = 'flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-6 py-3';
        names.className = 'min-w-0';
        place.textContent = [row.book, row.part].filter(Boolean).join('، ') || 'نامشخص';
        path.dir = 'ltr';
        path.className = 'break-all text-right text-xs text-mid-grey';
        path.textContent = row.path;
        names.append(place, path);
        item.append(names, row.note);
        return item;
    }
    async function choose() {
        latest += 1;
        const mine = latest;
        rows = [];
        list.hidden = true;
        refresh();
        // Files such as .DS_Store come with every folder of a Mac.
        const files = [...input.files].filter((file) => {
            const path = file.webkitRelativePath || file.name;
            return !path.split('/').some((part) => part.startsWith('.')) && /\.(m4a|mp3|wav)$/i.test(file.name);
        });
        if (!files.length) { status.textContent = input.files.length ? 'در این پوشه فایل صوتی M4A، MP3 یا WAV پیدا نشد.' : ''; return; }
        if (files.length > Number(form.dataset.limit)) {
            status.textContent = `این پوشه ${fa(files.length)} فایل دارد. هر بار تا ${fa(Number(form.dataset.limit))} فایل انتخاب کنید.`;
            return;
        }
        status.textContent = 'در حال بررسی نام‌ها…';
        const paths = files.map((file) => file.webkitRelativePath || file.name);
        const response = await fetch(form.dataset.check, {
            method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token }, body: JSON.stringify({ paths }),
        }).catch(() => null);
        const answer = response ? await response.json().catch(() => null) : null;
        if (mine !== latest) return;
        if (!response || !response.ok || !answer) {
            status.textContent = (answer && answer.message) || 'بررسی انجام نشد. صفحه را تازه کنید و دوباره امتحان کنید.';
            return;
        }
        rows = answer.files.map((row, place) => ({ ...row, file: files[place] }))
            .filter((row) => !row.error && row.book && row.part);
        rows.forEach((row) => {
            // The form around the file needs a little room too.
            if (!row.error && row.file.size > size - 4096) row.error = `بزرگ‌تر از ${fa(Math.floor(size / 1048576))} مگابایت است.`;
        });
        // What needs attention first, then book by book.
        rows.sort((one, two) => Boolean(two.error) - Boolean(one.error) || one.path.localeCompare(two.path, 'fa', { numeric: true }));
        list.replaceChildren(...rows.map(draw));
        list.hidden = false;
        refresh();
        const wrong = rows.filter((row) => row.error).length;
        status.textContent = `${fa(waiting().length)} فایل آمادهٔ آپلود است${wrong ? ` و ${fa(wrong)} فایل ایراد دارد` : ''}.`;
    }
    function send(row) {
        return new Promise((resolve) => {
            const data = new FormData();
            const request = new XMLHttpRequest();
            data.append('csrf_token', token);
            data.append('path', row.path);
            if (row.match_token) data.append('match_token', row.match_token);
            if (replace.checked) data.append('replace', '1');
            data.append('file', row.file);
            request.open('POST', form.dataset.upload);
            request.responseType = 'json';
            request.upload.onprogress = (event) => { row.percent = Math.floor(100 * event.loaded / event.total); show(row); };
            request.onloadend = () => {
                delete row.percent;
                if (request.status === 200) row.done = true;
                else if (request.status) row.error = (request.response && request.response.message) || 'آپلود نشد.';
                show(row);
                resolve(request.status);
            };
            running = request;
            request.send(data);
        });
    }

    input.addEventListener('change', choose);
    replace.addEventListener('change', refresh);
    stop.addEventListener('click', () => { const request = running; running = null; if (request) request.abort(); });
    window.addEventListener('beforeunload', (event) => { if (running) event.preventDefault(); });
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const queue = waiting();
        if (running || !queue.length) return;
        let done = 0;
        let ended = '';
        running = true;
        input.disabled = replace.disabled = start.disabled = true;
        stop.hidden = false;
        for (const row of queue) {
            status.textContent = `${fa(done)} از ${fa(queue.length)} فایل وصل شد. این صفحه را نبندید.`;
            row.note.scrollIntoView({ block: 'nearest' });
            const code = await send(row);
            if (code === 200) done += 1;
            if (!running) { ended = ' متوقف شد.'; break; }
            if (!code) { ended = ' ارتباط قطع شد؛ دوباره «آپلود و اتصال» را بزنید تا ادامه بدهد.'; break; }
        }
        running = null;
        input.disabled = replace.disabled = false;
        stop.hidden = true;
        refresh();
        const failed = queue.filter((row) => row.error).length;
        status.textContent = `${fa(done)} فایل وصل شد${failed ? ` و ${fa(failed)} فایل نشد` : ''}.${ended}`;
    });
})();
