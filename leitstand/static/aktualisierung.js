// Die Freigabe kommt erst, wenn beide Webdienste nach dem Neustart antworten.
(() => {
  const loaded = performance.timeOrigin;
  const editable = 'input:not([type=button]):not([type=submit]), textarea, select, [contenteditable=true]';
  let edited = false;
  const imRahmen = window.parent !== window;      // Finanzen im Leitstand: Er lädt neu, wir melden nur Eingaben
  const remember = event => {
    if (!event.target.closest(editable)) return;
    edited = true;
    if (imRahmen) window.parent.postMessage({typ: 'eingabe'}, `http://${location.hostname}:${Number(location.port) + 787}`);
  };
  document.addEventListener('input', remember, true);
  document.addEventListener('change', remember, true);
  addEventListener('eingabe-im-rahmen', () => { edited = true; });
  if (imRahmen) return;

  async function check() {
    try {
      const response = await fetch('/ablage-version', {cache: 'no-store'});
      if (response.ok && Number(await response.text()) > loaded) {
        if (!edited && !document.activeElement?.closest(editable)) {
          location.reload();
          return;
        }
        const english = document.documentElement.lang === 'en';
        const notice = document.createElement('aside');
        notice.setAttribute('role', 'status');
        notice.style.cssText = 'position:fixed;bottom:1rem;left:1rem;z-index:99999;padding:12px;border:1px solid GrayText;background:Canvas;color:CanvasText;border-radius:8px';
        notice.append(english ? 'Update ready. Finish your input first. ' : 'Update bereit. Eingabe zuerst abschließen. ');
        const button = document.createElement('button');
        button.textContent = english ? 'Reload page' : 'Seite neu laden';
        button.onclick = () => location.reload();
        notice.append(button);
        document.body.append(notice);
        return;
      }
    } catch {
      // Während des Neustarts kann die Verbindung kurz ausfallen.
    }
    setTimeout(check, 3000);
  }
  check();
})();
