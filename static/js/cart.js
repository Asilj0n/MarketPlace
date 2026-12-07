// "Share" on cart items: the phone's share sheet if there is one, otherwise copy the link.
document.querySelectorAll('.js-share').forEach(function (button) {
    button.addEventListener('click', function () {
        const url = button.dataset.url;
        if (navigator.share) {
            navigator.share({ title: button.dataset.title, url: url }).catch(function () {});
            return;
        }
        const done = function (text) {
            const target = button.querySelector('span') || button;
            const label = target.textContent;
            target.textContent = text;
            setTimeout(function () { target.textContent = label; }, 1800);
        };
        if (navigator.clipboard) {
            navigator.clipboard.writeText(url).then(function () { done(button.dataset.copied || 'Link copied!'); }, function () { window.prompt(button.dataset.prompt || 'Copy this link:', url); });
        } else {
            window.prompt(button.dataset.prompt || 'Copy this link:', url);
        }
    });
});
