// The open chat: send without reloading the page, and check for new messages every few seconds.
(function () {
    const list = document.getElementById('chat-messages');
    const form = document.getElementById('chat-form');
    if (!list || !form) return;

    const input = form.querySelector('textarea');
    const button = form.querySelector('button[type="submit"]');
    const POLL_MS = 4000;
    let lastId = Number(list.dataset.lastId) || 0;
    let polling = false;

    function scrollToBottom() {
        list.scrollTop = list.scrollHeight;
    }

    // Add messages from the server, skipping any already on the page.
    function append(html, newLastId) {
        if (html) {
            const box = document.createElement('div');
            box.innerHTML = html;
            const hint = document.getElementById('chat-start-hint');
            if (hint) hint.remove();
            box.querySelectorAll('.msg').forEach(function (msg) {
                if (!list.querySelector('.msg[data-id="' + msg.dataset.id + '"]')) list.appendChild(msg);
            });
            scrollToBottom();
        }
        lastId = Math.max(lastId, Number(newLastId) || 0);
    }

    // The box grows with the text, up to a few lines.
    function resize() {
        input.style.height = 'auto';
        input.style.height = Math.min(input.scrollHeight, 160) + 'px';
    }

    input.addEventListener('input', resize);

    // Enter sends, Shift+Enter makes a new line.
    input.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    form.addEventListener('submit', function (event) {
        event.preventDefault();
        if (!input.value.trim()) return;
        button.disabled = true;
        fetch(form.action, {
            method: 'POST',
            body: new FormData(form),
            headers: { 'X-Requested-With': 'fetch' },
        })
            .then(function (response) {
                if (!response.ok) throw new Error('Could not send');
                return response.json();
            })
            .then(function (data) {
                append(data.html, data.last_id);
                input.value = '';
                resize();
            })
            .catch(function () {
                form.submit();  // Fall back to a normal page submit.
            })
            .finally(function () {
                button.disabled = false;
                input.focus();
            });
    });

    function poll() {
        if (polling || document.hidden) return;
        polling = true;
        fetch(list.dataset.pollUrl + '?after=' + lastId, { headers: { 'X-Requested-With': 'fetch' } })
            .then(function (response) { return response.ok ? response.json() : null; })
            .then(function (data) { if (data) append(data.html, data.last_id); })
            .catch(function () {})
            .finally(function () { polling = false; });
    }

    setInterval(poll, POLL_MS);
    document.addEventListener('visibilitychange', poll);

    resize();
    scrollToBottom();
    if (input.value) {
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
    }
})();
