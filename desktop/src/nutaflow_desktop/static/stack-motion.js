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
        {scale:'1'}, {scale:'.98', offset:.35}, {scale:'1'},
      ], 160);
    }
    doc.addEventListener('pointerdown', event => {
      if (event.isPrimary && event.button === 0) press(event);
    }, true);
    doc.addEventListener('click', event => {
      if (event.detail === 0) press(event); // keyboard or assistive activation
    }, true);

    function reveal(node) {
      play(node, [{opacity:0,translate:'0 -4px'}, {opacity:1,translate:'0 0'}], 190);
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

  /* Theme change: the new palette spreads from the switch over the whole window, with a soft edge.
     Webviews without view transitions let all colours drift over together. */
  const spread = 1250, solid = .72;
  let drift = 0;
  function wipe(apply, from) {
    const root = document.documentElement;
    if (calm() || document.hidden) return apply();
    if (!document.startViewTransition) {
      clearTimeout(drift);
      root.classList.add('theme-drift');
      apply();
      drift = setTimeout(() => root.classList.remove('theme-drift'), 900);
      return;
    }
    // A control inside a closed menu has a box in WebKit, but nobody clicked it there.
    const box = [from, document.querySelector('.side-mode')].filter(node => node?.checkVisibility?.() ?? node)
      .map(node => node.getBoundingClientRect()).find(rect => rect.width);
    const x = box ? box.left + box.width / 2 : innerWidth / 2, y = box ? box.top + box.height / 2 : 0;
    const reach = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    // The mask fades out from `solid` to its rim, so it has to grow past the farthest corner.
    const size = Math.ceil(2 * reach / solid);
    root.classList.add('theme-wipe');
    const change = document.startViewTransition(apply);
    change.ready.then(() => root.animate(
      {maskSize: ['0px 0px', `${size}px ${size}px`], maskPosition: [`${x}px ${y}px`, `${x - size / 2}px ${y - size / 2}px`]},
      {duration: spread, easing: 'cubic-bezier(.45,0,.35,1)', fill: 'both', pseudoElement: '::view-transition-new(root)'},
    )).catch(() => {});
    change.finished.catch(() => {}).finally(() => root.classList.remove('theme-wipe'));
  }

  /* The next page of a tool settles in below its head. */
  function enter(...nodes) {
    if (calm()) return;
    nodes.filter(Boolean).forEach((node, i) => node.animate(
      [{opacity: 0, translate: '0 10px'}, {opacity: 1, translate: '0 0'}],
      {duration: 280, delay: i * 45, easing: ease, fill: 'backwards'}));
  }
  /* Open or close a block in the flow by its height. */
  function unfold(node, open) {
    node.hidden = false;
    if (calm()) { node.hidden = !open; return; }
    const full = {height: node.scrollHeight + 'px', opacity: 1}, none = {height: 0, opacity: 0};
    node.style.overflow = 'hidden';
    node.getAnimations().forEach(effect => effect.cancel());
    node.animate(open ? [none, full] : [full, none], {duration: 220, easing: ease}).finished.then(() => {
      node.style.overflow = '';
      node.hidden = !open;
    }, () => {});
  }

  /* A packet runs along the top edge while the app waits for an answer. Short requests stay quiet. */
  const line = document.createElement('div');
  line.className = 'busy-line';
  line.setAttribute('aria-hidden', 'true');
  let waiting = 0, wait = 0;
  const request = window.fetch;
  window.fetch = function (...args) {
    if (!waiting++) wait = setTimeout(() => { document.body?.append(line); line.classList.add('is-on'); }, 450);
    return request.apply(this, args).finally(() => {
      if (--waiting) return;
      clearTimeout(wait);
      line.classList.remove('is-on');
    });
  };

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

  window.StackMotion = {calm, wire, wipe, enter, unfold, decode, odometer, toast, collapse, sortable, swipe};
})();
