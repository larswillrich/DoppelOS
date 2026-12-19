// App navigation, shared by every page: a frosted bar with the five sections as one segmented control (a capsule
// glides to the section you open), the appearance switch, and the "⋯" menus of the page header.
// Loaded in <head>, so the chosen appearance is set before the page paints.
(() => {
  // Inside the Leitstand (leitstand/static/finanzseite.js) its header and section bar replace ours; appearance and the
  // height of those bars come with the address. Opened on its own, the page moves into the Leitstand if that is running.
  const LEITSTAND = `http://${location.hostname}:${Number(location.port) + 787}`;
  const SECTION = { "/plan": "plan", "/": "konten", "/spending": "ausgaben", "/wealth": "vermoegen", "/salary": "gehalt" };
  const root = document.documentElement, embedded = window.parent !== window;
  const params = new URLSearchParams(location.search);
  if (!embedded && SECTION[location.pathname]) {
    const target = `${LEITSTAND}/#/finanzen/${SECTION[location.pathname]}${location.search}`;   // now: the page may clear its address later
    fetch(LEITSTAND + "/ablage-version", { mode: "no-cors" })
      .then(() => location.replace(target)).catch(() => {});
  }
  const tell = (m) => window.parent.postMessage(m, LEITSTAND);
  const THEMES = ["auto", "light", "dark"];
  const theme = (embedded && params.get("thema")) || localStorage.getItem("theme") || "auto";
  if (theme !== "auto") root.dataset.theme = theme;
  if (embedded) {
    const top = (px) => root.style.setProperty("--top", `${Number(px) || 0}px`);
    root.classList.add("embedded");
    top(params.get("oben"));
    addEventListener("message", (e) => { if (e.origin === LEITSTAND && e.data?.typ === "oben") top(e.data.px); });
    addEventListener("keydown", (e) => {
      const typing = e.target.closest?.("input, select, textarea");
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); tell({ typ: "taste", taste: "suche" }); }
      else if (typing || e.metaKey || e.ctrlKey || e.altKey) return;
      else if (e.key === "/") { e.preventDefault(); tell({ typ: "taste", taste: "suche" }); }
      else if (/^[1-8]$/.test(e.key)) { e.preventDefault(); tell({ typ: "taste", taste: Number(e.key) }); }
    });
  }

  const ic = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
  const ICONS = {
    plan: ic('<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 9.5h17M8 3v4M16 3v4M8 13.5l2 2 4-4"/>'),
    accounts: ic('<path d="M3.5 9.5 12 4l8.5 5.5M5.5 10v7M10 10v7M14 10v7M18.5 10v7M3.5 20h17"/>'),
    spending: ic('<path d="M12 3.5a8.5 8.5 0 1 0 8.5 8.5H12z"/><path d="M15 3.8A8.5 8.5 0 0 1 20.2 9H15z"/>'),
    wealth: ic('<path d="M3.5 19.5h17"/><path d="m4.5 15 4.5-4.5 3.5 3 7-7"/><path d="M15 6.5h4.5V11"/>'),
    salary: ic('<rect x="3" y="6.5" width="18" height="11" rx="2.5"/><circle cx="12" cy="12" r="2.6"/><path d="M6.5 9.5v5M17.5 9.5v5"/>'),
    auto: ic('<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" stroke="none"/>'),
    light: ic('<circle cx="12" cy="12" r="3.8"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/>'),
    dark: ic('<path d="M19.5 14.5A7.5 7.5 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10z"/>'),
  };
  const PAGES = [
    { href: "/plan", key: "plan", label: T("Plan") },
    { href: "/", key: "accounts", label: T("Accounts") },
    { href: "/spending", key: "spending", label: T("Spending") },
    { href: "/wealth", key: "wealth", label: T("Wealth") },
    { href: "/salary", key: "salary", label: T("Salary") },
  ];
  const THEME_LABEL = { auto: T("Appearance: automatic"), light: T("Appearance: light"), dark: T("Appearance: dark") };

  function build() {
    const nav = document.getElementById("appnav");
    if (!nav) return;
    if (window.Chart) Chart.defaults.locale = ZAHL;      // axes like all other amounts: 10'000
    if (window.Chart) Object.assign(Chart.defaults.font, { family: getComputedStyle(document.body).fontFamily, size: 12 });
    if (embedded) { nav.remove(); menus(); tell({ typ: "bereit" }); } else bar(nav);
  }

  function bar(nav) {
    const here = { "/analysis": "/spending" }[location.pathname] || location.pathname.replace(/\/$/, "") || "/";
    const active = PAGES.findIndex((p) => p.href === here);
    nav.innerHTML = html`
      <a class="brand" href="/plan" aria-label="Finances – home"><span class="mark" aria-hidden="true"></span><span>Finances</span></a>
      <div class="tabs" role="navigation" aria-label="Sections">
        <span class="capsule" aria-hidden="true"></span>
        ${PAGES.map((p, i) => `<a class="tab${i === active ? " on" : ""}" href="${p.href}" data-i="${i}"
            ${i === active ? 'aria-current="page"' : ""} title="${p.label} (Alt+${i + 1})">${ICONS[p.key]}<span>${p.label}</span></a>`).join("")}
      </div>
      <div class="navright">
        <button class="iconbtn" id="themeBtn" type="button" title="${THEME_LABEL[theme]}" aria-label="${THEME_LABEL[theme]}">${ICONS[theme]}</button>
        <button class="iconbtn" id="langBtn" type="button" title="${DEUTSCH ? "Switch to English" : "Auf Deutsch umstellen"}" aria-label="${DEUTSCH ? "Switch to English" : "Auf Deutsch umstellen"}">${DEUTSCH ? "EN" : "DE"}</button>
      </div>`;

    // capsule: start where the previous page's tab was, then glide to this one
    const tabs = nav.querySelector(".tabs"), cap = nav.querySelector(".capsule");
    const place = (i, animate) => {
      const t = tabs.querySelector(`.tab[data-i="${i}"]`);
      if (!t) { cap.style.opacity = 0; return; }
      cap.style.transition = animate ? "" : "none";
      cap.style.opacity = 1;
      cap.style.width = t.offsetWidth + "px";
      cap.style.transform = `translateX(${t.offsetLeft}px)`;
    };
    const from = Number(sessionStorage.getItem("navFrom"));
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (active >= 0) {
      place(Number.isInteger(from) && from >= 0 && !reduced ? from : active, false);
      requestAnimationFrame(() => requestAnimationFrame(() => place(active, true)));
    } else place(-1);
    sessionStorage.removeItem("navFrom");
    tabs.addEventListener("click", (e) => { if (e.target.closest(".tab")) sessionStorage.setItem("navFrom", String(active)); });
    addEventListener("resize", () => place(active, false));
    document.fonts?.ready.then(() => place(active, false));

    // appearance: automatic → light → dark (charts read their colours on load, so the page reloads)
    document.getElementById("themeBtn").addEventListener("click", () => {
      const next = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
      localStorage.setItem("theme", next);
      location.reload();
    });

    document.getElementById("langBtn").addEventListener("click", spracheWechseln);

    menus();

    // the bar gets its hairline and shadow only once the page scrolls under it
    const onScroll = () => nav.classList.toggle("scrolled", scrollY > 4);
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  function menus() {
    // Alt+1 … Alt+5 open a section
    addEventListener("keydown", (e) => {
      if (!e.altKey || e.metaKey || e.ctrlKey) return;
      const p = PAGES[Number(e.code.replace("Digit", "")) - 1];
      if (!p || p.href === location.pathname) return;
      e.preventDefault();
      if (embedded) tell({ typ: "seite", pfad: p.href }); else location.href = p.href;
    });

    // "⋯" menus in the page header
    document.querySelectorAll(".more").forEach((m) => {
      const btn = m.querySelector(".morebtn"), menu = m.querySelector(".menu");
      const set = (open) => { menu.hidden = !open; btn.setAttribute("aria-expanded", String(open)); m.classList.toggle("open", open);
        if (open) menu.querySelector("[role=menuitem]")?.focus(); };
      btn.addEventListener("click", (e) => { e.stopPropagation(); set(menu.hidden); });
      menu.addEventListener("click", (e) => { if (e.target.closest("[role=menuitem]")) setTimeout(() => set(false), 0); });
      menu.addEventListener("keydown", (e) => {
        const items = [...menu.querySelectorAll("[role=menuitem]")], i = items.indexOf(document.activeElement);
        if (e.key === "ArrowDown") { e.preventDefault(); items[(i + 1) % items.length].focus(); }
        if (e.key === "ArrowUp") { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
      });
      document.addEventListener("click", (e) => { if (!m.contains(e.target)) set(false); });
      document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) { set(false); btn.focus(); } });
    });

    // labels that open a file picker act like buttons from the keyboard too
    document.querySelectorAll("label.btn[tabindex], label[role=menuitem]").forEach((l) =>
      l.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); l.querySelector("input")?.click(); } }));
  }
  // Opening a page brings the data up to date in the background; the page redraws itself if something new came in,
  // but never while something is being typed (then the next opening shows it).
  let edited = false;
  document.addEventListener("input", () => { edited = true; }, true);
  async function refreshData() {
    if (!SECTION[location.pathname]) return;
    try {
      const r = await fetch("/api/refresh", { method: "POST" });
      const n = r.ok ? await r.json() : {};
      if ((n.new_transactions || n.files) && !edited) dispatchEvent(new Event("new-data"));
    } catch { /* the page keeps showing the last known data */ }
  }
  addEventListener("load", refreshData);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", build);
  else build();
})();
