'use strict';
// Resizable split between the review pane and the AutoCAB advisor pane.
// render() rebuilds the workspace DOM, so everything is delegated from document.
(function() {
  const KEY = 'autocab.cab.sideWidth', STEP = 24, MIN = 320, DEFAULT = 440;
  const root = document.documentElement;
  const max = () => Math.max(MIN, Math.floor(window.innerWidth * 0.65));
  const clamp = width => Math.min(max(), Math.max(MIN, Math.round(width)));
  let current = DEFAULT;

  function apply(width, persist) {
    current = clamp(width);
    root.style.setProperty('--ac-side-w', current + 'px');
    document.querySelectorAll('.ac-resizer').forEach(handle => {
      handle.setAttribute('aria-valuemin', MIN);
      handle.setAttribute('aria-valuemax', max());
      handle.setAttribute('aria-valuenow', current);
    });
    if (persist) { try { localStorage.setItem(KEY, String(current)); } catch (err) { /* storage unavailable: keep in-memory width */ } }
  }

  try { const saved = Number(localStorage.getItem(KEY)); if (saved) current = saved; } catch (err) { /* ignore */ }
  apply(current, false);

  document.addEventListener('pointerdown', event => {
    const handle = event.target.closest('.ac-resizer');
    if (!handle || event.button !== 0) return;
    const split = handle.parentElement;
    event.preventDefault();
    handle.setPointerCapture(event.pointerId);
    handle.classList.add('dragging');
    document.body.classList.add('ac-resizing');
    const move = ev => apply(split.getBoundingClientRect().right - ev.clientX, false);
    const stop = () => {
      handle.classList.remove('dragging');
      document.body.classList.remove('ac-resizing');
      handle.removeEventListener('pointermove', move);
      handle.removeEventListener('pointerup', stop);
      handle.removeEventListener('pointercancel', stop);
      apply(current, true);
    };
    handle.addEventListener('pointermove', move);
    handle.addEventListener('pointerup', stop);
    handle.addEventListener('pointercancel', stop);
  });

  document.addEventListener('keydown', event => {
    if (!event.target.matches?.('.ac-resizer')) return;
    const next = {ArrowLeft: current + STEP, ArrowRight: current - STEP, Home: MIN, End: max()}[event.key];
    if (next === undefined) return;
    event.preventDefault();
    apply(next, true);
  });

  document.addEventListener('dblclick', event => { if (event.target.closest('.ac-resizer')) apply(DEFAULT, true); });
  document.addEventListener('focusin', event => { if (event.target.matches?.('.ac-resizer')) apply(current, false); });
  window.addEventListener('resize', () => apply(current, false));

  // Vertical resize for the criteria / log box (height shared by both views).
  const HKEY = 'autocab.cab.logHeight', HMIN = 100, HDEF = 220, HSTEP = 24;
  const hMax = () => Math.max(HMIN, Math.floor(window.innerHeight * 0.8));
  let logH = HDEF;
  function applyH(h, persist) {
    logH = Math.min(hMax(), Math.max(HMIN, Math.round(h)));
    root.style.setProperty('--ac-log-h', logH + 'px');
    document.querySelectorAll('.ac-vresizer').forEach(g => {
      g.setAttribute('aria-valuemin', HMIN); g.setAttribute('aria-valuemax', hMax()); g.setAttribute('aria-valuenow', logH);
    });
    if (persist) { try { localStorage.setItem(HKEY, String(logH)); } catch (err) { /* ignore */ } }
  }
  try { const saved = Number(localStorage.getItem(HKEY)); if (saved) logH = saved; } catch (err) { /* ignore */ }
  applyH(logH, false);

  document.addEventListener('pointerdown', event => {
    const grip = event.target.closest('.ac-vresizer');
    if (!grip || event.button !== 0) return;
    event.preventDefault();
    grip.setPointerCapture(event.pointerId);
    grip.classList.add('dragging');
    document.body.classList.add('ac-resizing-v');
    const startY = event.clientY, startH = logH;
    const move = ev => applyH(startH + ev.clientY - startY, false);
    const stop = () => {
      grip.classList.remove('dragging');
      document.body.classList.remove('ac-resizing-v');
      grip.removeEventListener('pointermove', move);
      grip.removeEventListener('pointerup', stop);
      grip.removeEventListener('pointercancel', stop);
      applyH(logH, true);
    };
    grip.addEventListener('pointermove', move);
    grip.addEventListener('pointerup', stop);
    grip.addEventListener('pointercancel', stop);
  });
  document.addEventListener('keydown', event => {
    if (!event.target.matches?.('.ac-vresizer')) return;
    const next = {ArrowUp: logH - HSTEP, ArrowDown: logH + HSTEP, Home: HMIN, End: hMax()}[event.key];
    if (next === undefined) return;
    event.preventDefault();
    applyH(next, true);
  });
  document.addEventListener('dblclick', event => { if (event.target.closest('.ac-vresizer')) applyH(HDEF, true); });
  document.addEventListener('focusin', event => { if (event.target.matches?.('.ac-vresizer')) applyH(logH, false); });
  window.addEventListener('resize', () => applyH(logH, false));
})();
