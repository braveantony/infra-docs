// 點一下 Mermaid 圖：把圖複製到頁面最外層的全螢幕圖層，可捲動查看；點圖層或按 Esc 關閉
const CONTAINER = '.docusaurus-mermaid-container';

function close() {
  document.querySelectorAll('.mermaid-overlay').forEach((el) => el.remove());
  document.body.classList.remove('mermaid-zoom-open');
}

function open(container) {
  const svg = container.querySelector('svg');
  if (!svg) return;
  const overlay = document.createElement('div');
  overlay.className = 'mermaid-overlay';
  overlay.setAttribute('role', 'dialog');
  overlay.setAttribute('aria-label', '放大的圖（點一下或按 Esc 關閉）');
  const clone = svg.cloneNode(true);
  clone.removeAttribute('style');
  clone.removeAttribute('width');
  clone.removeAttribute('height');
  overlay.appendChild(clone);
  document.body.appendChild(overlay);
  document.body.classList.add('mermaid-zoom-open');
}

if (typeof window !== 'undefined') {
  document.addEventListener('click', (e) => {
    if (e.target.closest('.mermaid-overlay')) return close();
    const container = e.target.closest(CONTAINER);
    if (container) open(container);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') close();
  });
}

export function onRouteDidUpdate() {
  close();
}
