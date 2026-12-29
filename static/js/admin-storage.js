(() => {
    'use strict';
    const panel = document.getElementById('storage-diagnostics');
    if (!panel) return;
    const button = panel.querySelector('button');
    const status = panel.querySelector('[role=status]');
    const details = panel.querySelector('details');
    const output = panel.querySelector('textarea');
    const token = document.getElementById('audio-import').elements.csrf_token.value;
    const errors = [];
    let running = false, lastAuto = 0, lastProbe = null;
    const render = () => {
        output.value = JSON.stringify({
            generated_at: new Date().toISOString(), probe: lastProbe, recent_upload_errors: errors,
            server_command: 'cd ~/blinkist && sh deploy/diagnose-storage.sh',
        }, null, 2);
        details.hidden = false;
    };
    async function probe() {
        if (running) return;
        running = true;
        button.disabled = true;
        status.textContent = 'در حال بررسی…';
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 25000);
        try {
            const response = await fetch(panel.dataset.url, {
                method: 'POST', headers: { 'X-CSRFToken': token }, signal: controller.signal,
            });
            const report = await response.json().catch(() => null);
            if (!response.ok || !report || !Array.isArray(report.steps)) {
                lastProbe = { time: new Date().toISOString(), stage: 'web_diagnostics_endpoint', http_status: response.status };
                status.textContent = 'بررسی به سرور نرسید یا پاسخ معتبر نبود؛ گزارش را ارسال کنید.';
            } else {
                lastProbe = report;
                status.textContent = report.ok
                    ? (errors.length ? 'فایل‌سرور اکنون سالم است؛ جزئیات خطاهای آپلود در گزارش ثبت شده.' : 'نوشتن و خواندن فایل‌سرور اکنون سالم است.')
                    : 'اختلال پیدا شد؛ گزارش را ارسال کنید.';
            }
        } catch (error) {
            lastProbe = { time: new Date().toISOString(), stage: 'browser_to_web', error: error.name };
            status.textContent = 'ارتباط با سرور برقرار نشد یا زمان بررسی تمام شد؛ گزارش را ارسال کنید.';
        } finally {
            clearTimeout(timer);
            running = false;
            button.disabled = false;
            render();
        }
    }
    button.addEventListener('click', probe);
    window.addEventListener('storage-upload-error', (event) => {
        errors.push(event.detail);
        if (errors.length > 200) errors.shift();
        render();
        if (Date.now() - lastAuto > 60000) { lastAuto = Date.now(); probe(); }
    });
})();
