// "Share" on cart items: the phone's share sheet if there is one, otherwise copy the link.
document.querySelectorAll('.js-share').forEach(function (button) {
    button.addEventListener('click', function () {
        const url = button.dataset.url;
        if (navigator.share) {
            navigator.share({ title: button.dataset.title, url: url }).catch(function () {});
            return;
        }
        const done = function (text) {
            const label = button.textContent;
            button.textContent = text;
            setTimeout(function () { button.textContent = label; }, 1800);
        };
        if (navigator.clipboard) {
            navigator.clipboard.writeText(url).then(function () { done('Link copied!'); }, function () { window.prompt('Copy this link:', url); });
        } else {
            window.prompt('Copy this link:', url);
        }
    });
});
