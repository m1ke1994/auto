// Trusted progressive-enhancement fallback for generated reveal effects.
// Generated content is visible by default in CSS. If an optional motion
// controller leaves a meaningful node hidden, reveal only that node after a
// bounded settle period; never change page geometry or hide diagnostics.
export function installMotionFailsafe() {
  const reveal = (node) => {
    if (!(node instanceof HTMLElement)) return;
    const text = (node.innerText || node.getAttribute('aria-label') || '').trim();
    const hasMedia = !!node.querySelector('img,canvas,svg,video');
    if (!text && !hasMedia) return;
    const boundary = node.closest('[data-tn-motion]');
    const protectedScene = node.closest('[data-tn-carousel],[data-tn-story-chapter],[data-tn-model],[data-tn-scene="hero"]');
    const box = node.getBoundingClientRect();
    if (!protectedScene && node.matches('article')) {
      // Generated service/editorial rows may carry a decorative reveal
      // translate even when their measured box is still inside the viewport.
      node.style.setProperty('transform', 'none', 'important');
    }
    if (!protectedScene && (box.left < -1 || box.right > window.innerWidth + 1)) {
      // Reveal motion must never turn into page-level geometry failure. Keep
      // intentional carousel/story/model choreography intact, but neutralize
      // a semantic node translated outside the viewport by a late CSS/GSAP
      // tick.
      node.style.setProperty('transform', 'none', 'important');
    }
    if (node.dataset.tnMotionFallback === '1') return;
    let hidden = false;
    for (let current = node; current && current !== boundary; current = current.parentElement) {
      const style = getComputedStyle(current);
      if (style.display === 'none') return;
      if (style.visibility === 'hidden' || Number(style.opacity) < .05) hidden = true;
    }
    if (!hidden) return;
    for (let current = node; current && current !== boundary; current = current.parentElement) {
      current.dataset.tnMotionFallback = '1';
      // GSAP may re-apply a non-important inline value after the fallback
      // runs. Important is scoped to the repaired node and prevents a late
      // animation tick from hiding semantic content again.
      current.style.setProperty('opacity', '1', 'important');
      current.style.setProperty('transform', 'none', 'important');
      current.style.setProperty('visibility', 'visible', 'important');
      current.removeAttribute('aria-hidden');
      current.inert = false;
    }
  };
  const scan = (root = document) => {
    root.querySelectorAll?.('.motion,[data-tn-motion] .motion,[data-tn-motion] > *,[data-tn-motion] *,section[data-tn-section] article,section[data-tn-section] h1,section[data-tn-section] h2,section[data-tn-section] h3,section[data-tn-section] p,section[data-tn-section] a,section[data-tn-section] button').forEach(node => {
      // Do not require a non-zero box here: opacity/transform based motion
      // leaves layout measurable, while a late-rendered Vue node may briefly
      // have no box before its next paint. display:none is handled by reveal.
      reveal(node);
    });
  };
  const start = () => {
    scan();
    window.setTimeout(() => scan(), 1200);
    let remaining = 8;
    const retry = window.setInterval(() => {
      scan();
      if (--remaining <= 0) window.clearInterval(retry);
    }, 500);
    window.addEventListener('scroll', () => {
      // ScrollTrigger can write its hidden state in the same turn as the
      // scroll event. Re-scan the next paint and once more after layout settles.
      scan();
      window.requestAnimationFrame(() => scan());
      window.setTimeout(() => scan(), 80);
    }, { passive: true });
    // GSAP and similar controllers mutate inline style after mount. Observe
    // only the short startup window so this fallback remains bounded and
    // cannot become a permanent page-wide observer.
    const observer = new MutationObserver(() => scan());
    observer.observe(document.documentElement, {
      subtree: true,
      attributes: true,
      attributeFilter: ['style', 'class', 'aria-hidden', 'inert'],
    });
    window.setTimeout(() => observer.disconnect(), 30000);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
}
