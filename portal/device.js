'use strict';
const $ = id => document.getElementById(id);
const root = new URL('../', location.href);
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
let pages, targets, storageKey, results = [], running = false, stop = false;
let persistent = true;

function inspect(frame, page) {
  const doc = frame.contentDocument;
  const view = frame.contentWindow;
  const all = selector => [...doc.querySelectorAll(selector)];
  const find = selector => doc.querySelector(selector);
  const width = doc.documentElement.clientWidth;
  const errors = new Set();
  const fail = message => errors.add(message);
  if (width > document.documentElement.clientWidth + 2 ||
      doc.documentElement.scrollWidth > width + 2) fail('Page wider than screen');
  if (!find('article h1') || !find('.course-home') || !find('.tutorial-home') ||
      !find('.md-sidebar--primary a') || !find('.md-search__input')) fail('Navigation or heading missing');
  const credit = find('[data-author-credit]');
  if (all('[data-author-credit]').length !== 1 || !credit?.offsetHeight ||
      credit.textContent !== 'Author and Maintainer — Surendra Samant' ||
      find('a[data-rights]')?.href !== new URL('copyright.html', root).href)
    fail('Author credit or copyright link missing');
  const menu = find('.md-header label[for="__drawer"]');
  const drawer = find('#__drawer');
  if (menu && drawer && menu.offsetWidth) {
    menu.click();
    if (!drawer.checked) fail('Menu did not open');
    find('label.md-overlay')?.click();
    if (drawer.checked) fail('Menu did not close');
  } else if (!find('.md-sidebar--primary')?.offsetWidth) fail('No course navigation');
  const tables = all('article table');
  const code = all('article pre:not(.mermaid)');
  const diagrams = all('article div.mermaid');
  if (tables.length !== page.tables || code.length !== page.code ||
      diagrams.length !== page.diagrams) fail('Content count mismatch');
  for (const element of [...tables, ...code, ...diagrams]) {
    if (element.closest('details:not([open])')) continue;
    const box = element.getBoundingClientRect();
    if (!box.width || !box.height) fail('Empty content');
    if (box.left < -2 || box.right > width + 2) {
      let parent = element.parentElement;
      while (parent && !['auto','scroll'].includes(view.getComputedStyle(parent).overflowX)) {
        parent = parent.parentElement;
      }
      if (!parent) fail('Clipped ' + element.tagName);
    }
  }
  for (const el of all('article pre code, .md-typeset__scrollwrap, .diagram-scroll')) {
    if (el.clientWidth && el.scrollWidth > el.clientWidth + 2) {
      const start = el.scrollLeft;
      el.scrollLeft = 12;
      if (!el.scrollLeft) fail('Horizontal scrolling unavailable');
      el.scrollLeft = start;
    }
  }
  const links = all('a[href]');
  for (const link of links) {
    const address = new URL(link.getAttribute('href'), doc.baseURI);
    if (address.protocol === 'javascript:' || !link.getAttribute('href')) fail('Invalid link');
    if (address.origin !== root.origin) continue;
    if (address.pathname.startsWith(root.pathname) && !targets.has(address.pathname)) {
      fail('Missing destination ' + address.pathname);
    }
    if (address.pathname === view.location.pathname && address.hash &&
        !doc.getElementById(decodeURIComponent(address.hash.slice(1)))) fail('Missing ' + address.hash);
  }
  return {width, tables:tables.length, code:code.length, diagrams:diagrams.length,
          links:links.length, errors:[...errors]};
}

async function check(page) {
  const frame = document.createElement('iframe');
  frame.title = 'Current tutorial page';
  frame.tabIndex = -1;
  const destination = new URL(page.path, root);
  if (destination.origin !== root.origin || !destination.pathname.startsWith(root.pathname)) {
    throw Error('Invalid route');
  }
  frame.src = destination.href;
  $('preview').replaceChildren(frame);
  try {
    const until = Date.now() + 45000;
    while (Date.now() < until) {
      const doc = frame.contentDocument;
      if (doc?.readyState === 'complete' && doc.querySelector('.chapter-trail') &&
          doc.querySelectorAll('article div.mermaid').length === page.diagrams) {
        await delay(200);
        return inspect(frame, page);
      }
      await delay(150);
    }
    throw Error('Page or diagram timed out');
  } finally {
    frame.remove();
  }
}

function update() {
  const finished = results.length === pages.length;
  const failed = results.filter(r => r.errors.length);
  $('count').textContent = results.length + ' of ' + pages.length + ' checked · ' + failed.length + ' flagged';
  $('bar').value = results.length;
  $('run').disabled = finished || (running && stop);
  $('run').textContent = finished ? 'Complete' : running ? (stop ? 'Pausing…' : 'Pause') :
    results.length ? 'Resume' : 'Start check';
  $('save').disabled = !results.length;
  $('reset').disabled = running || !results.length;
  $('status').textContent = finished ? 'Check complete. Save the report to review the results.' :
    running ? pages[results.length].path : results.length ? 'Paused. Resume to continue.' : 'Ready to start.';
  $('issues').textContent = (persistent ? '' : 'Storage unavailable. Save before leaving. ') +
    (failed.length ? 'Latest flag — ' + failed.at(-1).path + ' ' + failed.at(-1).errors.join(', ') : '');
}

$('run').onclick = async () => {
  if (running) { stop = true; update(); return; }
  running = true;
  stop = false;
  while (!stop && results.length < pages.length) {
    const page = pages[results.length];
    update();
    let data;
    try { data = await check(page); }
    catch (error) { data = {errors:[error.message]}; }
    results.push({path:page.path, ...data});
    try { localStorage.setItem(storageKey, JSON.stringify(results)); }
    catch { persistent = false; }
    if (document.hidden || !navigator.onLine) stop = true;
  }
  running = false;
  update();
};
document.addEventListener('visibilitychange', () => {
  if (document.hidden && running) stop = true;
});
$('reset').onclick = () => {
  if (!confirm('Clear the results saved in this browser?')) return;
  results = [];
  try { localStorage.removeItem(storageKey); } catch { persistent = false; }
  update();
};
$('save').onclick = () => {
  const report = {date:new Date().toISOString(), browser:navigator.userAgent,
    version:storageKey, total:pages.length, checked:results.length, results};
  const blob = new Blob([JSON.stringify(report, null, 2)], {type:'application/json'});
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = 'tutorial-device-check.json';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
};
async function init() {
  const response = await fetch('pages.json', {cache:'no-store'});
  if (!response.ok) throw Error('Page list unavailable');
  const manifest = await response.json();
  pages = manifest.pages;
  targets = new Set(manifest.targets.map(path => new URL(path, root).pathname));
  storageKey = 'tutorial-check-' + manifest.version;
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || '[]');
    if (Array.isArray(saved) && saved.every((r,i) => r.path === pages[i]?.path &&
        Array.isArray(r.errors))) results = saved;
  } catch { persistent = false; }
  $('bar').max = pages.length;
  for (const [name, path] of Object.entries(manifest.examples)) {
    const item = document.createElement('li');
    const link = document.createElement('a');
    link.href = new URL(path, root).href;
    link.textContent = name;
    item.append(link);
    $('manual').append(item);
  }
  update();
}
init().catch(() => { $('status').textContent = 'Unable to load the page list. Reload to retry.'; });
