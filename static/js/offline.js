// Books kept on this device. The pages and recordings are in the browser's
// cache; a short list of them is in localStorage.
(function () {
    'use strict';
    if (window.Offline) return;

    const CACHE = 'ketabch-books';
    const KEY = 'offline.books';
    const member = () => (document.querySelector('meta[name="member"]') || {}).content || '';
    const supported = 'caches' in window && 'serviceWorker' in navigator;

    function books() {
        try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (error) { return {}; }
    }
    function keep(list) { localStorage.setItem(KEY, JSON.stringify(list)); }

    const hasMedia = (url) => Object.values(books()).some((book) => book.media.includes(url));

    async function remove(id) {
        const list = books();
        const book = list[id];
        if (!book) return;
        delete list[id];
        keep(list);
        const cache = await caches.open(CACHE);
        await Promise.all([...book.pages, ...book.media].filter((url) => !hasMedia(url)).map((url) => cache.delete(url, { ignoreVary: true })));
    }

    async function clear() {
        try { localStorage.removeItem(KEY); } catch (error) { /* nothing was kept */ }
        if (supported) await caches.delete(CACHE);
    }

    async function store(cache, url, headers) {
        const response = await fetch(url, { cache: 'no-store', headers });
        if (!response.ok) throw new Error(String(response.status));
        // Copy the body, so that a redirected answer can be replayed later.
        await cache.put(url, new Response(await response.blob(), {
            headers: { 'Content-Type': response.headers.get('Content-Type') || '' },
        }));
        return response;
    }

    async function save(id, progress) {
        const plan = await fetch(id, { cache: 'no-store' }).then((response) => {
            if (!response.ok) throw new Error(String(response.status));
            return response.json();
        });
        if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
        const cache = await caches.open(CACHE);
        const total = plan.pages.length + plan.media.length;
        let done = 0;
        const media = [];
        try {
            for (const url of plan.pages) {
                const response = await store(cache, url, { 'X-Offline-Copy': '1' });
                if (response.redirected) throw new Error('no access');
                progress((done += 1) / total);
            }
        } catch (error) {
            await Promise.all(plan.pages.map((url) => cache.delete(url, { ignoreVary: true })));
            throw error;
        }
        for (const url of plan.media) {
            // The text is still worth keeping when a recording cannot be saved.
            try { await store(cache, url); media.push(url); } catch (error) { /* counted below */ }
            progress((done += 1) / total);
        }
        keep({ ...books(), [id]: { ...plan, media, member: member() } });
        return media.length === plan.media.length;
    }

    // Drop copies that ran out or belong to someone else.
    async function tidy() {
        const offlinePage = document.body.dataset.offline !== undefined;
        const list = books();
        const entries = Object.entries(list);
        if (!entries.length) return;
        if (!offlinePage && entries.some(([, book]) => book.member !== member())) { await clear(); return; }
        for (const [id, book] of entries) {
            if (Date.parse(book.expires) < Date.now()) await remove(id);
        }
    }

    function open() {
        if (!supported) return;
        tidy().catch(() => {});
        document.querySelectorAll('[data-offline-book]').forEach((button) => {
            const id = button.dataset.offlineBook;
            const show = () => { button.textContent = books()[id] ? 'حذف نسخهٔ آفلاین' : 'ذخیره برای آفلاین'; };
            button.hidden = false;
            show();
            button.addEventListener('click', async () => {
                button.disabled = true;
                try {
                    if (books()[id]) {
                        await remove(id);
                        show();
                    } else {
                        const complete = await save(id, (part) => {
                            button.textContent = `در حال ذخیره… ${Math.round(part * 100).toLocaleString('fa')}٪`;
                        });
                        show();
                        if (!complete) button.textContent = 'متن ذخیره شد؛ صوت نه';
                    }
                } catch (error) {
                    button.textContent = 'ذخیره نشد؛ دوباره تلاش کنید';
                }
                button.disabled = false;
            });
        });
        const shelf = document.querySelector('[data-offline-shelf]');
        if (shelf) {
            const list = Object.values(books()).filter((book) => Date.parse(book.expires) > Date.now());
            shelf.replaceChildren(...list.map((book) => {
                const item = document.createElement('li');
                const link = document.createElement('a');
                const author = document.createElement('span');
                link.href = book.pages[0];
                link.textContent = book.title;
                author.textContent = book.author + (book.media.length ? ' · با صوت' : '');
                link.append(author);
                item.append(link);
                return item;
            }));
            document.querySelector('[data-offline-empty]').hidden = list.length > 0;
        }
    }

    window.Offline = { hasMedia, clear, open };
}());
