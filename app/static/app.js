async function refreshLogs() {
    try {
        const response = await fetch("/api/logs");
        const data = await response.json();

        const logs = document.getElementById("logs");
        logs.innerHTML = "";

        for (const entry of data.logs.reverse()) {
            const line = document.createElement("div");
            line.className = `log-line level-${entry.level}`;
            line.innerHTML = `
                <span class="time">[${entry.created_at}]</span>
                <span class="level">${entry.level}</span>
                <span>${escapeHtml(entry.message)}</span>
            `;
            logs.appendChild(line);
        }

        logs.scrollTop = logs.scrollHeight;
    } catch (error) {
        console.error(error);
    }
}

function escapeHtml(value) {
    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function updateTimeVisibility() {
    const sort = document.getElementById("reddit_sort");
    const time = document.getElementById("reddit_time");

    if (!sort || !time) return;

    time.disabled = sort.value !== "top";
}

const sortSelect = document.getElementById("reddit_sort");
if (sortSelect) {
    sortSelect.addEventListener("change", updateTimeVisibility);
    updateTimeVisibility();
}

refreshLogs();
setInterval(refreshLogs, 2000);


async function refreshStatus() {
    try {
        const response = await fetch("/api/status");
        const status = await response.json();

        const loginBtn = document.getElementById("loginBtn");
        const sessionBtn = document.getElementById("sessionBtn");
        const browserStartBtn = document.getElementById("browserStartBtn");
        const browserStopBtn = document.getElementById("browserStopBtn");
        const galleryStartBtn = document.getElementById("galleryStartBtn");
        const galleryStopBtn = document.getElementById("galleryStopBtn");

        if (loginBtn) {
            loginBtn.disabled = status.login_window_open || status.browser_running;
            loginBtn.textContent = status.login_window_open ? "Login open..." : "Open Reddit Login";
        }

        if (sessionBtn) {
            sessionBtn.disabled = status.login_window_open || status.browser_running;
        }

        if (browserStartBtn) {
            browserStartBtn.disabled = status.login_window_open || status.browser_running;
            browserStartBtn.textContent = status.browser_running ? "Browser running..." : "Start Browser Mode";
        }

        if (browserStopBtn) {
            browserStopBtn.disabled = !status.browser_running;
        }

        if (galleryStartBtn) {
            galleryStartBtn.disabled = status.running;
            galleryStartBtn.textContent = status.running ? "gallery-dl running..." : "Start gallery-dl";
        }

        if (galleryStopBtn) {
            galleryStopBtn.disabled = !status.running;
        }
    } catch (error) {
        console.error(error);
    }
}

refreshStatus();
setInterval(refreshStatus, 1500);


function filterList(input, listId) {
    const value = input.value.toLowerCase();
    const list = document.getElementById(listId);

    if (!list) return;

    const items = list.querySelectorAll(".list-item");

    items.forEach(item => {
        const text = item.innerText.toLowerCase();
        item.style.display = text.includes(value) ? "flex" : "none";
    });
}
