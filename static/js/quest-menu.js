(() => {
    const shell = document.querySelector(".quest-shell");
    const pages = [...document.querySelectorAll(".quest-page")];
    const dots = document.getElementById("questDots");
    const progress = document.getElementById("questProgress");
    let current = 0;
    let pointerStart = null;
    let wheelLocked = false;

    function roman(number) {
        const values = [[1000,"M"],[900,"CM"],[500,"D"],[400,"CD"],[100,"C"],[90,"XC"],[50,"L"],[40,"XL"],[10,"X"],[9,"IX"],[5,"V"],[4,"IV"],[1,"I"]];
        let result = "";
        values.forEach(([value, numeral]) => {
            while (number >= value) { result += numeral; number -= value; }
        });
        return result;
    }
    function showPage(index) {
        current = Math.max(0, Math.min(index, pages.length - 1));
        pages.forEach((page, i) => {
            page.classList.toggle("is-active", i === current);
            page.setAttribute("aria-hidden", i === current ? "false" : "true");
        });
        dots.querySelectorAll("button").forEach((dot, i) => {
            dot.classList.toggle("is-active", i === current);
            dot.setAttribute("aria-current", i === current ? "true" : "false");
        });
        const activeDot = dots.querySelector(".is-active");
        activeDot?.scrollIntoView({ block: "nearest", inline: "center" });
        progress.textContent = `${current + 1} / ${pages.length}`;
    }
    function buildDots() {
        dots.innerHTML = "";
        pages.forEach((_, i) => {
            const dot = document.createElement("button");
            dot.type = "button";
            dot.textContent = roman(i + 1);
            dot.setAttribute("aria-label", `Page ${roman(i + 1)} (${i + 1} of ${pages.length})`);
            dot.addEventListener("click", () => showPage(i));
            dots.appendChild(dot);
        });
    }
    document.getElementById("questPrev").addEventListener("click", () => showPage(current - 1));
    document.getElementById("questNext").addEventListener("click", () => showPage(current + 1));
    document.getElementById("resetQuest").addEventListener("click", () => {
        document.querySelectorAll(".quest-copy").forEach(copy => copy.classList.remove("is-expanded"));
        showPage(0);
    });

    document.querySelectorAll(".quest-card").forEach(card => {
        card.querySelector(".quest-copy").addEventListener("dblclick", event => {
            event.stopPropagation();
            card.querySelector(".quest-copy").classList.toggle("is-expanded");
        });
    });
    document.getElementById("questPages").addEventListener("pointerdown", event => {
        if (event.target.closest("button, a")) return;
        pointerStart = { x: event.clientX, y: event.clientY, id: event.pointerId };
        event.currentTarget.setPointerCapture?.(event.pointerId);
    });
    document.getElementById("questPages").addEventListener("pointerup", event => {
        if (!pointerStart) return;
        const deltaY = pointerStart.y - event.clientY;
        const deltaX = Math.abs(pointerStart.x - event.clientX);
        if (deltaX < 90 && deltaY > 45) {
            const cardCopy = pages[current].querySelector(".quest-copy");
            if (!cardCopy.classList.contains("is-expanded")) cardCopy.classList.add("is-expanded");
            else showPage(current + 1);
        } else if (deltaX < 90 && deltaY < -45) {
            showPage(current - 1);
        }
        pointerStart = null;
    });
    document.getElementById("questPages").addEventListener("wheel", event => {
        event.preventDefault();
        if (wheelLocked || Math.abs(event.deltaY) < 18) return;
        wheelLocked = true;
        if (event.deltaY > 0) showPage(current + 1);
        else showPage(current - 1);
        setTimeout(() => { wheelLocked = false; }, 420);
    }, { passive: false });
    document.addEventListener("keydown", event => {
        if (event.key === "ArrowLeft" || event.key === "ArrowDown") showPage(current - 1);
        if (event.key === "ArrowRight" || event.key === "ArrowUp") showPage(current + 1);
        if (event.key === "PageUp") showPage(current + 1);
        if (event.key === "PageDown") showPage(current - 1);
    });
    buildDots();
    showPage(0);
})();
