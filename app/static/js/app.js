/* FeedbackFlow — Interactions dynamiques (Thème, Sidebar, Votes AJAX, Toasts, Notifications) */

(function () {
  "use strict";

  const CSRF_TOKEN = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  // ===== 1. Mode sombre / clair persistant =====
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("ff-theme", theme);
    const icon = document.getElementById("themeToggleIcon");
    if (icon) {
      icon.className = theme === "dark" ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
    }
    window.dispatchEvent(new CustomEvent("ff:themechange", { detail: { theme } }));
  }

  const savedTheme = localStorage.getItem("ff-theme") || "light";
  applyTheme(savedTheme);

  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(localStorage.getItem("ff-theme") || "light");

    const themeBtn = document.getElementById("themeToggleBtn");
    if (themeBtn) {
      themeBtn.addEventListener("click", function () {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        applyTheme(current === "dark" ? "light" : "dark");
      });
    }

    // ===== 2. Sidebar rétractable (desktop & mobile) =====
    const sidebarToggle = document.getElementById("sidebarToggleBtn");
    const backdrop = document.getElementById("sidebarBackdrop");
    if (localStorage.getItem("ff-sidebar-collapsed") === "1" && window.innerWidth >= 992) {
      document.body.classList.add("sidebar-collapsed");
    }

    if (sidebarToggle) {
      sidebarToggle.addEventListener("click", function () {
        if (window.innerWidth < 992) {
          document.body.classList.toggle("sidebar-mobile-open");
        } else {
          document.body.classList.toggle("sidebar-collapsed");
          localStorage.setItem(
            "ff-sidebar-collapsed",
            document.body.classList.contains("sidebar-collapsed") ? "1" : "0"
          );
          setTimeout(() => window.dispatchEvent(new Event("resize")), 280);
        }
      });
    }
    if (backdrop) {
      backdrop.addEventListener("click", function () {
        document.body.classList.remove("sidebar-mobile-open");
      });
    }

    // ===== 3. Votes AJAX sans rechargement =====
    document.body.addEventListener("click", async function (e) {
      const btn = e.target.closest(".js-vote-btn");
      if (!btn || btn.disabled) return;
      e.preventDefault();

      const suggestionId = btn.dataset.suggestionId;
      if (!suggestionId) return;

      const origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner-border spinner-border-sm"></span>';

      try {
        const resp = await fetch(`/api/votes/${suggestionId}`, {
          method: "POST",
          headers: {
            "X-CSRFToken": CSRF_TOKEN,
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
          },
        });
        const data = await resp.json();

        if (data.ok) {
          btn.classList.add("voted");
          btn.innerHTML = `<i class="bi bi-hand-thumbs-up-fill"></i> <span class="js-vote-count">${data.votes}</span>`;
          btn.title = "Vous avez déjà voté pour cette suggestion";
          // Mettre à jour tous les compteurs pour cette suggestion sur la page
          document
            .querySelectorAll(`.js-vote-count[data-id="${suggestionId}"]`)
            .forEach((el) => (el.textContent = data.votes));
          document
            .querySelectorAll(`.js-prio-score[data-id="${suggestionId}"]`)
            .forEach((el) => (el.textContent = Number(data.score_priorite).toFixed(1)));
          showToast(data.message || "Vote enregistré !", "success");
        } else {
          btn.innerHTML = `<i class="bi bi-hand-thumbs-up-fill"></i> <span class="js-vote-count">${data.votes ?? ""}</span>`;
          if (data.code === "DUPLICATE") {
            btn.classList.add("voted");
          } else {
            btn.disabled = false;
            btn.innerHTML = origHtml;
          }
          showToast(data.message || "Vote refusé.", "warning");
        }
      } catch (err) {
        btn.disabled = false;
        btn.innerHTML = origHtml;
        showToast("Erreur réseau lors de l'enregistrement du vote.", "danger");
      }
    });

    // ===== 4. Marquer une notification comme lue =====
    document.body.addEventListener("click", async function (e) {
      const link = e.target.closest(".js-mark-notif-read");
      if (!link) return;
      const notifId = link.dataset.notifId;
      if (!notifId) return;
      try {
        const resp = await fetch(`/api/notifications/${notifId}/read`, {
          method: "POST",
          headers: { "X-CSRFToken": CSRF_TOKEN, "X-Requested-With": "XMLHttpRequest" },
        });
        const data = await resp.json();
        if (data.ok) {
          const item = link.closest(".notif-item");
          if (item) item.classList.remove("notif-unread");
          const badge = document.getElementById("notifBadgeCount");
          if (badge) {
            if (data.unread > 0) {
              badge.textContent = data.unread;
            } else {
              badge.remove();
            }
          }
        }
      } catch (_) {}
    });

    // ===== 5. Déplacer les modales vers <body> (évite tout blocage de z-index / backdrop) =====
    document.querySelectorAll(".modal").forEach((modalEl) => {
      if (modalEl.parentElement !== document.body) {
        document.body.appendChild(modalEl);
      }
    });

    // ===== 6. Activer les tooltips Bootstrap =====
    if (window.bootstrap) {
      document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((el) => {
        new bootstrap.Tooltip(el);
      });
    }
  });

  // ===== Toast helper global =====
  window.showToast = function (message, type = "info") {
    let container = document.getElementById("ffToastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "ffToastContainer";
      container.className = "toast-container position-fixed bottom-0 end-0 p-3";
      container.style.zIndex = "1085";
      document.body.appendChild(container);
    }
    const colorMap = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-primary",
    };
    const iconMap = {
      success: "bi-check-circle-fill",
      danger: "bi-x-circle-fill",
      warning: "bi-exclamation-triangle-fill",
      info: "bi-info-circle-fill",
    };
    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center ${colorMap[type] || "text-bg-primary"} border-0 shadow`;
    toastEl.setAttribute("role", "alert");
    toastEl.innerHTML = `
      <div class="d-flex">
        <div class="toast-body d-flex align-items-center gap-2">
          <i class="bi ${iconMap[type] || "bi-info-circle-fill"}"></i>
          <span>${message}</span>
        </div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
      </div>
    `;
    container.appendChild(toastEl);
    if (window.bootstrap) {
      const bsToast = new bootstrap.Toast(toastEl, { delay: 3800 });
      bsToast.show();
      toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
    } else {
      setTimeout(() => toastEl.remove(), 3800);
    }
  };
})();
