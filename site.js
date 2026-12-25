// Shared by every page: text size, saved jobs, LINE sharing and reading aloud. Nothing here leaves the visitor's device.
const $ = id => document.getElementById(id);
const SITE = 'https://vachnet.github.io/jobs-60-plus-thailand/';

function el(tag, attrs = {}, ...children) {
  const n = Object.assign(document.createElement(tag), attrs);
  n.append(...children.filter(Boolean));
  return n;
}

// Material icons
const ICON = {
  place: 'M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z',
  time: 'M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8zm.5-13H11v6l5.25 3.15.75-1.23-4.5-2.67z',
  person: 'M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z',
  work: 'M20 6h-4V4c0-1.11-.89-2-2-2h-4c-1.11 0-2 .89-2 2v2H4c-1.11 0-1.99.89-1.99 2L2 19c0 1.11.89 2 2 2h16c1.11 0 2-.89 2-2V8c0-1.11-.89-2-2-2zm-6 0h-4V4h4v2z',
  open: 'M19 19H5V5h7V3H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7z',
  school: 'M5 13.18v4L12 21l7-3.82v-4L12 17l-7-3.82zM12 3L1 9l11 6 9-4.91V17h2V9L12 3z',
  heart: 'M16.5 3c-1.74 0-3.41.81-4.5 2.09C10.91 3.81 9.24 3 7.5 3 4.42 3 2 5.42 2 8.5c0 3.78 3.4 6.86 8.55 11.54L12 21.35l1.45-1.32C18.6 15.36 22 12.28 22 8.5 22 5.42 19.58 3 16.5 3zm-4.4 15.55-.1.1-.1-.1C7.14 14.24 4 11.39 4 8.5 4 6.5 5.5 5 7.5 5c1.54 0 3.04.99 3.57 2.36h1.87C13.46 5.99 14.96 5 16.5 5c2 0 3.5 1.5 3.5 3.5 0 2.89-3.14 5.74-7.9 10.05z',
  hearted: 'M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z',
  send: 'M2.01 21L23 12 2.01 3 2 10l15 2-15 2z',
};
function icon(name) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
  p.setAttribute('d', ICON[name]); s.append(p);
  return s;
}

const store = {  // private browsing can refuse storage; the page must still work
  get(key, fallback) { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* not remembered */ } },
};

function setSize(size) {
  document.documentElement.dataset.size = size;
  document.querySelectorAll('.sizes button').forEach(b => b.setAttribute('aria-pressed', b.value === size));
}
document.querySelectorAll('.sizes button').forEach(b => { b.onclick = () => { setSize(b.value); store.set('size', b.value); }; });
setSize(['1', '2', '3'].includes(store.get('size')) ? store.get('size') : '1');

const saved = store.get('saved', {});  // { job id: job title }
function saveButton(id, title, changed = () => {}) {
  const b = el('button', { type: 'button', className: 'btn save' });
  const paint = () => {
    b.replaceChildren(icon(saved[id] ? 'hearted' : 'heart'), saved[id] ? 'บันทึกแล้ว' : 'บันทึก');
    b.setAttribute('aria-pressed', !!saved[id]);
    b.setAttribute('aria-label', `${saved[id] ? 'เลิกบันทึก' : 'บันทึกงาน'} ${title}`);
  };
  b.onclick = () => { if (saved[id]) delete saved[id]; else saved[id] = title; store.set('saved', saved); paint(); changed(); };
  paint();
  return b;
}

const lineUrl = (id, title) => 'https://social-plugins.line.me/lineit/share?' + new URLSearchParams({ url: `${SITE}jobs/${id}.html`, text: `งานวัย 60+: ${title}` });

// Reading aloud needs a Thai voice on the device. Voices can arrive late, so buttons start hidden.
const voices = window.speechSynthesis;
const thaiVoice = () => voices?.getVoices().find(v => v.lang.replace('_', '-').startsWith('th'));
function showReaders() { if (thaiVoice()) document.querySelectorAll('.read').forEach(b => { b.hidden = false; }); }
voices?.addEventListener?.('voiceschanged', showReaders);
function readButton(text) {
  const b = el('button', { type: 'button', className: 'btn read', hidden: !thaiVoice() }, 'ฟังรายละเอียด');
  b.onclick = () => {
    const mine = b.textContent === 'หยุดฟัง';
    voices.cancel();
    document.querySelectorAll('.read').forEach(x => { x.textContent = 'ฟังรายละเอียด'; });
    if (mine) return;
    const u = Object.assign(new SpeechSynthesisUtterance(text), { lang: 'th-TH', voice: thaiVoice(), rate: 0.9 });
    u.onend = () => { b.textContent = 'ฟังรายละเอียด'; };
    b.textContent = 'หยุดฟัง';
    voices.speak(u);
  };
  return b;
}

// Job pages carry their buttons in the HTML as an empty slot.
const slot = document.querySelector('[data-job]');
if (slot) slot.append(saveButton(slot.dataset.job, slot.dataset.title), readButton(slot.dataset.read));
