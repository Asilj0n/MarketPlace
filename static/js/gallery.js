// Photo gallery on the listing page: < and > buttons, the thumbnails, arrow keys and swiping on phones.
document.querySelectorAll('[data-gallery]').forEach(function (gallery) {
    var track = gallery.querySelector('.gallery-track');
    var slides = gallery.querySelectorAll('.gallery-slide');
    var counter = gallery.querySelector('[data-gallery-current]');
    var thumbs = gallery.parentElement.querySelectorAll('[data-gallery-thumbs] .gallery-thumb');
    var current = 0;

    function show(index) {
        current = (index + slides.length) % slides.length;  // wraps around at both ends
        track.style.transform = 'translateX(' + (-100 * current) + '%)';
        slides.forEach(function (slide, i) { slide.setAttribute('aria-hidden', i === current ? 'false' : 'true'); });
        thumbs.forEach(function (thumb, i) { thumb.classList.toggle('is-active', i === current); });
        if (counter) {
            counter.textContent = current + 1;
        }
    }

    gallery.querySelector('[data-gallery-prev]').addEventListener('click', function () { show(current - 1); });
    gallery.querySelector('[data-gallery-next]').addEventListener('click', function () { show(current + 1); });
    thumbs.forEach(function (thumb) {
        thumb.addEventListener('click', function () { show(Number(thumb.dataset.index)); });
    });
    gallery.addEventListener('keydown', function (event) {
        if (event.key === 'ArrowLeft') { show(current - 1); event.preventDefault(); }
        if (event.key === 'ArrowRight') { show(current + 1); event.preventDefault(); }
    });

    // Swipe left or right on touch screens.
    var startX = null;
    gallery.addEventListener('touchstart', function (event) { startX = event.touches[0].clientX; }, { passive: true });
    gallery.addEventListener('touchend', function (event) {
        if (startX === null) {
            return;
        }
        var distance = event.changedTouches[0].clientX - startX;
        if (Math.abs(distance) > 40) {
            show(current + (distance < 0 ? 1 : -1));
        }
        startX = null;
    });
});
