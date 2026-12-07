// Bookmark icon on listing cards: save to / remove from the wishlist without reloading the page.
(function () {
    var toast;
    var hideTimer;

    function showToast(text, link) {
        if (!toast) {
            toast = document.createElement('div');
            toast.className = 'mp-toast';
            toast.setAttribute('role', 'status');
            document.body.appendChild(toast);
        }
        toast.innerHTML = '<i class="bi bi-bookmark-check-fill"></i><span></span>';
        toast.querySelector('span').textContent = text;
        if (link) {
            var a = document.createElement('a');
            a.href = link.url;
            a.textContent = link.label;
            toast.appendChild(a);
        }
        requestAnimationFrame(function () { toast.classList.add('show'); });
        clearTimeout(hideTimer);
        hideTimer = setTimeout(function () { toast.classList.remove('show'); }, 2600);
    }

    document.addEventListener('submit', function (event) {
        var form = event.target;
        if (!form.classList || !form.classList.contains('js-save')) return;
        event.preventDefault();
        var button = form.querySelector('.save-toggle');
        var wasSaved = button.classList.contains('is-saved');
        var url = wasSaved ? form.dataset.removeUrl : form.dataset.addUrl;

        fetch(url, {
            method: 'POST',
            body: new FormData(form),
            headers: { 'X-Requested-With': 'fetch' },
            credentials: 'same-origin'
        })
            .then(function (response) { return response.json(); })
            .then(function (data) {
                button.classList.toggle('is-saved', data.saved);
                button.setAttribute('aria-pressed', data.saved ? 'true' : 'false');
                button.classList.remove('pop');
                void button.offsetWidth;  // restart the little "pop" animation
                button.classList.add('pop');
                var list = document.body.dataset.wishlistUrl;
                showToast(data.message, data.saved && list ? { url: list, label: document.body.dataset.wishlistLabel } : null);
            })
            .catch(function () { form.submit(); });  // if anything goes wrong, fall back to a normal page load
    });
})();
