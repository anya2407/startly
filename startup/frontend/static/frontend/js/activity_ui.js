function activityApi(path, options = {}) {
    const headers = {...(options.headers || {})};
    if (options.method && options.method !== "GET") {
        headers["X-CSRFToken"] =
            document.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
    }
    return fetch(path, {...options, headers}).then(async response => {
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.detail || Object.values(data).flat().join(" ") ||
                "The request could not be completed.");
        }
        return data;
    });
}

function activityError(targetId, error) {
    const target = document.getElementById(targetId);
    target.className = "alert alert-error";
    target.textContent = error.message || "Could not load this page.";
}

function safeInternalLink(url) {
    return typeof url === "string" && url.startsWith("/") && !url.startsWith("//")
        ? url
        : "/notifications/";
}

function renderBars(target, items) {
    const values = items.map(item => Number(item.value) || 0);
    const maximum = Math.max(...values, 1);
    target.innerHTML = items.length ? items.map(item => {
        const value = Number(item.value) || 0;
        const width = Math.min(100, Math.round(value * 100 / maximum));
        return `<div class="bar-row">
            <span>${escapeHtml(item.label)}</span>
            <div class="bar-track" role="progressbar" aria-valuemin="0"
                aria-valuemax="${maximum}" aria-valuenow="${value}"
                aria-label="${escapeHtml(item.label)}">
                <div class="bar-fill" style="--bar-width:${width}%"></div>
            </div>
            <strong class="bar-value">${value}</strong>
        </div>`;
    }).join("") : emptyBox("No activity to chart yet.");
}

async function loadNotifications(page = 1) {
    const response = await activityApi(
        `/api/activity/notifications/?page=${page}&page_size=20`
    );
    const target = document.getElementById("notification-list");
    const unreadCount = response.unread_count || 0;
    document.getElementById("notification-summary").textContent =
        `${unreadCount} unread · ${response.count} total`;
    target.innerHTML = response.results.length ? response.results.map(item => `
        <article class="notification-card ${item.read_at ? "" : "is-unread"}">
            <span class="notification-indicator" aria-hidden="true"></span>
            <div class="notification-copy">
                <h2>${escapeHtml(item.title)}</h2>
                <p>${escapeHtml(item.message)}</p>
                <time datetime="${escapeHtml(item.created_at)}">
                    ${escapeHtml(new Date(item.created_at).toLocaleString())}
                </time>
            </div>
            <div class="notification-actions">
                <a class="btn btn-secondary btn-small" href="${escapeHtml(safeInternalLink(item.url))}"
                    data-open-notification="${item.id}">Open</a>
                ${item.read_at ? "" : `<button class="btn btn-primary btn-small" type="button"
                    data-mark-read="${item.id}">Mark read</button>`}
            </div>
        </article>
    `).join("") : emptyBox("You're all caught up. New activity will appear here.");

    const pagination = document.getElementById("activity-pagination");
    pagination.innerHTML = `
        ${response.previous ? `<button class="btn btn-secondary" data-page="${page - 1}">Newer</button>` : ""}
        ${response.next ? `<button class="btn btn-secondary" data-page="${page + 1}">Older</button>` : ""}
    `;
}

function metricCards(metrics) {
    return metrics.map(metric => `
        <article class="metric-card">
            <span>${escapeHtml(metric.label)}</span>
            <strong>${Number(metric.value) || 0}</strong>
        </article>
    `).join("");
}

async function loadAnalytics() {
    const data = await activityApi("/api/activity/analytics/");
    document.getElementById("analytics-metrics").innerHTML = metricCards(data.metrics);
    const statusTitle = document.getElementById("status-chart-title");
    statusTitle.textContent = data.role === "investor" ? "Portfolio activity" : "Application status";
    renderBars(
        document.getElementById("analytics-status-chart"),
        data.application_statuses.length ? data.application_statuses : [
            {label: "Shortlisted", value: data.metrics.find(item => item.label === "Shortlisted")?.value || 0},
            {label: "Unique startups", value: data.metrics.find(item => item.label === "Unique startups")?.value || 0}
        ]
    );
    renderBars(
        document.getElementById("analytics-activity-chart"),
        data.activity.map(item => ({label: item.label, value: item.value}))
    );
}

async function loadProfileEngagement() {
    const data = await activityApi("/api/activity/profile-engagement/");
    const metrics = [
        {label: "Profile views", value: data.total_views},
        {label: "Unique viewers", value: data.unique_viewers},
        ...(data.role === "startup"
            ? [{label: "Website clicks", value: data.website_clicks}]
            : [
                {label: "GitHub clicks", value: data.github_clicks},
                {label: "LinkedIn clicks", value: data.linkedin_clicks},
                {label: "Resume opens", value: data.resume_opens}
            ])
    ];
    document.getElementById("engagement-metrics").innerHTML = metricCards(metrics);
    renderBars(
        document.getElementById("engagement-views-chart"),
        data.views_by_day.map(item => ({label: item.label, value: item.value}))
    );
}

document.addEventListener("DOMContentLoaded", () => {
    const page = document.querySelector("[data-activity-page]");
    if (!page) return;

    if (page.dataset.activityPage === "notifications") {
        let currentPage = 1;
        const load = pageNumber => {
            currentPage = pageNumber;
            loadNotifications(pageNumber).catch(error =>
                activityError("notification-summary", error)
            );
        };
        load(currentPage);
        document.getElementById("mark-all-read").addEventListener("click", async event => {
            event.currentTarget.disabled = true;
            try {
                await activityApi("/api/activity/notifications/mark-all-read/", {method: "POST"});
                load(currentPage);
            } catch (error) {
                activityError("notification-summary", error);
            } finally {
                event.currentTarget.disabled = false;
            }
        });
        document.getElementById("notification-list").addEventListener("click", async event => {
            const markButton = event.target.closest("[data-mark-read]");
            const openLink = event.target.closest("[data-open-notification]");
            const notificationId = markButton?.dataset.markRead || openLink?.dataset.openNotification;
            if (!notificationId) return;
            if (openLink) event.preventDefault();
            try {
                await activityApi(`/api/activity/notifications/${notificationId}/`, {method: "PATCH"});
                if (markButton) load(currentPage);
                if (openLink) window.location.assign(openLink.href);
            } catch (error) {
                activityError("notification-summary", error);
            }
        });
        document.getElementById("activity-pagination").addEventListener("click", event => {
            const pageNumber = Number(event.target.dataset.page);
            if (pageNumber > 0) load(pageNumber);
        });
    } else if (page.dataset.activityPage === "analytics") {
        loadAnalytics().catch(error => activityError("analytics-error", error));
    } else if (page.dataset.activityPage === "profile-engagement") {
        loadProfileEngagement().catch(error =>
            activityError("engagement-error", error)
        );
    }
});
