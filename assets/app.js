/* TT Bench app: all product data lives in data/catalog.json.
   This file only holds behaviour; see docs/MAINTAINING.md for the data format. */
const { createApp, ref, computed, watch, nextTick, onMounted, onBeforeUnmount } = Vue;

const DATA_URL = 'data/catalog.json';
const THEME_KEY = 'ttb-theme';

function store(key, val) {
  try { if (val === undefined) return localStorage.getItem(key); localStorage.setItem(key, val); } catch (e) { return null; }
}

/* Bench score = weighted share of each spec's max, 0–100 */
function scoreItems(cats) {
  Object.values(cats).forEach(cat => {
    const totalW = cat.specs.reduce((a, s) => a + s.w, 0);
    cat.items.forEach(it => {
      const acc = cat.specs.reduce((a, s) => a + Math.min((Number(it[s.key]) || 0) / s.max, 1) * s.w, 0);
      it.score = Math.round((acc / totalW) * 100);
    });
  });
}

function utm(url, link, product, category) {
  const sep = url.includes('?') ? '&' : '?';
  return url + sep + [
    'utm_source=ttbench',
    'utm_medium=affiliate',
    'utm_campaign=' + encodeURIComponent(category),
    'utm_content=' + encodeURIComponent(product.id),
    'utm_term=' + encodeURIComponent(link.name.toLowerCase().replace(/\s+/g, '-'))
  ].join('&');
}

function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  return { cat: p.get('cat'), item: p.get('item') };
}

createApp({
  setup() {
    const ready = ref(false);
    const loadError = ref('');
    const cats = ref({});
    const meta = ref({});
    const activeCat = ref('rubbers');
    const query = ref('');
    const sortBy = ref('score');
    const filters = ref({});
    const onlyVideos = ref(false);
    const onlyBuy = ref(false);
    const selected = ref([]);
    const showCompare = ref(false);
    const detailItem = ref(null);
    const playing = ref(null);
    const brokenImg = ref({});
    const copied = ref(false);

    /* ----- theme ----- */
    const themeModes = [
      { key: 'auto', label: 'Match system', icon: 'auto' },
      { key: 'light', label: 'Light', icon: 'sun' },
      { key: 'dark', label: 'Dark', icon: 'moon' }
    ];
    const saved = store(THEME_KEY);
    const theme = ref(saved === 'light' || saved === 'dark' ? saved : 'auto');
    function setTheme(mode) {
      theme.value = mode;
      if (mode === 'auto') delete document.documentElement.dataset.theme;
      else document.documentElement.dataset.theme = mode;
      store(THEME_KEY, mode);
    }

    /* ----- data ----- */
    async function load() {
      try {
        const res = await fetch(DATA_URL, { cache: 'no-cache' });
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const json = await res.json();
        scoreItems(json.categories);
        cats.value = json.categories;
        meta.value = json.meta || {};
        const h = readHash();
        if (h.cat && json.categories[h.cat]) activeCat.value = h.cat;
        else activeCat.value = Object.keys(json.categories)[0];
        ready.value = true;
        if (h.item) {
          const it = cat.value.items.find(x => x.id === h.item);
          if (it) openDetail(it);
        }
      } catch (e) {
        loadError.value = e.message || String(e);
      }
    }

    const cat = computed(() => cats.value[activeCat.value] || { items: [], specs: [], filters: [], badges: [], extra: [], label: '' });
    const allItems = computed(() => Object.values(cats.value).flatMap(c => c.items));
    const totalItems = computed(() => allItems.value.length);
    const totalVideos = computed(() => allItems.value.reduce((a, it) => a + (it.videos ? it.videos.length : 0), 0));

    /* ----- url state ----- */
    function syncHash() {
      const p = new URLSearchParams();
      p.set('cat', activeCat.value);
      if (detailItem.value) p.set('item', detailItem.value.id);
      history.replaceState(null, '', '#' + p.toString());
    }

    function switchCat(key) {
      activeCat.value = key;
      query.value = '';
      filters.value = {};
      onlyVideos.value = false;
      onlyBuy.value = false;
      selected.value = [];
      showCompare.value = false;
      detailItem.value = null;
      syncHash();
    }
    function setFilter(key, val) { filters.value = { ...filters.value, [key]: val }; }
    function resetFilters() { query.value = ''; filters.value = {}; onlyVideos.value = false; onlyBuy.value = false; }
    const hasActiveFilters = computed(() => !!query.value || onlyVideos.value || onlyBuy.value || Object.values(filters.value).some(Boolean));

    const filtered = computed(() => {
      const q = query.value.trim().toLowerCase();
      const list = cat.value.items.filter(r => {
        if (q && !(r.brand + ' ' + r.model).toLowerCase().includes(q)) return false;
        if (onlyVideos.value && !(r.videos && r.videos.length)) return false;
        if (onlyBuy.value && !(r.buy && r.buy.length)) return false;
        for (const fg of cat.value.filters) {
          const sel = filters.value[fg.key];
          if (sel && r[fg.key] !== sel) return false;
        }
        return true;
      });
      const s = sortBy.value;
      return [...list].sort((a, b) => {
        if (s === 'score') return b.score - a.score;
        if (s === 'priceAsc') return a.price - b.price;
        if (s === 'priceDesc') return b.price - a.price;
        return (a.brand + a.model).localeCompare(b.brand + b.model);
      });
    });

    /* ----- compare ----- */
    const selectedItems = computed(() => selected.value.map(id => cat.value.items.find(r => r.id === id)).filter(Boolean));
    function toggleCompare(id) {
      const i = selected.value.indexOf(id);
      if (i >= 0) selected.value.splice(i, 1);
      else if (selected.value.length < 3) selected.value.push(id);
    }
    const isSelected = id => selected.value.includes(id);
    const isBestHigh = (r, key) => selectedItems.value.length > 1 && r[key] === Math.max(...selectedItems.value.map(x => x[key]));
    const isBestLow = (r, key) => selectedItems.value.length > 1 && r[key] === Math.min(...selectedItems.value.map(x => x[key]));

    /* ----- detail ----- */
    const detailLinks = computed(() => (detailItem.value && detailItem.value.buy ? detailItem.value.buy.slice(0, 5) : []));
    function openDetail(item) { detailItem.value = item; playing.value = null; copied.value = false; syncHash(); }
    function closeDetail() { detailItem.value = null; playing.value = null; syncHash(); }
    function playVideo(v) {
      playing.value = v.id;
      trackEvent('review_video_play', { video_id: v.id, product_id: detailItem.value && detailItem.value.id });
    }
    async function copyLink() {
      try { await navigator.clipboard.writeText(location.href); copied.value = true; setTimeout(() => { copied.value = false; }, 1800); } catch (e) { /* clipboard blocked */ }
    }
    function buildLink(link, product) { return utm(link.url, link, product, activeCat.value); }
    function trackEvent(name, data) {
      try { if (window.umami) window.umami.track(name, data); } catch (e) { /* analytics is optional */ }
    }
    function trackClick(link, product) {
      trackEvent('affiliate_click', {
        retailer: link.name,
        product_id: product.id,
        product_name: product.brand + ' ' + product.model,
        product_category: activeCat.value,
        product_price_usd: product.price,
        bench_score: product.score
      });
    }
    function markBroken(id) { brokenImg.value = { ...brokenImg.value, [id]: true }; }

    /* ----- formatting ----- */
    const pct = (v, max) => Math.min(100, Math.round((v / max) * 100)) + '%';
    const fmtSpec = (v, s) => s.raw ? v + (s.unit ? ' ' + s.unit : '') : (s.unit ? v + ' ' + s.unit : v + '/' + s.max);
    const itemBadges = r => (cat.value.badges || []).map(k => r[k]).filter(Boolean).filter((v, i, a) => a.indexOf(v) === i);
    const fmtDate = d => {
      if (!d) return '';
      const dt = new Date(d + 'T00:00:00');
      return isNaN(dt) ? d : dt.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
    };

    /* ----- keyboard & lifecycle ----- */
    function onKey(e) {
      if (e.key !== 'Escape') return;
      if (detailItem.value) closeDetail();
      else if (showCompare.value) showCompare.value = false;
    }
    watch([detailItem, showCompare], ([d, c]) => { document.body.style.overflow = d || c ? 'hidden' : ''; });

    /* Keep the feedback widget's floating button above the compare tray.
       Styles set on the widget's host element override its own default offset. */
    function liftFeedbackButton() {
      nextTick(() => {
        const host = document.querySelector('[data-app-feedback]');
        if (!host) return;
        const tray = document.querySelector('.tray');
        if (tray) host.style.setProperty('--offset', Math.round(window.innerHeight - tray.getBoundingClientRect().top + 12) + 'px');
        else host.style.removeProperty('--offset');
      });
    }
    watch([() => selected.value.length, showCompare], liftFeedbackButton);
    window.addEventListener('resize', liftFeedbackButton);
    function onHash() {
      if (!ready.value) return;
      const h = readHash();
      if (h.cat && cats.value[h.cat] && h.cat !== activeCat.value) switchCat(h.cat);
      const it = h.item ? cat.value.items.find(x => x.id === h.item) : null;
      if (it && (!detailItem.value || detailItem.value.id !== it.id)) openDetail(it);
      if (!h.item && detailItem.value) closeDetail();
    }
    onMounted(() => { load(); window.addEventListener('keydown', onKey); window.addEventListener('hashchange', onHash); });
    onBeforeUnmount(() => { window.removeEventListener('keydown', onKey); window.removeEventListener('hashchange', onHash); });

    return {
      ready, loadError, cats, meta, activeCat, cat, totalItems, totalVideos,
      query, sortBy, filters, onlyVideos, onlyBuy, hasActiveFilters, filtered,
      selected, selectedItems, showCompare, detailItem, detailLinks, playing, brokenImg, copied,
      themeModes, theme, setTheme,
      switchCat, setFilter, resetFilters, toggleCompare, isSelected, isBestHigh, isBestLow,
      openDetail, closeDetail, playVideo, copyLink, buildLink, trackClick, markBroken,
      pct, fmtSpec, itemBadges, fmtDate
    };
  }
}).mount('#app');
