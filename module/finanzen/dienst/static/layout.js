// Movable tiles on the plan page: drag a tile by its handle (⠿) to a new place, switch it between half and full
// width, or fold it to a slim bar. The layout is stored on the server (plan_settings['layout']), so it is the same in
// every browser. Keyboard: focus the handle and use ↑ ↓ (or ← → for half tiles) to move.
(() => {
  const main = document.querySelector("main.fm");
  if (!main) return;
  const URL_ = `/api/plan/layout?page=${main.dataset.layout || "plan"}`;
  const panes = () => [...main.querySelectorAll(":scope > [data-pane]")];
  const DEFAULT = { order: panes().map((p) => p.dataset.pane), half: panes().filter((p) => p.classList.contains("half")).map((p) => p.dataset.pane) };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---- toolbar on every tile
  panes().forEach((p) => {
    const bar = document.createElement("div");
    bar.className = "panebar";
    bar.innerHTML = html`
      <button class="pb handle" type="button" title="Drag to move (or focus and use the arrow keys)" aria-label="Move ${p.dataset.title}">⠿</button>
      <span class="pt">${p.dataset.title || ""}</span>
      <button class="pb width" type="button" title="Half / full width" aria-label="Toggle width"></button>
      <button class="pb fold" type="button" title="Fold / unfold" aria-label="Fold"></button>`;
    p.prepend(bar);
    bar.querySelector(".width").addEventListener("click", () => animate(() => p.classList.toggle("half")) || save());
    bar.querySelector(".fold").addEventListener("click", () => animate(() => p.classList.toggle("folded")) || save());
    bar.querySelector(".pt").addEventListener("click", () => p.classList.contains("folded") && (animate(() => p.classList.remove("folded")) || save()));
    const h = bar.querySelector(".handle");
    h.addEventListener("pointerdown", (e) => startDrag(e, p));
    h.addEventListener("keydown", (e) => keyMove(e, p));
  });

  // ---- FLIP: tiles glide to their new place instead of jumping
  function animate(change) {
    const before = new Map(panes().map((p) => [p, p.getBoundingClientRect()]));
    change();
    if (!reduced) {
      panes().forEach((p) => {
        const a = before.get(p), b = p.getBoundingClientRect();
        if (!a || p.classList.contains("dragging")) return;
        const dx = a.left - b.left, dy = a.top - b.top;
        if (!dx && !dy) return;
        p.style.transition = "none"; p.style.transform = `translate(${dx}px, ${dy}px)`;
        requestAnimationFrame(() => { p.style.transition = "transform .28s cubic-bezier(.2,.7,.2,1)"; p.style.transform = ""; });
      });
    }
    setTimeout(() => dispatchEvent(new Event("resize")), 300);  // charts re-measure their new size
  }

  // ---- drag with the pointer (mouse, pen, touch)
  let drag = null;
  function startDrag(e, p) {
    if (e.button !== 0 || drag) return;
    e.preventDefault();
    getSelection()?.removeAllRanges();
    const r = p.getBoundingClientRect();
    const ghost = p.cloneNode(true);
    ghost.classList.add("drag-ghost");
    Object.assign(ghost.style, { width: r.width + "px", height: Math.min(r.height, 260) + "px", left: r.left + "px", top: r.top + "px" });
    document.body.appendChild(ghost);
    p.classList.add("dragging");
    document.body.classList.add("is-dragging");
    drag = { p, ghost, dx: e.clientX - r.left, dy: e.clientY - r.top, last: 0 };
    addEventListener("pointermove", onMove);
    addEventListener("pointerup", endDrag, { once: true });
  }
  function onMove(e) {
    const { p, ghost, dx, dy } = drag;
    ghost.style.left = e.clientX - dx + "px"; ghost.style.top = e.clientY - dy + "px";
    // scroll when near the top/bottom edge
    if (e.clientY < 70 + (parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--top")) || 0)) scrollBy(0, -14); else if (e.clientY > innerHeight - 50) scrollBy(0, 14);
    if (performance.now() - drag.last < 60) return;
    ghost.hidden = true;
    const target = document.elementFromPoint(e.clientX, e.clientY)?.closest("main.fm > [data-pane]");
    ghost.hidden = false;
    if (!target || target === p) return;
    const r = target.getBoundingClientRect();
    const sideways = target.classList.contains("half") && p.classList.contains("half");
    const after = sideways ? e.clientX > r.left + r.width / 2 : e.clientY > r.top + r.height / 2;
    const ref = after ? target.nextElementSibling : target;
    if (ref === p || ref === p.nextElementSibling) return;  // already there
    drag.last = performance.now();
    animate(() => main.insertBefore(p, ref));
  }
  function endDrag() {
    removeEventListener("pointermove", onMove);
    const { p, ghost } = drag;
    const r = p.getBoundingClientRect();
    ghost.style.transition = reduced ? "none" : "left .2s, top .2s, opacity .2s";
    Object.assign(ghost.style, { left: r.left + "px", top: r.top + "px", opacity: 0 });
    setTimeout(() => ghost.remove(), 220);
    p.classList.remove("dragging");
    document.body.classList.remove("is-dragging");
    drag = null;
    getSelection()?.removeAllRanges();
    save();
  }
  function keyMove(e, p) {
    const back = e.key === "ArrowUp" || e.key === "ArrowLeft", fwd = e.key === "ArrowDown" || e.key === "ArrowRight";
    if (!back && !fwd) return;
    e.preventDefault();
    const sib = back ? p.previousElementSibling : p.nextElementSibling;
    if (!sib || !sib.dataset.pane) return;
    animate(() => main.insertBefore(p, back ? sib : sib.nextElementSibling));
    p.querySelector(".handle").focus();
    save();
  }

  // ---- load / save / reset
  const state = () => ({
    order: panes().map((p) => p.dataset.pane),
    half: panes().filter((p) => p.classList.contains("half")).map((p) => p.dataset.pane),
    collapsed: panes().filter((p) => p.classList.contains("folded")).map((p) => p.dataset.pane),
  });
  let timer;
  function save() {
    clearTimeout(timer);
    timer = setTimeout(() => fetch(URL_, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state()) }).catch(() => {}), 250);
  }
  function apply(l) {
    const byId = Object.fromEntries(panes().map((p) => [p.dataset.pane, p]));
    // saved tiles in their saved order; a tile added to the page later (not in the saved order) stays on top
    (l.order || []).forEach((id) => byId[id] && main.appendChild(byId[id]));
    panes().forEach((p) => {
      p.classList.toggle("half", (l.half || DEFAULT.half).includes(p.dataset.pane));
      p.classList.toggle("folded", (l.collapsed || []).includes(p.dataset.pane));
    });
  }
  fetch(URL_).then((r) => r.json()).then((l) => { if (l && l.order) apply(l); }).catch(() => {})
    .finally(() => {
      main.classList.add("ready");
      // charts drawn before the saved widths were applied measure again
      requestAnimationFrame(() => dispatchEvent(new Event("resize")));
      setTimeout(() => dispatchEvent(new Event("resize")), 600);
    });
  document.getElementById("layoutReset")?.addEventListener("click", () => {
    animate(() => apply({ order: DEFAULT.order, half: DEFAULT.half, collapsed: [] }));
    fetch(URL_, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reset: true }) });
  });
})();
