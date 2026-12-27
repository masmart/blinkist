// The one audio player of the site. It lives outside the page, so it keeps
// going while Turbo swaps pages; each page only shows controls for it.
// A track is a whole book: {book, chapters}, as the reader page describes it.
(function () {
    'use strict';
    if (window.Player) return;

    const audio = new Audio();
    audio.preload = 'metadata';
    const session = navigator.mediaSession;
    const speeds = [1, 1.25, 1.5, 1.75, 2, 0.75];
    const fa = (value) => String(value).replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[digit]);
    const meta = (name) => (document.querySelector(`meta[name="${name}"]`) || {}).content || '';

    let track = null;
    let parts = []; // the chapters that have a recording
    let index = 0; // the one being played, in ``parts``
    let startAt = 0;
    let savedAt = 0;
    let marked = ''; // the last idea the server was told about
    let sleep = null; // a time in milliseconds, or 'idea'
    let root = null; // the controls on the current page
    let viewer = null; // the reader page, when one is open
    let scrub = null; // where the slider is while it is being dragged
    const lengths = new Map(); // seconds, by the address of a recording

    const same = (one, other) => Boolean(one && other && one.book.page === other.book.page);
    // A saved book plays from this device even when there is a connection.
    const source = (url) => (window.Offline && window.Offline.hasMedia(url) ? url + '?offline=1' : url);
    const current = () => parts[index];

    function say(message) {
        const toast = document.getElementById('toast');
        if (!toast) return;
        toast.textContent = message;
        toast.hidden = false;
        clearTimeout(say.timer);
        say.timer = setTimeout(() => { toast.hidden = true; }, 2500);
    }

    // What the server and this tab remember ---------------------------------
    function post(url, data) {
        return fetch(url, {
            method: 'POST',
            keepalive: true,
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': meta('csrf-token') },
            body: JSON.stringify(data),
        });
    }

    function remember() {
        try {
            if (track) {
                sessionStorage.setItem('player', JSON.stringify({
                    member: meta('member'), track, order: current().order, second: startAt || audio.currentTime,
                }));
            }
        } catch (error) { /* a reload will then start without the player */ }
    }

    // ``known`` is set when the page itself has just told the server.
    function mark(book, order, known) {
        const key = `${book.page} ${order}`;
        if (key === marked) return;
        marked = key;
        if (!known) post(book.progress, { order }).catch(() => { marked = ''; });
    }

    function savePosition() {
        if (!track || !audio.duration || startAt) return;
        savedAt = audio.currentTime;
        remember();
        // The server keeps a second for the idea it knows to be the last one.
        if (marked !== `${track.book.page} ${current().order}`) return;
        post(track.book.position, { order: current().order, second: Math.floor(audio.currentTime) })
            .catch(() => { /* the next report will do */ });
    }

    // Lengths ---------------------------------------------------------------
    // Nobody stored them, so the browser asks each recording in turn. Until
    // the answer is there, the size of the text gives a fair guess.
    let probing = 0;
    async function measure() {
        probing += 1;
        const turn = probing;
        for (const part of parts) {
            if (!lengths.has(part.audio)) {
                await new Promise((resolve) => {
                    const probe = new Audio();
                    const done = () => { probe.removeAttribute('src'); probe.load(); resolve(); };
                    const timer = setTimeout(done, 8000);
                    probe.preload = 'metadata';
                    probe.onloadedmetadata = () => {
                        clearTimeout(timer);
                        if (Number.isFinite(probe.duration)) lengths.set(part.audio, probe.duration);
                        done();
                    };
                    probe.onerror = () => { clearTimeout(timer); resolve(); };
                    probe.src = source(part.audio);
                });
                if (turn !== probing) return;
                render();
            }
        }
    }
    function sizes() {
        const known = parts.filter((part) => lengths.has(part.audio));
        const letters = known.reduce((sum, part) => sum + part.size, 0);
        const rate = letters ? known.reduce((sum, part) => sum + lengths.get(part.audio), 0) / letters : 1 / 14;
        return parts.map((part) => lengths.get(part.audio) || Math.max(1, part.size * rate));
    }
    const total = (list, end = list.length) => list.slice(0, end).reduce((sum, length) => sum + length, 0);
    const elapsed = (list) => total(list, index) + (startAt || audio.currentTime);

    // Playing ---------------------------------------------------------------
    function start() {
        if (!track) return undefined;
        // A dropped connection leaves the element broken until it reloads.
        if (audio.error) {
            startAt = audio.currentTime || startAt;
            audio.load();
        }
        mark(track.book, current().order);
        return audio.play().catch(() => { /* the browser wants a tap first */ });
    }

    function open(place, second) {
        index = place;
        startAt = second || 0;
        savedAt = startAt;
        audio.src = source(current().audio);
        describe();
        render();
    }

    // Start with a book at one of its ideas, or at the next one with sound.
    function load(state, order, second) {
        const chapters = state.chapters.filter((item) => item.audio);
        if (!chapters.length) return false;
        const fresh = !same(state, track);
        track = { book: state.book, chapters: state.chapters };
        parts = chapters;
        const place = Math.max(0, parts.findIndex((item) => item.order >= order));
        open(place, parts[place].order === order ? second : 0);
        if (fresh) measure();
        return true;
    }

    function close() {
        savePosition();
        probing += 1;
        sleep = null;
        track = null;
        parts = [];
        index = 0;
        startAt = 0;
        audio.pause();
        audio.removeAttribute('src');
        audio.load();
        describe();
        render();
        try { sessionStorage.removeItem('player'); } catch (error) { /* nothing was kept */ }
    }

    function go(place, second, play) {
        if (!parts[place]) return;
        const playing = play || !audio.paused;
        const left = current().order;
        savePosition();
        open(place, second);
        if (playing) start();
        else mark(track.book, current().order);
        remember();
        if (viewer && same(viewer.state, track)) viewer.follow(left, current().order);
    }

    // Jump to a moment of the whole book.
    function seek(second) {
        const list = sizes();
        let place = 0;
        let rest = Math.max(0, second);
        while (place < parts.length - 1 && rest >= list[place]) { rest -= list[place]; place += 1; }
        rest = Math.min(rest, Math.max(0, list[place] - 1));
        if (place !== index) go(place, rest);
        else if (audio.duration) audio.currentTime = Math.min(rest, audio.duration);
        else startAt = rest;
        render();
    }
    function step(way) {
        // Like every player: first back to the start of this one.
        if (way < 0 && (audio.currentTime > 5 || !index)) audio.currentTime = 0;
        else go(index + way);
    }

    // Lock screen -----------------------------------------------------------
    function control(action, handler) {
        try { session.setActionHandler(action, handler); } catch (error) { /* not offered by this browser */ }
    }
    function describe() {
        if (!session || typeof MediaMetadata === 'undefined') return;
        session.metadata = track ? new MediaMetadata({
            title: current().whole ? track.book.title : current().title, artist: track.book.author, album: track.book.title,
            artwork: [{ src: new URL(track.book.cover, window.location.href).href }],
        }) : null;
        control('previoustrack', track && (() => step(-1)));
        control('nexttrack', track && parts[index + 1] ? () => step(1) : null);
    }
    function report() {
        if (!session) return;
        session.playbackState = audio.paused ? 'paused' : 'playing';
        if (session.setPositionState && Number.isFinite(audio.duration)) {
            session.setPositionState({
                duration: audio.duration, position: Math.min(audio.currentTime, audio.duration), playbackRate: audio.playbackRate,
            });
        }
    }
    if (session) {
        control('play', start);
        control('pause', () => audio.pause());
        control('seekto', (details) => { audio.currentTime = details.seekTime; });
    }

    // Controls --------------------------------------------------------------
    const clock = (seconds) => {
        const whole = Math.max(0, Math.floor(seconds || 0));
        const pair = (value) => String(value).padStart(2, '0');
        const hours = Math.floor(whole / 3600);
        return fa((hours ? hours + ':' : '') + pair(Math.floor(whole / 60) % 60) + ':' + pair(whole % 60));
    };
    const part = (name) => root.querySelector(`[data-part="${name}"]`);
    const label = (item) => (item.whole ? 'کل کتاب' : item.order ? 'ایدهٔ ' + fa(item.order) : 'پیش‌گفتار');

    function setSpeed(value) {
        audio.defaultPlaybackRate = value;
        audio.playbackRate = value;
        try { localStorage.setItem('reader.speed', value); } catch (error) { /* keep the default next time */ }
        render();
    }

    function render() {
        if (!root) return;
        const here = viewer && viewer.state;
        root.hidden = !track;
        document.body.classList.toggle('has-player', Boolean(track));
        if (!track) return;
        const list = sizes();
        const whole = total(list);
        const now = scrub === null ? elapsed(list) : scrub;

        root.classList.toggle('is-playing', !audio.paused);
        root.classList.toggle('is-mute', audio.muted || !audio.volume);
        part('play').setAttribute('aria-label', audio.paused ? 'پخش' : 'توقف');
        part('now').textContent = clock(now);
        part('left').textContent = '−' + clock(whole - now);

        const bar = part('parts');
        if (bar.childElementCount !== parts.length) {
            bar.replaceChildren(...parts.map(() => {
                const box = document.createElement('span');
                box.append(document.createElement('i'));
                return box;
            }));
        }
        let before = 0;
        list.forEach((length, place) => {
            const box = bar.children[place];
            box.style.flexGrow = length;
            box.firstChild.style.width = Math.min(100, Math.max(0, (now - before) * 100 / length)) + '%';
            before += length;
        });
        const slider = part('seek');
        slider.max = Math.ceil(whole);
        if (scrub === null) slider.value = now;
        slider.setAttribute('aria-valuetext', `${label(current())}، ${clock(now)} از ${clock(whole)}`);

        const { book } = track;
        part('title').href = current().url;
        part('title').querySelector('strong').textContent = book.title;
        part('title').querySelector('span span').textContent = book.author;
        if (part('cover').getAttribute('src') !== book.cover && !part('cover').dataset.tried) {
            part('cover').src = book.cover;
            part('cover').dataset.tried = '1';
        }
        part('saved').setAttribute('aria-pressed', String(book.saved));
        part('here').hidden = !here || same(here, track) || !here.chapters.some((item) => item.audio);
        part('speed').textContent = fa(audio.defaultPlaybackRate).replace('.', '٫') + '×';
        root.querySelector('[data-step="1"]').disabled = !parts[index + 1];
        part('mute').setAttribute('aria-pressed', String(audio.muted));
        part('volume').value = audio.muted ? 0 : audio.volume;
        if (document.activeElement !== part('sleep')) {
            const left = typeof sleep === 'number' ? Math.max(1, Math.ceil((sleep - Date.now()) / 60000)) : 0;
            part('sleep').value = sleep === 'idea' ? 'idea' : '';
            part('sleep').options[0].textContent = left ? `${fa(left)} دقیقه مانده` : 'تایمر خواب';
        }
    }

    // The little window above the time line: which idea is under the pointer.
    function point(event) {
        const box = part('line').getBoundingClientRect();
        const list = sizes();
        let rest = Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * total(list);
        let place = 0;
        while (place < list.length - 1 && rest >= list[place]) { rest -= list[place]; place += 1; }
        [...part('parts').children].forEach((item, order) => item.classList.toggle('is-near', order === place));
        const tip = part('tip');
        const [name, title, length] = tip.children;
        name.textContent = label(parts[place]);
        title.textContent = parts[place].whole ? track.book.title : parts[place].title;
        length.textContent = lengths.has(parts[place].audio) ? clock(list[place]) : '';
        length.hidden = !length.textContent;
        tip.hidden = false;
        const target = part('parts').children[place].getBoundingClientRect();
        const middle = target.left + target.width / 2;
        const half = tip.offsetWidth / 2;
        const safe = Math.min(window.innerWidth - half - 8, Math.max(half + 8, middle));
        tip.style.left = safe - box.left + 'px';
        tip.style.setProperty('--nudge', middle - safe + 'px');
    }
    function unpoint() {
        part('tip').hidden = true;
        part('parts').querySelectorAll('.is-near').forEach((item) => item.classList.remove('is-near'));
    }

    async function toggleSaved() {
        const { book } = track;
        try {
            const response = await post(book.bookmark, {});
            if (!response.ok) throw new Error(String(response.status));
            book.saved = (await response.json()).bookmark;
            remember();
            render();
            say(book.saved ? 'در کتابخانه ذخیره شد' : 'از کتابخانه برداشته شد');
        } catch (error) {
            say('ذخیره نشد. دوباره تلاش کنید.');
        }
    }

    function bind(element) {
        root = element;
        scrub = null;
        if (!root) return;
        part('play').addEventListener('click', () => (audio.paused ? start() : audio.pause()));
        part('seek').addEventListener('input', (event) => { scrub = Number(event.target.value); render(); });
        part('seek').addEventListener('change', (event) => { scrub = null; seek(Number(event.target.value)); });
        part('line').addEventListener('pointermove', point);
        part('line').addEventListener('pointerleave', unpoint);
        part('line').addEventListener('pointerup', (event) => { if (event.pointerType !== 'mouse') unpoint(); });
        part('line').addEventListener('pointercancel', unpoint);
        part('saved').addEventListener('click', toggleSaved);
        part('speed').addEventListener('click', () => setSpeed(speeds[(speeds.indexOf(audio.defaultPlaybackRate) + 1) % speeds.length]));
        part('mute').addEventListener('click', () => {
            audio.muted = !audio.muted && audio.volume > 0;
            if (!audio.volume) audio.volume = 1;
        });
        part('volume').addEventListener('input', (event) => {
            audio.muted = false;
            audio.volume = Number(event.target.value);
        });
        part('close').addEventListener('click', close);
        part('here').addEventListener('click', () => {
            savePosition();
            const { state } = viewer;
            load(state, viewer.order(), viewer.order() === state.order ? state.second : 0);
            start();
        });
        part('sleep').addEventListener('change', (event) => {
            const chosen = event.target.value;
            sleep = chosen === 'idea' ? 'idea' : (Number(chosen) && Date.now() + Number(chosen) * 60000) || null;
            event.target.blur();
            render();
        });
        root.querySelectorAll('[data-skip]').forEach((button) => button.addEventListener('click', () => {
            seek(elapsed(sizes()) + Number(button.dataset.skip));
        }));
        root.querySelectorAll('[data-step]').forEach((button) => button.addEventListener('click', () => step(Number(button.dataset.step))));
        render();
    }

    audio.addEventListener('loadedmetadata', () => {
        if (current() && Number.isFinite(audio.duration)) lengths.set(current().audio, audio.duration);
        // Someone who stopped at the very end hears the idea again.
        if (startAt && startAt < audio.duration - 1) audio.currentTime = startAt;
        startAt = 0;
        render();
        report();
    });
    ['play', 'pause', 'emptied', 'timeupdate', 'volumechange'].forEach((name) => audio.addEventListener(name, render));
    ['play', 'pause', 'seeked', 'ratechange'].forEach((name) => audio.addEventListener(name, report));
    ['pause', 'seeked'].forEach((name) => audio.addEventListener(name, savePosition));
    audio.addEventListener('timeupdate', () => {
        // Checked here because phones hold back ordinary timers when locked.
        if (typeof sleep === 'number' && Date.now() >= sleep) {
            sleep = null;
            audio.pause();
        }
        if (audio.currentTime - savedAt >= 10) savePosition();
    });
    audio.addEventListener('error', () => { if (track) say('صوت بارگذاری نشد.'); });
    audio.addEventListener('ended', () => {
        if (sleep === 'idea') {
            sleep = null;
            render();
        } else if (track) {
            go(index + 1, 0, true);
        }
    });
    window.addEventListener('pagehide', savePosition);
    document.addEventListener('visibilitychange', () => { if (document.hidden) savePosition(); });
    document.addEventListener('click', (event) => {
        // Safari lets a player start later only if a tap has touched it before.
        const link = event.target.closest('a[href*="play=1"]');
        if (link && !track) audio.load();
    });

    let speed = 1;
    try { speed = Number(localStorage.getItem('reader.speed')) || 1; } catch (error) { /* keep the default */ }
    setSpeed(speeds.includes(speed) ? speed : 1);

    window.Player = {
        audio, load, start, close, say, bind, render, mark,
        // The idea of this book that is loaded now, if the book is.
        order: (state) => (same(state, track) ? current().order : null),
        play(order) {
            const place = parts.findIndex((item) => item.order === order);
            if (place >= 0 && place !== index) go(place);
        },
        setViewer: (reader) => { viewer = reader; },
        restore() {
            // After a full page load the player comes back paused where it was.
            if (track) return;
            try {
                const kept = JSON.parse(sessionStorage.getItem('player'));
                if (kept && kept.member && kept.member === meta('member') && kept.track.chapters) {
                    load(kept.track, kept.order, kept.second);
                }
            } catch (error) { /* start without it */ }
        },
    };
}());
