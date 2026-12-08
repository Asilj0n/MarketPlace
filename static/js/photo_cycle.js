// Listing cards with several photos: while the mouse is over the card, the photos take turns.
// When the mouse leaves, the card goes back to its main photo. Only on computers (a real mouse).
(function () {
    if (!window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
        return;
    }
    var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    document.querySelectorAll('[data-photo-cycle]').forEach(function (frame) {
        var card = frame.closest('.listing-card') || frame;
        var photos = frame.querySelectorAll('.listing-photo');
        var dots = frame.querySelectorAll('.listing-dots span');
        var current = 0;
        var timer = null;

        function show(index) {
            current = index;
            photos.forEach(function (photo, i) { photo.classList.toggle('is-active', i === index); });
            dots.forEach(function (dot, i) { dot.classList.toggle('is-active', i === index); });
        }
        function next() {
            show((current + 1) % photos.length);
        }

        card.addEventListener('mouseenter', function () {
            if (still) {
                show(1);  // no animation: just show the second photo
                return;
            }
            timer = setTimeout(function step() {  // first change comes quickly, then a steady pace
                next();
                timer = setTimeout(step, 1300);
            }, 450);
        });
        card.addEventListener('mouseleave', function () {
            clearTimeout(timer);
            show(0);
        });
    });
})();
