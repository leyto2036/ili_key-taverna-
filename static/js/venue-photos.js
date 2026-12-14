document.querySelectorAll("[data-venue-photo-carousel]").forEach((carousel) => {
    const slides = Array.from(carousel.querySelectorAll("[data-venue-photo-slide]"));
    const progressSegments = Array.from(carousel.querySelectorAll("[data-venue-photo-progress]"));
    const jumpButtons = Array.from(carousel.querySelectorAll("[data-venue-photo-index]"));
    const previousButton = carousel.querySelector("[data-venue-photo-prev]");
    const nextButton = carousel.querySelector("[data-venue-photo-next]");
    const counter = carousel.querySelector("[data-venue-photo-counter]");
    const stage = carousel.querySelector("[data-venue-photo-stage]");

    if (!slides.length || !stage || !previousButton || !nextButton || !counter) return;

    let activeIndex = 0;
    let touchStartX = null;

    const showPhoto = (requestedIndex) => {
        activeIndex = Math.max(0, Math.min(requestedIndex, slides.length - 1));

        slides.forEach((slide, index) => {
            const isActive = index === activeIndex;
            slide.hidden = !isActive;
            slide.setAttribute("aria-hidden", String(!isActive));
        });

        progressSegments.forEach((segment, index) => {
            segment.classList.toggle("is-active", index === activeIndex);
            segment.classList.toggle("is-complete", index < activeIndex);
        });

        jumpButtons.forEach((button, index) => {
            const isActive = index === activeIndex;
            button.classList.toggle("is-active", isActive);
            button.setAttribute("aria-current", String(isActive));
        });

        counter.textContent = `${activeIndex + 1} / ${slides.length}`;
        previousButton.disabled = activeIndex === 0;
        nextButton.disabled = activeIndex === slides.length - 1;
    };

    previousButton.addEventListener("click", () => showPhoto(activeIndex - 1));
    nextButton.addEventListener("click", () => showPhoto(activeIndex + 1));

    jumpButtons.forEach((button) => {
        button.addEventListener("click", () => {
            showPhoto(Number(button.dataset.venuePhotoIndex));
        });
    });

    stage.addEventListener("keydown", (event) => {
        if (event.key === "ArrowLeft") {
            event.preventDefault();
            showPhoto(activeIndex - 1);
        } else if (event.key === "ArrowRight") {
            event.preventDefault();
            showPhoto(activeIndex + 1);
        }
    });

    stage.addEventListener("touchstart", (event) => {
        if (event.touches.length !== 1 || event.target.closest("button")) {
            touchStartX = null;
            return;
        }
        touchStartX = event.touches[0].clientX;
    }, { passive: true });

    stage.addEventListener("touchend", (event) => {
        if (touchStartX === null) return;
        const distance = touchStartX - event.changedTouches[0].clientX;
        if (distance > 40) showPhoto(activeIndex + 1);
        if (distance < -40) showPhoto(activeIndex - 1);
        touchStartX = null;
    }, { passive: true });

    stage.addEventListener("touchcancel", () => {
        touchStartX = null;
    }, { passive: true });

    showPhoto(0);
});
