/* 書式と、くり返し使う部品 */
(function () {
  'use strict';

  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (n) => (n == null ? '—' : Number(n).toLocaleString('ja-JP'));

  // 金額を「1億2,345万円」のように読む（一覧や見出し用。表では円単位のまま出す）
  function yenShort(n) {
    if (n == null) return '—';
    const neg = n < 0;
    let v = Math.abs(n);
    let out;
    if (v >= 1e8) {
      const oku = Math.floor(v / 1e8);
      const man = Math.round((v % 1e8) / 1e4);
      out = oku.toLocaleString('ja-JP') + '億' + (man ? man.toLocaleString('ja-JP') + '万' : '') + '円';
    } else if (v >= 1e4) {
      out = Math.round(v / 1e4).toLocaleString('ja-JP') + '万円';
    } else {
      out = v.toLocaleString('ja-JP') + '円';
    }
    return (neg ? '−' : '') + out;
  }
  const yen = (n) => (n == null ? '—' : (n < 0 ? '−' : '') + Math.abs(n).toLocaleString('ja-JP') + '円');
  const pct = (a, b) => (a == null || !b ? null : Math.round((a / b) * 1000) / 10);
  const wareki = (y) => '令和' + (y - 2018) + '年度';
  const warekiShort = (y) => 'R' + (y - 2018);

  function dateJa(iso) {
    if (!iso) return '';
    const [y, m, d] = iso.split('-').map(Number);
    return `令和${y - 2018}年${m}月${d}日`;
  }
  // 指定期間が何年度から何年度までか（4月始まり）
  function fiscal(iso) {
    const [y, m] = iso.split('-').map(Number);
    return m >= 4 ? y : y - 1;
  }

  const GRADE = {
    S: '管理運営が良好で優れた取組み成果がある',
    A: '管理運営が良好である',
    B: '管理運営は概ね良好だが一部に課題がある',
    C: '管理運営に課題があり改善が必要である',
  };
  const GRADE_RULE = { S: '配点の80％以上', A: '配点の70％以上', B: '配点の60％以上', C: '配点の60％未満' };

  function stamp(g, cls) {
    if (!g) return `<span class="stamp none ${cls || ''}" title="この年度の評価はありません">—</span>`;
    return `<span class="stamp ${g} ${cls || ''}" role="img" aria-label="総合評価 ${g}（${GRADE[g]}）" data-tip="総合評価 ${g}：${GRADE[g]}">${g}</span>`;
  }

  function operatorKind(name) {
    if (!name) return 'その他';
    if (name.includes('運営協議会')) return '地域の運営協議会';
    if (name.includes('グループ')) return '共同事業体';
    const m = [['株式会社', '株式会社'], ['公益財団法人', '公益財団法人'], ['公益社団法人', '公益社団法人'], ['社会福祉法人', '社会福祉法人'], ['特定非営利活動法人', 'NPO法人'], ['労働者協同組合', '労働者協同組合']];
    for (const [k, v] of m) if (name.includes(k)) return v;
    return 'その他';
  }

  // 指定期間の帯。年度ごとに1こま（年度の途中から始まる・途中で終わるこまは、月数に合わせて短くする）。
  // いま見ている年度を黄色にする。両端には、実際の開始・終了の年月を書く
  const ym = (iso) => { const [y, m] = iso.split('-').map(Number); return `R${y - 2018}.${m}`; };
  function termBar(period, year) {
    if (!period) return '';
    const [sy, sm] = period[0].split('-').map(Number);
    const [ey, em] = period[1].split('-').map(Number);
    const a = fiscal(period[0]);
    const b = fiscal(period[1]);
    const monthsIn = (fy) => {
      const from = fy === a ? ((sm + 8) % 12) : 0;      // 4月=0 … 3月=11
      const to = fy === b ? ((em + 8) % 12) : 11;
      return Math.max(1, to - from + 1);
    };
    let cells = '';
    for (let y = a; y <= b; y++) {
      const cls = y < year ? 'done' : y === year ? 'now' : '';
      const m = monthsIn(y);
      cells += `<i class="${cls}" style="flex:${m}" data-tip="${wareki(y)}${m < 12 ? `（${m}か月）` : ''}"></i>`;
    }
    const total = (ey - sy) * 12 + (em - sm) + 1;
    const len = total % 12 === 0 ? `${total / 12}年間` : `${Math.floor(total / 12)}年${total % 12}か月`;
    const k = year - a + 1;
    const first = monthsIn(a) < 12 && year === a ? `（この年度は${monthsIn(a)}か月）` : '';
    const pos = k >= 1 && k <= b - a + 1 ? `${len}のうち ${k}年度め${first}` : len;
    return `<div class="term"><div class="term-bar" role="img" aria-label="指定期間 ${dateJa(period[0])}から${dateJa(period[1])}まで。${pos}">${cells}</div>
      <div class="term-cap"><span>${ym(period[0])}</span><span>${pos}</span><span>${ym(period[1])}</span></div></div>`;
  }

  // 原本の本文（見出し・段落・表）
  function renderBlocks(blocks) {
    if (!blocks || !blocks.length) return '';
    let html = '';
    for (const b of blocks) {
      if (b.t === 'h') html += `<h4 class="blk-h lv${b.lv}">${esc(b.x)}</h4>`;
      else if (b.t === 'p') html += `<p class="blk-p">${esc(b.x)}</p>`;
      else if (b.t === 'tb') html += renderTable(b);
      else if (b.t === 'g') html += renderGrid(b);
    }
    return html;
  }
  const isNum = (text) => text.length <= 14 && /^[▲△\-−－―]?[0-9０-９][0-9０-９,，.．]*[%％]?[件名人円回冊台点日年月]?$/.test(text.replace(/\s/g, ''));
  // 罫線のある表（マスごとに文字をまとめたもの）。せまい画面では横にスクロールできる
  function renderTable(t) {
    const n = t.w.length;
    const cols = t.w.map((w) => `<col style="width:${w}%">`).join('');
    const rows = t.rows.map((r, i) => {
      const tag = t.head && i === 0 ? 'th' : 'td';
      return '<tr>' + r.map((c) => {
        const lines = c.x.split('\n');
        const cls = lines.length === 1 && isNum(c.x) ? ' class="nw"' : '';
        return `<${tag}${c.cs > 1 ? ` colspan="${c.cs}"` : ''}${c.rs > 1 ? ` rowspan="${c.rs}"` : ''}${cls}>${lines.map(esc).join('<br>')}</${tag}>`;
      }).join('') + '</tr>';
    }).join('');
    const min = Math.min(980, Math.max(n >= 4 ? 520 : 300, n * 84));
    return `<div class="tbl"><div class="tbl-scroll" tabindex="0" role="region" aria-label="表（横にスクロールできます）"><table style="min-width:${min}px"><colgroup>${cols}</colgroup><tbody>${rows}</tbody></table></div></div>`;
  }
  function renderGrid(g) {
    const n = g.w.length;
    const cols = g.w.map((w) => `<col style="width:${w}%">`).join('');
    let rows = '';
    for (const r of g.rows) {
      let tds = '';
      let at = 0;
      for (const [c, span, text] of r.c) {
        if (c > at) tds += `<td colspan="${c - at}"></td>`;
        const sp = Math.min(span, n - c);
        tds += `<td${sp > 1 ? ` colspan="${sp}"` : ''}${isNum(text) ? ' class="nw"' : ''}>${esc(text)}</td>`;
        at = c + sp;
      }
      if (at < n) tds += `<td colspan="${n - at}"></td>`;
      rows += `<tr${r.g ? ' class="g"' : ''}>${tds}</tr>`;
    }
    const min = Math.max(320, Math.round(g.pt * 1.25));
    return `<div class="tbl loose${g.head ? ' has-head' : ''}"><div class="tbl-scroll" tabindex="0" role="region" aria-label="表（横にスクロールできます）"><table style="min-width:${Math.min(min, 980)}px"><colgroup>${cols}</colgroup><tbody>${rows}</tbody></table></div></div>`;
  }
  const blocksLength = (blocks) => (blocks || []).reduce((s, b) => s + (b.t === 'g' || b.t === 'tb' ? b.rows.length * 60 : (b.x || '').length), 0);

  // 長い本文は、はじめの部分だけ見せて「つづきを読む」
  let clipSeq = 0;
  function clip(html, long) {
    if (!long) return html;
    const id = 'clip' + ++clipSeq;
    return `<div class="clip" id="${id}">${html}</div><button type="button" class="btn ghost clip-btn" data-clip="${id}" aria-expanded="false">つづきを読む</button>`;
  }

  function secHead(eyebrow, title, extra) {
    return `<div class="sec-head"><div><span class="sec-eyebrow">${esc(eyebrow)}</span><h2>${title}</h2></div>${extra || ''}</div>`;
  }

  // ツールチップ（data-tip）
  function initTips() {
    const tip = document.getElementById('tip');
    let cur = null;
    const show = (el, x, y) => {
      tip.textContent = el.getAttribute('data-tip');
      tip.hidden = false;
      const r = tip.getBoundingClientRect();
      tip.style.left = Math.max(6, Math.min(window.innerWidth - r.width - 6, x - r.width / 2)) + 'px';
      tip.style.top = Math.max(6, y - r.height - 12) + 'px';
    };
    document.addEventListener('pointermove', (e) => {
      const el = e.target.closest && e.target.closest('[data-tip]');
      if (el) { cur = el; show(el, e.clientX, e.clientY); } else if (cur) { cur = null; tip.hidden = true; }
    });
    document.addEventListener('focusin', (e) => {
      const el = e.target.closest && e.target.closest('[data-tip]');
      if (el) { const r = el.getBoundingClientRect(); show(el, r.left + r.width / 2, r.top); }
    });
    document.addEventListener('focusout', () => { tip.hidden = true; });
    document.addEventListener('scroll', () => { tip.hidden = true; }, true);
  }

  // かな・全角をそろえて検索する
  const fold = (s) => String(s || '').normalize('NFKC').toLowerCase().replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60)).replace(/\s+/g, '');

  window.Lib = { esc, num, yen, yenShort, pct, wareki, warekiShort, dateJa, fiscal, GRADE, GRADE_RULE, stamp, operatorKind, termBar, renderBlocks, blocksLength, clip, secHead, initTips, fold };
})();
