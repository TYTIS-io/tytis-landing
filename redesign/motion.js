// Scroll motion, both directions. Without this file, or with Reduce Motion on, the page is simply still.
(() => {
  const root = document.documentElement;
  const header = document.querySelector('header');
  addEventListener('scroll', () => header.classList.toggle('tight', scrollY > 24), { passive: true });
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || !('IntersectionObserver' in window)) return;
  root.classList.add('motion');

  // Yearly loss counts up each time it comes into view, until someone uses the sliders.
  const loss = document.querySelector('[data-text="lossText"]');
  let frame = 0, total = '', touched = false;
  function countUp() {
    if (touched || total) return;
    total = loss.textContent;
    const end = Number(total.replace(/[^0-9]/g, '')), t0 = performance.now();
    const step = (now) => {
      const p = Math.min(Math.max(now - t0, 0) / 900, 1), eased = 1 - (1 - p) ** 3;
      if (p === 1) return stopCount();
      loss.textContent = '$' + Math.round(end * eased).toLocaleString('en-US');
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
  }
  function stopCount() {
    cancelAnimationFrame(frame);
    if (total) loss.textContent = total;
    total = '';
  }
  document.addEventListener('input', (e) => {
    if (e.target.type === 'range' && !touched) { touched = true; stopCount(); }
  }, true);

  // Each block eases in when it enters and out when it leaves, from the side it came from.
  const blocks = new IntersectionObserver((entries) => entries.forEach((e) => {
    const el = e.target;
    if (!e.isIntersecting) el.classList.toggle('above', e.boundingClientRect.top < innerHeight / 2);
    el.classList.toggle('in', e.isIntersecting);
    if (el.contains(loss)) e.isIntersecting ? countUp() : stopCount();
  }), { rootMargin: '-72px 0px -10% 0px', threshold: 0.05 });

  const sections = [...document.querySelectorAll('main > section')];
  sections.slice(1).forEach((section) => {
    const one = section.children.length === 1 && section.firstElementChild;
    [...(one || section).children].flatMap((b) =>
      getComputedStyle(b).flexWrap === 'wrap' && b.children.length > 1 ? [...b.children] : [b]
    ).forEach((b, i) => {
      b.classList.add('rise');
      b.style.setProperty('--wait', Math.min(i, 3) * 80 + 'ms');
      blocks.observe(b);
    });
  });

  // The example visit replays whenever its card comes back into view.
  const visit = document.querySelector('.step').parentElement;
  visit.classList.add('visit');
  new IntersectionObserver(([e]) => visit.classList.toggle('play', e.isIntersecting), { threshold: 0.25 }).observe(visit);
})();
