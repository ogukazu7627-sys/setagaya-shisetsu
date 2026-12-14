// オープニング（約5秒）: このサイトで何が見えるかを、3つの場面で見せる。
// - 出すのは、ホームを開いたときだけ。同じタブでは1回だけ（施設のページへの直リンクや、読み込み直しでは出さない）
// - 「動きを減らす」設定の人には出さない
// - 出ているあいだはスクロールを止める。「スキップ」・Esc でいつでも閉じられる
// - URL の末尾に ?opening=1 を付けると、いつでも出る（確認用）
// 絵と文は index.html、動きは styles.css の「オープニング」。ここは、出すかどうかと、終わらせ方だけを決める。
(function () {
  const root = document.documentElement;
  const KEY = 'shisetsu-opening';
  const SHOW_MS = 4500;      // ここまで見せて
  const LEAVE_MS = 550;      // 上へ引きあげる（合わせて約5秒）
  const home = /^(#\/?(\d{4}\/?)?)?$/.test(location.hash);
  const force = /[?&]opening=1(&|$)/.test(location.search);
  const calm = !!window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  let seen = false;
  try { seen = sessionStorage.getItem(KEY) === '1'; } catch (e) { /* 保存できない環境では毎回出る */ }
  if (!force && (!home || seen || calm)) return;

  root.classList.add('opening');
  try { sessionStorage.setItem(KEY, '1'); } catch (e) { /* 同上 */ }

  let done = false;
  let behind = [];
  function finish() {
    if (done) return;
    done = true;
    clearTimeout(timer);
    document.removeEventListener('keydown', onKey);
    root.classList.add('opening-leave');
    setTimeout(() => {
      root.classList.remove('opening', 'opening-leave');
      behind.forEach((el) => { el.inert = false; });
      const el = document.getElementById('opening');
      if (el) el.remove();
    }, LEAVE_MS);
  }
  function onKey(e) { if (e.key === 'Escape') finish(); }
  const timer = setTimeout(finish, SHOW_MS);
  document.addEventListener('keydown', onKey);
  document.addEventListener('DOMContentLoaded', () => {
    const el = document.getElementById('opening');
    if (!el) { finish(); return; }
    // うしろのページへ Tab キーで入れないようにする
    behind = [...document.body.children].filter((n) => n !== el && n.tagName !== 'SCRIPT');
    if (!done) behind.forEach((n) => { n.inert = true; });
    // 絵はサイトと同じもの（art.js）を使う。施設の種類のアイコンと、吹き出しの顔
    const Art = window.Art;
    if (Art) {
      const kinds = el.querySelector('.op-kinds');
      if (kinds) kinds.innerHTML = ['library', 'hall', 'welfare', 'culture', 'center', 'sports', 'health', 'town']
        .map((c, i) => `<span style="--i:${i}">${Art.icon(c, 56)}</span>`).join('');
      el.querySelectorAll('[data-face]').forEach((n) => { n.innerHTML = Art.face(n.dataset.face); });
    }
    const skip = el.querySelector('.op-skip');
    if (skip) skip.addEventListener('click', finish);
  });
})();
