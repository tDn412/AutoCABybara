"use strict";
// Injects the shared left rail. The active item comes from <body data-nav="overview|queue|cab|topology">.
(function () {
  const ICONS = {
    overview: '<rect x="2" y="2" width="5" height="5"/><rect x="9" y="2" width="5" height="5"/><rect x="2" y="9" width="5" height="5"/><rect x="9" y="9" width="5" height="5"/>',
    queue: '<path d="M3 4h10M3 8h10M3 12h6"/>',
    cab: '<rect x="2" y="3" width="12" height="10" rx="1"/><path d="M2 7h12M6 7v6"/>',
    topology: '<circle cx="4" cy="8" r="1.5"/><circle cx="12" cy="4" r="1.5"/><circle cx="12" cy="12" r="1.5"/><path d="M5.4 7.3l5.2-2.6M5.4 8.7l5.2 2.6"/>',
  };
  const ITEMS = [
    { key: "overview", href: "/", label: "Tổng quan" },
    { key: "queue", href: "/queue", label: "Hàng đợi CR" },
    { key: "cab", href: "/cab/", label: "Quản lý CR" },
    { key: "topology", href: "/topology", label: "Topology" },
  ];
  const active = document.body.dataset.nav;
  const links = ITEMS.map((item) => {
    const current = item.key === active;
    return `<a class="ac-rail-item${current ? " active" : ""}" href="${item.href}"${current ? ' aria-current="page"' : ""}>` +
      `<svg viewBox="0 0 16 16" aria-hidden="true">${ICONS[item.key]}</svg><span>${item.label}</span></a>`;
  }).join("");
  const rail = document.createElement("aside");
  rail.className = "ac-rail";
  rail.setAttribute("aria-label", "Điều hướng chính");
  rail.innerHTML = `<a class="ac-rail-brand" href="/"><span class="ac-rail-mark">A</span><span class="ac-rail-name">AutoCAB</span></a>` +
    `<div class="ac-rail-section">Không gian làm việc</div><nav>${links}</nav>` +
    `<div class="ac-rail-foot">AutoCAB Unified</div>`;
  document.body.classList.add("has-rail");
  document.body.prepend(rail);
})();
