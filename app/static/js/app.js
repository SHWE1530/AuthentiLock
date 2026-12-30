// AuthentiLock Frontend Utilities: Notification Polling, Toasts, and Form Loading States

document.addEventListener("DOMContentLoaded", () => {
    // Poll unread notifications every 20 seconds when authenticated
    const badge = document.getElementById("notif-badge");
    if (badge) {
        const pollNotifications = async () => {
            try {
                const resp = await fetch("/api/notifications", { credentials: "same-origin" });
                if (!resp.ok) return;
                const data = await resp.json();
                const count = data.unread_count || 0;
                badge.textContent = count;
                badge.style.display = count > 0 ? "inline-block" : "none";

                const menu = document.getElementById("notif-dropdown-list");
                if (menu && Array.isArray(data.notifications)) {
                    if (data.notifications.length === 0) {
                        menu.innerHTML = '<li class="px-3 py-2 text-muted small">No notifications yet.</li>';
                    } else {
                        menu.innerHTML = data.notifications.slice(0, 6).map(n => `
                            <li>
                                <a class="dropdown-item py-2 ${n.is_read ? 'text-muted' : 'fw-semibold'}" href="${n.link_url || '#'}">
                                    <div class="small">${escapeHtml(n.title)}</div>
                                    <div class="text-truncate small text-secondary" style="max-width: 240px;">${escapeHtml(n.message)}</div>
                                </a>
                            </li>
                        `).join("");
                    }
                }
            } catch (e) {
                // Silently ignore transient polling errors
            }
        };
        setInterval(pollNotifications, 20000);
    }

    // Add loading spinner state to forms with data-loading attribute
    document.querySelectorAll("form[data-loading='true']").forEach(form => {
        form.addEventListener("submit", () => {
            const btn = form.querySelector("button[type='submit']");
            if (btn) {
                btn.disabled = true;
                btn.dataset.originalText = btn.innerHTML;
                btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Processing...';
            }
        });
    });
});

function escapeHtml(str) {
    if (!str) return "";
    return str
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const bgMap = {
        success: "text-bg-success",
        danger: "text-bg-danger",
        warning: "text-bg-warning",
        info: "text-bg-primary",
    };
    const cls = bgMap[type] || "text-bg-primary";
    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center ${cls} border-0`;
    toastEl.setAttribute("role", "alert");
    toastEl.innerHTML = `
        <div class="d-flex">
            <div class="toast-body">${escapeHtml(message)}</div>
            <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
        </div>
    `;
    container.appendChild(toastEl);
    const toast = new bootstrap.Toast(toastEl, { delay: 4000 });
    toast.show();
    toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
}
