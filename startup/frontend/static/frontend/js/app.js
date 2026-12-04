function escapeHtml(value) {
    const div = document.createElement("div");
    div.textContent = value ?? "";
    return div.innerHTML;
}

function escapeAttribute(value) {
    return escapeHtml(value)
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function jobCard(job) {
    return `
        <a class="card result-card job-summary-card" href="/jobs/${job.id}/" aria-label="View ${escapeHtml(job.title)} job posting">
            <div class="card-topline">
                <span class="status ${job.is_open ? "status-open" : "status-muted"}">
                    ${job.is_open ? "Open" : "Closed"}
                </span>
            </div>
            <h3>${escapeHtml(job.title)}</h3>
            <div class="tag-list">
                ${(job.required_skills || []).map(skill => `<span class="tag">${escapeHtml(skill)}</span>`).join("") || '<span class="profile-muted">No required skills listed</span>'}
            </div>
            <div class="meta-row">
                <span>📍 ${escapeHtml(job.location || "Location not specified")}</span>
            </div>
        </a>
    `;
}

function startupCard(startup) {
    return `
        <article class="card result-card">
            <div class="card-topline">
                <span class="eyebrow">${escapeHtml(startup.industry || "STARTUP")}</span>
                <span class="status ${startup.is_hiring ? "status-open" : "status-muted"}">
                    ${startup.is_hiring ? "Hiring" : "Not hiring"}
                </span>
            </div>
            <h3>${escapeHtml(startup.name)}</h3>
            <p>${escapeHtml(startup.description)}</p>
            <div class="meta-row">
                <span>📍 ${escapeHtml(startup.location || "Location not specified")}</span>
            </div>
            <a class="text-link" href="/startups/${startup.id}/">View startup →</a>
        </article>
    `;
}

function emptyBox(message) {
    return `<div class="empty-state">${escapeHtml(message)}</div>`;
}

function errorBox(message) {
    return `<div class="alert alert-error">${escapeHtml(message)}</div>`;
}

function profileAvatarMarkup(url, alt = "Profile picture") {
    if (url) {
        return `<img class="profile-avatar" src="${escapeAttribute(url)}" alt="${escapeAttribute(alt)}">`;
    }
    return `
        <div class="profile-avatar profile-avatar-placeholder" role="img" aria-label="Default profile picture">
            <svg viewBox="0 0 64 64" aria-hidden="true" focusable="false">
                <circle cx="32" cy="21" r="12"></circle>
                <path d="M10 58c1.5-13 9.5-20 22-20s20.5 7 22 20H10z"></path>
            </svg>
        </div>
    `;
}

function saveStudentId() {
    const id = document.getElementById("student-id").value;
    if (id) {
        localStorage.setItem("startlyStudentId", id);
        alert("Student ID saved.");
    }
}

function csrfToken() {
    return document.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
}

document.addEventListener("DOMContentLoaded", () => {
    const toggle = document.getElementById("sidebar-toggle");
    const sidebar = document.getElementById("app-sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    const closeButton = document.getElementById("sidebar-close");

    if (toggle && sidebar && backdrop) {
        const setSidebarOpen = open => {
            toggle.setAttribute("aria-expanded", String(open));
            toggle.setAttribute("aria-label", open ? "Close navigation menu" : "Open navigation menu");
            sidebar.setAttribute("aria-hidden", String(!open));
            sidebar.classList.toggle("is-open", open);
            backdrop.hidden = !open;
            requestAnimationFrame(() => backdrop.classList.toggle("is-visible", open));
            document.body.classList.toggle("sidebar-open", open);
        };
        toggle.addEventListener("click", () => {
            setSidebarOpen(toggle.getAttribute("aria-expanded") !== "true");
        });
        closeButton?.addEventListener("click", () => setSidebarOpen(false));
        backdrop.addEventListener("click", () => setSidebarOpen(false));
        sidebar.querySelectorAll("a").forEach(link =>
            link.addEventListener("click", () => setSidebarOpen(false))
        );
        document.addEventListener("keydown", event => {
            if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
                setSidebarOpen(false);
                toggle.focus();
            }
        });
    }

    const badge = document.querySelector("[data-unread-badge]");
    if (badge) {
        fetch("/api/activity/notifications/?page_size=1")
            .then(response => {
                if (!response.ok) throw new Error("Could not load notification count.");
                return response.json();
            })
            .then(data => {
                badge.hidden = !data.unread_count;
                badge.setAttribute("aria-label", `${data.unread_count} unread notifications`);
            })
            .catch(error => console.error(error));
    }
});

document.addEventListener("click", event => {
    const link = event.target.closest("[data-engagement-type]");
    if (!link) return;
    const payload = {
        profile_type: link.dataset.profileType,
        profile_id: Number(link.dataset.profileId),
        event_type: link.dataset.engagementType
    };
    fetch("/api/activity/engagement/track/", {
        method: "POST",
        credentials: "same-origin",
        keepalive: true,
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify(payload)
    }).then(response => {
        if (!response.ok) throw new Error("Could not record this profile interaction.");
    }).catch(error => console.error(error));
});
