// Keeps the site's own files and the books saved for offline reading.
// Everything asks the network first, so a new release is never held back.
const SHELL = 'varaq-shell-v3';
const BOOKS = 'varaq-books';
const FILES = [
    '/offline',
    '/static/css/dist/output.css', '/static/css/style.css', '/static/css/fonts.css',
    '/static/css/header.css', '/static/css/reader.css', '/static/css/player.css',
    '/static/css/fonts/woff2/IRANSansX-Bold.woff2', '/static/css/fonts/woff2/IRANSansX-Regular.woff2',
    '/static/js/turbo.js', '/static/js/offline.js', '/static/js/player.js', '/static/js/reader.js', '/static/js/app.js', '/static/js/header.js', '/static/js/member.js',
    '/static/images/cover-placeholder.svg', '/static/images/icon-192.png',
];
const LOOSE = { ignoreSearch: true, ignoreVary: true };

self.addEventListener('install', (event) => {
    event.waitUntil(caches.open(SHELL).then((cache) => cache.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
    event.waitUntil(caches.keys().then((names) => Promise.all(
        names.filter((name) => name !== SHELL && name !== BOOKS).map(async (name) => {
            if (name.endsWith('-books')) await keepBooks(name);
            return caches.delete(name);
        }),
    )).then(() => self.clients.claim()));
});

// Books saved while the product had another name move to the current cache.
async function keepBooks(name) {
    const [from, to] = await Promise.all([caches.open(name), caches.open(BOOKS)]);
    for (const request of await from.keys()) {
        await to.put(request, await from.match(request));
    }
}

async function staticFile(request) {
    const cache = await caches.open(SHELL);
    try {
        const response = await fetch(request);
        if (response.ok && response.status === 200) cache.put(request, response.clone());
        return response;
    } catch (error) {
        return (await cache.match(request, LOOSE)) || Response.error();
    }
}

async function page(request) {
    try {
        return await fetch(request);
    } catch (error) {
        const saved = await (await caches.open(BOOKS)).match(request, LOOSE);
        if (saved) return saved;
        if (request.mode !== 'navigate') return Response.error();
        return (await (await caches.open(SHELL)).match('/offline', LOOSE)) || Response.error();
    }
}

// Players ask for a file in pieces, which the cache cannot do by itself.
async function recording(request) {
    const saved = await (await caches.open(BOOKS)).match(request, LOOSE);
    if (!saved) return fetch(request.url.replace(/\?.*$/, ''));
    const type = saved.headers.get('Content-Type') || 'audio/mpeg';
    const blob = await saved.blob();
    const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get('Range') || '');
    if (!range || (!range[1] && !range[2])) {
        return new Response(blob, { headers: { 'Content-Type': type, 'Content-Length': blob.size, 'Accept-Ranges': 'bytes' } });
    }
    const from = range[1] ? Number(range[1]) : Math.max(0, blob.size - Number(range[2]));
    const to = range[1] && range[2] ? Math.min(Number(range[2]), blob.size - 1) : blob.size - 1;
    if (from > to) return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${blob.size}` } });
    return new Response(blob.slice(from, to + 1), {
        status: 206,
        headers: {
            'Content-Type': type, 'Content-Length': to - from + 1, 'Accept-Ranges': 'bytes',
            'Content-Range': `bytes ${from}-${to}/${blob.size}`,
        },
    });
}

self.addEventListener('fetch', (event) => {
    const { request } = event;
    const url = new URL(request.url);
    if (request.method !== 'GET' || url.origin !== self.location.origin) return;
    if (url.pathname.startsWith('/static/')) event.respondWith(staticFile(request));
    else if (url.pathname.startsWith('/upload/media/')) {
        if (url.searchParams.has('offline')) event.respondWith(recording(request));
    } else if (request.mode === 'navigate' || /^\/book\/.+\/reader\/\d+$/.test(url.pathname)) event.respondWith(page(request));
});
