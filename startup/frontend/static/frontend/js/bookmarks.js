function renderBookmarkedProfile(profile) {
    const picture = profile.profile_picture
        ? `<img class="saved-profile-avatar" src="${escapeHtml(profile.profile_picture)}" alt="">`
        : `<div class="saved-profile-avatar saved-profile-placeholder">${escapeHtml(profile.name.slice(0, 1).toUpperCase())}</div>`;
    const details = profile.profile_type === "student"
        ? `
            <p>${escapeHtml(profile.course)} · Year ${escapeHtml(profile.year)}</p>
            <p>${escapeHtml(profile.college)}${profile.city ? ` · ${escapeHtml(profile.city)}` : ""}</p>
            <p>${escapeHtml(profile.bio || "No introduction added yet.")}</p>
            <div class="tag-list">${profile.skills.map(skill =>
                `<span class="tag">${escapeHtml(skill)}</span>`
            ).join("")}</div>
        `
        : `
            <p>${escapeHtml(profile.industry || "Industry not specified")}${profile.location ? ` · ${escapeHtml(profile.location)}` : ""}</p>
            <p>${escapeHtml(profile.description || "No company description added yet.")}</p>
        `;

    return `
        <article class="card saved-profile-card">
            <div class="saved-profile-heading">
                ${picture}
                <div>
                    <h2>${escapeHtml(profile.name)}</h2>
                    ${details}
                </div>
            </div>
            <div class="saved-profile-actions">
                <a class="btn btn-primary" href="${escapeHtml(profile.url)}">View profile</a>
                <button class="btn btn-secondary" type="button"
                    data-unbookmark-type="${escapeHtml(profile.profile_type)}"
                    data-unbookmark-id="${profile.id}">Remove bookmark</button>
            </div>
        </article>
    `;
}

async function loadBookmarkedProfiles() {
    const list = document.getElementById("bookmarked-profiles-list");
    try {
        const response = await fetch("/api/activity/bookmarks/");
        const profiles = await response.json();
        if (!response.ok) {
            throw new Error(profiles.detail || "Could not load bookmarked profiles.");
        }
        list.innerHTML = profiles.length
            ? profiles.map(renderBookmarkedProfile).join("")
            : emptyBox("No profiles bookmarked yet.");
    } catch (error) {
        list.innerHTML = errorBox(error.message || "Could not load bookmarked profiles.");
    }
}

document.addEventListener("click", async event => {
    const target = event.target instanceof Element ? event.target : event.target.parentElement;
    const button = target.closest("[data-unbookmark-type]");
    if (!button) return;
    button.disabled = true;
    const type = button.dataset.unbookmarkType;
    const id = button.dataset.unbookmarkId;
    try {
        const response = await fetch(`/api/activity/bookmarks/${type}/${id}/`, {
            method: "DELETE",
            headers: {"X-CSRFToken": csrfToken()}
        });
        if (!response.ok) {
            const data = await response.json();
            throw new Error(data.detail || "Could not remove bookmark.");
        }
        await loadBookmarkedProfiles();
    } catch (error) {
        button.disabled = false;
        const notice = document.createElement("p");
        notice.className = "alert alert-error";
        notice.textContent = error.message || "Could not remove bookmark.";
        button.parentElement.append(notice);
    }
});

document.addEventListener("DOMContentLoaded", loadBookmarkedProfiles);
