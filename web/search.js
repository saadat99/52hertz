'use strict';
const normalize = value => String(value || '').normalize('NFKC').replace(/ي/g, 'ی').replace(/ك/g, 'ک').replace(/[\u064B-\u065F\u0670\u0640]/g, '').replace(/[\u200c\u200d]/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase();
if (typeof module !== 'undefined') module.exports = {normalize};
if (typeof document !== 'undefined') {
  const query = document.getElementById('query');
  const year = document.getElementById('year');
  const results = document.getElementById('results');
  const status = document.getElementById('search-status');
  const more = document.getElementById('load-more');
  let data = [], matches = [], shown = 0, timer, ready = false;
  const faNumber = n => n.toLocaleString('fa-IR');
  function card(post) {
    const article = document.createElement('article');
    article.className = 'card';
    const meta = document.createElement('p');
    meta.className = 'card-meta';
    meta.textContent = post.date || 'تاریخ انتشار نامشخص';
    const heading = document.createElement('h2');
    const link = document.createElement('a');
    link.href = `posts/${post.id}.html`;
    link.textContent = post.title;
    heading.append(link);
    const excerpt = document.createElement('p');
    excerpt.className = 'excerpt';
    excerpt.textContent = post.excerpt;
    const read = document.createElement('a');
    read.className = 'read-link';
    read.href = link.getAttribute('href');
    read.textContent = 'خواندن نوشته ←';
    article.append(meta, heading, excerpt, read);
    return article;
  }
  function appendPage() {
    const next = matches.slice(shown, shown + 24);
    const fragment = document.createDocumentFragment();
    next.forEach(post => fragment.append(card(post)));
    results.append(fragment);
    shown += next.length;
    more.hidden = shown >= matches.length;
    status.textContent = `${faNumber(matches.length)} نتیجه · نمایش ${faNumber(shown)} نوشته`;
  }
  function search() {
    if (!ready) return;
    const terms = normalize(query.value).split(' ').filter(Boolean);
    matches = data.filter(post => (!year.value || post.year === year.value) && terms.every(term => post.searchable.includes(term)));
    if (terms.length) matches.sort((a,b) => terms.filter(t=>b.normalTitle.includes(t)).length - terms.filter(t=>a.normalTitle.includes(t)).length);
    results.replaceChildren();
    shown = 0;
    if (!matches.length) {
      const empty = document.createElement('p');
      empty.className = 'empty-state';
      empty.textContent = 'نوشته‌ای پیدا نشد. واژهٔ دیگری را امتحان کنید یا محدودیت سال را بردارید.';
      results.append(empty);
    }
    appendPage();
    const params = new URLSearchParams();
    if (query.value.trim()) params.set('q', query.value.trim());
    if (year.value) params.set('year', year.value);
    history.replaceState(null, '', location.pathname + (params.size ? '?' + params : ''));
  }
  const params = new URLSearchParams(location.search);
  query.value = params.get('q') || '';
  year.value = params.get('year') || '';
  query.addEventListener('input', () => {clearTimeout(timer); timer = setTimeout(search, 180);});
  year.addEventListener('change', search);
  more.addEventListener('click', appendPage);
  fetch('search-index.json').then(response => {
    if (!response.ok) throw new Error('Cannot load index');
    return response.json();
  }).then(posts => {
    data = posts.map(post => ({...post, normalTitle: normalize(post.title), searchable: normalize(post.title + ' ' + post.text + ' ' + post.tags.join(' '))}));
    ready = true;
    search();
  }).catch(() => {
    status.replaceChildren(document.createTextNode('جستجو بارگذاری نشد. '));
    const link = document.createElement('a');
    link.href = 'archive.html';
    link.textContent = 'فهرست کامل نوشته‌ها را ببینید.';
    status.append(link);
  });
}
