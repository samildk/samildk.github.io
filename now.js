fetch('data/now.json', {cache: 'no-cache'}).then(r => r.json()).then(data => {
  const box = document.querySelector('#now .grid');
  const el = (tag, cls, text) => { const e = document.createElement(tag); e.className = cls; if (text) e.textContent = text; return e; };
  ['book', 'film', 'playing'].forEach(k => {
    const d = data[k];
    if (!d) return;
    const a = el('a', 'card');
    if (/^https:/.test(d.link)) a.href = d.link;
    if (/^https:/.test(d.image)) { const i = el('img', ''); i.src = d.image; i.alt = ''; a.append(i); }
    const t = el('div', '');
    t.append(el('small', '', d.label), el('strong', '', d.title), el('span', '', d.by));
    a.append(t);
    box.append(a);
  });
  document.getElementById('now').hidden = !box.children.length;
}).catch(() => {});
