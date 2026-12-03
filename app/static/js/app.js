/* PlacementPro global UI behaviour */
(function () {
  "use strict";

  const body = document.body;
  const sidebarToggle = document.getElementById("sidebarToggle");
  const sidebarClose = document.getElementById("sidebarClose");
  const backdrop = document.getElementById("sidebarBackdrop");

  function closeSidebar() {
    body.classList.remove("sidebar-open");
  }

  if (sidebarToggle) {
    sidebarToggle.addEventListener("click", function () {
      body.classList.toggle("sidebar-open");
    });
  }
  if (sidebarClose) sidebarClose.addEventListener("click", closeSidebar);
  if (backdrop) backdrop.addEventListener("click", closeSidebar);
  window.addEventListener("keydown", function (event) {
    if (event.key === "Escape") closeSidebar();
  });

  // Bootstrap tooltips (opt-in via data-bs-toggle="tooltip")
  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (element) {
    new bootstrap.Tooltip(element);
  });

  // Auto-dismiss flash messages after a few seconds.
  document.querySelectorAll(".flash-stack .alert").forEach(function (alert) {
    window.setTimeout(function () {
      if (!alert.classList.contains("show")) return;
      const instance = bootstrap.Alert.getOrCreateInstance(alert);
      instance.close();
    }, 6500);
  });

  // Password visibility toggles.
  document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
    button.addEventListener("click", function () {
      const target = document.querySelector(button.getAttribute("data-toggle-password"));
      if (!target) return;
      const isPassword = target.getAttribute("type") === "password";
      target.setAttribute("type", isPassword ? "text" : "password");
      const icon = button.querySelector("i");
      if (icon) icon.className = isPassword ? "bi bi-eye-slash" : "bi bi-eye";
    });
  });

  // Forms explicitly marked with data-confirm ask before submitting.
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) {
        event.preventDefault();
      }
    });
  });

  // Prevent accidental double submits on explicitly marked forms.
  document.querySelectorAll("form[data-submit-once]").forEach(function (form) {
    form.addEventListener("submit", function () {
      const button = form.querySelector('button[type="submit"]');
      if (button) {
        window.setTimeout(function () {
          button.disabled = true;
        }, 20);
      }
    });
  });

  // Client-side quick filter for tables marked data-filter-table.
  const quickFilter = document.querySelector("[data-filter-table]");
  if (quickFilter) {
    quickFilter.addEventListener("input", function () {
      const term = quickFilter.value.trim().toLowerCase();
      const table = document.querySelector(quickFilter.getAttribute("data-filter-table"));
      if (!table) return;
      table.querySelectorAll("tbody tr").forEach(function (row) {
        row.style.display = row.textContent.toLowerCase().includes(term) ? "" : "none";
      });
    });
  }
})();
