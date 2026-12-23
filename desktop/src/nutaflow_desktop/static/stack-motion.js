/* Shared motion. Every effect reports a state change and is skipped with reduced motion. */
(() => {
  const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ease = 'cubic-bezier(.2,.8,.2,1)';

  // Animate individual scale/translate properties so tools can still position controls with transform.
  function wire(doc) {
    const running = new WeakMap();
    function play(node, frames, duration) {
      if (!node?.animate || calm()) return;
      running.get(node)?.cancel();
      const effect = node.animate(frames, {duration, easing:ease});
      running.set(node, effect);
    }
    function press(event) {
      const button = event.target.closest?.('button,summary,[role="button"],.stack-links a,.notice-actions a,.button');
      if (!button || button.matches(':disabled,[aria-disabled="true"],.unit-grip') || button.closest('svg')) return;
      play(button, [
        {scale:'1'}, {scale:'.96', offset:.23}, {scale:'1.012', offset:.72}, {scale:'1'},
      ], 245);
    }
    doc.addEventListener('pointerdown', event => {
      if (event.isPrimary && event.button === 0) press(event);
    }, true);
    doc.addEventListener('click', event => {
      if (event.detail === 0) press(event); // keyboard or assistive activation
    }, true);

    function reveal(node) {
      play(node, [{opacity:0,translate:'0 -6px'}, {opacity:1,translate:'0 0'}], 190);
    }
    doc.addEventListener('toggle', event => {
      const panel = event.target;
      if (!panel.open) return;
      if (panel.matches('dialog')) reveal(panel);
      if (panel.matches('details')) {
        for (const child of panel.children) {
          if (!child.matches('summary,script,style,[hidden]')) reveal(child);
        }
      }
    }, true);
    // Older tool menus use a class instead of a native disclosure.
    const watchMenus = () => {
      for (const menu of doc.querySelectorAll('.menu-wrap .menu')) {
        new MutationObserver(() => {
          if (menu.classList.contains('open')) reveal(menu);
        }).observe(menu, {attributes:true, attributeFilter:['class']});
      }
    };
    if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', watchMenus, {once:true});
    else watchMenus();
  }
  wire(document);

  // Draw the tree once when the edition is first shown or its decoration is restored.
  function trimTree() {
    const tree = document.querySelector('.edition-tree');
    if (!tree || calm() || document.documentElement.hasAttribute('data-grinch')) return;
    const outline = tree.querySelector('path');
    const length = outline.getTotalLength();
    outline.animate([
      {strokeDasharray:length, strokeDashoffset:length},
      {strokeDasharray:length, strokeDashoffset:0},
    ], {duration:520, easing:ease});
    tree.querySelectorAll('circle').forEach((lamp,index) => {
      lamp.animate([{opacity:0}, {opacity:1}], {delay:300+index*90, duration:160, fill:'backwards'});
    });
  }
  window.addEventListener('nutastack-shell-ready', trimTree, {once:true});
  window.addEventListener('nutastack-grinch-change', trimTree);

  /* Theme change: the new palette is drawn over the old one from the top edge down. */
  function wipe(apply) {
    const root = document.documentElement;
    if (calm() || !document.startViewTransition || document.hidden) return apply();
    root.classList.add('theme-wipe');
    const change = document.startViewTransition(apply);
    change.ready.then(() => root.animate(
      {clipPath: ['inset(0 0 100% 0)', 'inset(0 0 0 0)']},
      {duration: 480, easing: 'cubic-bezier(.6,0,.2,1)', pseudoElement: '::view-transition-new(root)'},
    )).catch(() => {});
    change.finished.catch(() => {}).finally(() => root.classList.remove('theme-wipe'));
  }

  /* Text settles from left to right. Screen readers get the final text immediately. */
  function decode(node, text) {
    clearInterval(node.decoding);
    node.textContent = text;
    if (calm()) return;
    const letters = [...text], signs = '01/<>=+#';
    let step = 0;
    node.setAttribute('aria-label', text);
    const draw = () => {
      if (step >= letters.length) {
        clearInterval(node.decoding);
        node.textContent = text;
        node.removeAttribute('aria-label');
        return;
      }
      node.textContent = letters.map((letter, i) =>
        i < step || letter === ' ' ? letter : signs[Math.floor(Math.random() * signs.length)]).join('');
      step += Math.max(.5, letters.length / 28);
    };
    draw();
    node.decoding = setInterval(draw, 28);
  }

  /* Number wheels. The plain value stays available as text. */
  function odometer(node, value) {
    const text = String(value);
    const old = [...node.querySelectorAll('.odo-reel')].map(reel => Number(reel.dataset.digit));
    const plain = document.createElement('span');
    plain.className = 'sr-only';
    plain.textContent = text;
    const wheels = document.createElement('span');
    wheels.className = 'odo';
    wheels.setAttribute('aria-hidden', 'true');
    const reels = [...text].map((digit, i) => {
      const reel = document.createElement('span');
      reel.className = 'odo-reel';
      reel.dataset.digit = digit;
      for (let n = 0; n < 10; n++) {
        const cell = document.createElement('span');
        cell.textContent = n;
        reel.append(cell);
      }
      reel.style.transform = `translateY(${-(old[i + old.length - text.length] || 0)}em)`;
      wheels.append(reel);
      return reel;
    });
    node.replaceChildren(plain, wheels);
    const turn = () => reels.forEach(reel => { reel.style.transform = `translateY(${-reel.dataset.digit}em)`; });
    if (calm()) turn();
    else requestAnimationFrame(() => requestAnimationFrame(turn));
  }

  /* Messages stack behind the newest one and fan out on hover, focus or tap. */
  const stack = document.createElement('div');
  stack.className = 'toast-stack';
  stack.setAttribute('role', 'status');
  stack.setAttribute('data-no-i18n', '');
  const live = [];
  let open = false;
  function layout() {
    let offset = 0;
    [...live].reverse().forEach((item, depth) => {
      const node = item.node;
      node.style.zIndex = String(100 - depth);
      node.style.transform = open || !depth
        ? `translateY(${-offset}px)` : `translateY(${-Math.min(depth, 3) * 9}px) scale(${1 - Math.min(depth, 3) * .04})`;
      node.classList.toggle('is-behind', !open && depth > 0);
      offset += node.offsetHeight + 8;
    });
  }
  function fan(next) {
    open = next;
    for (const item of live) open ? item.pause() : item.run();
    layout();
  }
  stack.addEventListener('pointerenter', () => fan(true));
  stack.addEventListener('pointerleave', () => fan(false));
  stack.addEventListener('focusin', () => fan(true));
  stack.addEventListener('focusout', event => { if (!stack.contains(event.relatedTarget)) fan(false); });

  function toast(text, {kind = 'ok', action, onAction, onExpire, time = 4500} = {}) {
    if (!stack.isConnected) document.body.append(stack);
    const node = document.createElement('div');
    node.className = 'toast';
    node.dataset.kind = kind;
    node.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9.5" pathLength="1"/>'
      + `<path pathLength="1" d="${kind === 'error' ? 'M12 7v6M12 16.4v.2' : 'M7.5 12.4l3 3 6-6.6'}"/></svg><span></span>`;
    node.querySelector('span').textContent = text;
    let timer = 0, left = time, since = 0, over = false;
    const item = {
      node,
      run() { if (over || timer) return; since = Date.now(); timer = setTimeout(() => close(true), left); },
      pause() { if (!timer) return; clearTimeout(timer); timer = 0; left = Math.max(1200, left - (Date.now() - since)); },
    };
    function close(expired) {
      if (over) return;
      over = true;
      clearTimeout(timer);
      live.splice(live.indexOf(item), 1);
      node.classList.add('is-leaving');
      setTimeout(() => { node.remove(); if (!live.length) open = false; }, calm() ? 0 : 180);
      layout();
      if (expired) onExpire?.();
    }
    if (action) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = action;
      button.onclick = () => { close(false); onAction?.(); };
      node.append(button);
    }
    live.push(item);
    stack.append(node);
    layout();
    if (!open) item.run();
    return {close};
  }

  /* A removed row gives its space back to the rows below. */
  async function collapse(node) {
    if (!calm()) {
      node.style.overflow = 'hidden';
      await node.animate([
        {height: node.offsetHeight + 'px', opacity: 1},
        {height: node.offsetHeight + 'px', opacity: 0, offset: .35},
        {height: 0, opacity: 0},
      ], {duration: 300, easing: ease}).finished.catch(() => {});
      node.style.overflow = '';
    }
    node.hidden = true;
  }

  /* Rows can be pulled out and put into another slot, by pointer or with the arrow keys. */
  function sortable(list, {handle, changed}) {
    const rows = () => [...list.children];
    function settle(move) {
      const before = new Map(rows().map(row => [row, row.getBoundingClientRect().top]));
      move();
      for (const [row, top] of before) {
        const delta = top - row.getBoundingClientRect().top;
        if (delta && !calm()) row.animate([{transform: `translateY(${delta}px)`}, {transform: 'none'}], {duration: 220, easing: ease});
      }
    }
    list.addEventListener('keydown', event => {
      const grip = event.target.closest(handle);
      const step = {ArrowUp: -1, ArrowDown: 1}[event.key];
      if (!grip || !step) return;
      event.preventDefault();
      const all = rows(), row = grip.closest('li'), other = all[all.indexOf(row) + step];
      if (!other) return;
      settle(() => step < 0 ? other.before(row) : other.after(row));
      grip.focus();
      changed();
    });
    list.addEventListener('pointerdown', event => {
      const grip = event.target.closest(handle);
      if (!grip || event.button) return;
      event.preventDefault();
      const row = grip.closest('li'), all = rows(), from = all.indexOf(row);
      const tops = all.map(item => item.offsetTop), size = row.offsetHeight;
      const start = event.clientY;
      let to = from;
      grip.focus({preventScroll: true});
      grip.setPointerCapture(event.pointerId);
      row.classList.add('is-lifted');
      list.classList.add('is-sorting');
      const move = e => {
        const last = all.length - 1;
        const y = Math.max(tops[0] - tops[from], Math.min(tops[last] - tops[from], e.clientY - start));
        row.style.transform = `translateY(${y}px)`;
        to = 0;
        all.forEach((item, i) => { if (Math.abs(tops[i] - tops[from] - y) < Math.abs(tops[to] - tops[from] - y)) to = i; });
        all.forEach((item, i) => {
          if (item === row) return;
          const shift = i > from && i <= to ? -size : i < from && i >= to ? size : 0;
          item.style.transform = shift ? `translateY(${shift}px)` : '';
        });
      };
      const end = e => {
        grip.removeEventListener('pointermove', move);
        grip.removeEventListener('pointerup', end);
        grip.removeEventListener('pointercancel', end);
        row.classList.remove('is-lifted');
        list.classList.remove('is-sorting');
        settle(() => {
          for (const item of all) item.style.transform = '';
          if (e.type === 'pointerup' && to !== from) to > from ? all[to].after(row) : all[to].before(row);
        });
        if (e.type === 'pointerup' && to !== from) changed();
      };
      grip.addEventListener('pointermove', move);
      grip.addEventListener('pointerup', end);
      grip.addEventListener('pointercancel', end);
    });
  }

  /* Drag a row to the left to reach its actions. A button offers the same without dragging. */
  function swipe(row, track, actions) {
    let x = 0, startX = 0, startY = 0, base = 0, active = false, pointer = null;
    const width = () => actions.offsetWidth;
    function set(next, animate = true) {
      x = Math.max(-width(), Math.min(0, next));
      track.classList.toggle('is-dragging', !animate);
      track.style.transform = x ? `translateX(${x}px)` : '';
    }
    function toggle(show = x === 0) {
      actions.inert = !show;
      row.classList.toggle('is-open', show);
      set(show ? -width() : 0);
      row.dispatchEvent(new CustomEvent('swipe', {detail: show}));
    }
    actions.inert = true;
    track.addEventListener('pointerdown', event => {
      if (event.button) return;
      pointer = event.pointerId; startX = event.clientX; startY = event.clientY; base = x; active = false;
    });
    track.addEventListener('pointermove', event => {
      if (event.pointerId !== pointer) return;
      const dx = event.clientX - startX;
      if (!active) {
        if (Math.abs(dx) < 8 || Math.abs(dx) < Math.abs(event.clientY - startY)) return;
        active = true;
        track.setPointerCapture(pointer);
      }
      set(base + dx, false);
    });
    const end = event => {
      if (event.pointerId !== pointer) return;
      pointer = null;
      if (!active) return;
      toggle(x < -width() / 2);
      // The click that follows a drag must not open the project.
      const stop = click => { click.stopPropagation(); click.preventDefault(); };
      track.addEventListener('click', stop, {capture: true, once: true});
      setTimeout(() => track.removeEventListener('click', stop, {capture: true}), 0);
    };
    track.addEventListener('pointerup', end);
    track.addEventListener('pointercancel', end);
    return toggle;
  }

  window.StackMotion = {calm, wire, wipe, decode, odometer, toast, collapse, sortable, swipe};
})();
