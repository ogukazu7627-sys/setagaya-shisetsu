/* せたがや しせつ図鑑 — 画面の組み立てとルーター
   #/<年度>/<ページ>…  例: #/2025/f/sharenado  #/2025/find?cat=library  #/about */
(function () {
  'use strict';
  const { esc, num, yen, yenShort, pct, wareki, warekiShort, dateJa, fiscal, GRADE, GRADE_RULE, stamp, operatorKind, termBar, renderBlocks, blocksLength, clip, secHead, fold } = window.Lib;
  const Art = window.Art;
  const app = document.getElementById('app');
  const state = { ix: null, year: null, cache: {}, cats: {}, byId: {} };

  // ---------------------------------------------------------------- ルーター
  function parseHash() {
    const h = location.hash.replace(/^#\/?/, '');
    const [path, qs] = h.split('?');
    const parts = path.split('/').filter(Boolean).map(decodeURIComponent);
    // 年度が URL にないときは、いま見ている年度（なければ前に見ていた年度、最新の年度）のままにする
    const known = (y) => state.ix.years.some((v) => v.year === y);
    let stored = null;
    try { stored = +sessionStorage.getItem('shisetsu-year'); } catch (e) { /* 使えなくてもよい */ }
    let year = state.year || (known(stored) ? stored : state.ix.years[state.ix.years.length - 1].year);
    if (/^\d{4}$/.test(parts[0])) {
      const y = +parts.shift();
      if (known(y)) year = y;
    }
    return { year, route: parts[0] || 'home', rest: parts.slice(1), q: new URLSearchParams(qs || '') };
  }
  const link = (path, year) => '#/' + (year || state.year) + (path ? '/' + path : '');
  const flink = (id, year) => link('f/' + id, year);

  function setChrome(r) {
    document.querySelectorAll('.site-nav a').forEach((a) => {
      const key = a.dataset.nav;
      const on = key === r.route || (key === 'find' && r.route === 'f') || (key === 'home' && r.route === 'home');
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      a.href = link(key === 'home' ? '' : key);
    });
    document.querySelector('.brand').href = link('');
    document.querySelectorAll('[data-about]').forEach((a) => { a.href = link('about'); });
    try { sessionStorage.setItem('shisetsu-year', String(state.year)); } catch (e) { /* 使えなくてもよい */ }
    const here = [r.route].concat(r.rest).join('/');
    const qs = r.q.toString();
    document.getElementById('yearSwitch').innerHTML = state.ix.years.map((y) =>
      `<a href="${link(r.route === 'home' ? '' : here, y.year)}${qs ? '?' + qs : ''}" aria-current="${y.year === state.year}">${warekiShort(y.year)}<span class="yl">（${y.wareki}）</span></a>`).join('');
    document.getElementById('railYear').textContent = wareki(state.year);
    document.querySelector('.site-nav').classList.remove('open');
    document.querySelector('.nav-toggle').setAttribute('aria-expanded', 'false');
  }

  let lastKey = null;
  async function render() {
    // 「#app」など、ページ内の移動のためのハッシュでは画面を作り直さない
    if (location.hash && !location.hash.startsWith('#/')) return;
    const r = parseHash();
    state.year = r.year;
    state.onResize = null;
    state.onScroll = null;
    setChrome(r);
    const key = r.route + '/' + r.rest.join('/');
    const samePage = key === lastKey;
    lastKey = key;
    try {
      if (r.route === 'home') home();
      else if (r.route === 'find') find(r);
      else if (r.route === 'f' && r.rest[0]) await facility(r.rest[0], r);
      else if (r.route === 'op') operators(r);
      else if (r.route === 'all') overview(r);
      else if (r.route === 'about') about();
      else notFound();
    } catch (e) {
      console.error(e);
      app.innerHTML = `<div class="wrap error"><h1>表示できませんでした</h1><p>${esc(e.message)}</p><p><a class="btn" href="${link('')}">ホームへ</a></p></div>`;
    }
    markTables();
    // ?go=<id> がついていれば、その章へ。なければ、ページが変わったときだけ先頭へ
    const go = r.q.get('go');
    const target = go && /^[\w-]+$/.test(go) ? document.getElementById(go) : null;
    if (target) requestAnimationFrame(() => target.scrollIntoView({ behavior: 'instant', block: 'start' }));
    else if (!samePage) { window.scrollTo(0, 0); }
  }
  // 横にはみ出す表に「横にスクロール」の印をつける（たたんだ中の表は、開いたときに測る）
  let tableWatch = null;
  function markTables() {
    if (!window.ResizeObserver) return;
    if (tableWatch) tableWatch.disconnect();
    tableWatch = new ResizeObserver((entries) => entries.forEach((en) => {
      const sc = en.target.classList.contains('tbl-scroll') ? en.target : en.target.parentElement;
      sc.parentElement.classList.toggle('scrolls', sc.scrollWidth > sc.clientWidth + 2);
    }));
    app.querySelectorAll('.tbl-scroll').forEach((sc) => {
      tableWatch.observe(sc);
      sc.addEventListener('scroll', () => sc.parentElement.classList.toggle('moved', sc.scrollLeft > 8), { passive: true });
    });
  }
  function notFound() {
    app.innerHTML = `<div class="wrap error"><h1>ページが見つかりません</h1><p><a class="btn" href="${link('')}">ホームへ</a></p></div>`;
    document.title = 'ページが見つかりません｜せたがや しせつ図鑑';
  }
  const title = (t) => { document.title = (t ? t + '｜' : '') + 'せたがや しせつ図鑑'; };

  // ---------------------------------------------------------------- データの小道具
  const Y = (f, year) => f.years[String(year || state.year)];
  const listed = (year) => state.ix.facilities.filter((f) => Y(f, year));
  const catOf = (f) => state.cats[f.cat];
  const ccStyle = (f) => `--cc:${Art.CAT_COLOR[f.cat]}`;
  const scorePct = (s) => (s && s.total != null && s.max ? pct(s.total, s.max) : null);
  const voiceSum = (s) => (s && s.voices ? Object.values(s.voices).reduce((a, b) => a + b, 0) : null);

  // くらべるときに知っておきたいこと（年度の途中から、複数の施設をまとめた報告）
  function scopeNotes(s) {
    const out = [];
    if (s && s.partial) {
      const [y, m] = s.partial.from.split('-').map(Number);
      out.push({ short: `${s.partial.months}か月ぶん`, long: `指定期間が令和${y - 2018}年${m}月からのため、この年度の実績は${s.partial.months}か月ぶんです。` });
    }
    if (s && s.bundle) out.push({ short: s.bundle.n ? `${s.bundle.n}${s.bundle.unit}まとめて` : 'まとめて報告', long: s.bundle.text + 'です。' });
    return out;
  }
  const scopeTags = (s) => scopeNotes(s).map((n) => `<span class="tag warn" data-tip="${esc(n.long)}">${esc(n.short)}</span>`).join(' ');
  const gapNote = (s) => (s && s.gap ? `合計は配点の${s.gap.pct}％で、基準どおりなら「${s.gap.rule}」にあたりますが、報告書の総合評価は「${s.grade}」です（原本のまま）。` : '');

  // 「報告◯件」が、実際には何か所ぶんにあたるかの説明
  function scopeSummary(year) {
    const fs = listed(year);
    const big = fs.filter((f) => Y(f, year).bundle && Y(f, year).bundle.n);
    const other = fs.filter((f) => Y(f, year).bundle && !Y(f, year).bundle.n).length;
    const part = fs.filter((f) => Y(f, year).partial);
    return `報告1件が1施設とはかぎりません。${big.length ? `${big.map((f) => `${f.name}（${Y(f, year).bundle.n}${Y(f, year).bundle.unit}）`).join('、')}は、まとめて1件の報告です。` : ''}${other ? `分館や分場をふくめて1件になっている報告が${other}件あります。` : ''}${part.length ? `${part.map((f) => f.name).join('、')}は、年度の途中からの実績です。` : ''}`;
  }

  // 報告のあとの指定管理者（区のオープンデータ「指定管理者制度導入施設一覧」）。
  // その年度の報告に書かれた指定期間が終わった翌日から始まる期間（すぐ次の期間）の行だけを返す。
  // あいだに別の期間がはさまるもの（その期間は次の年度の報告にある）は出さない
  const jaYM = (iso) => { const [y, m] = iso.split('-').map(Number); return `令和${y - 2018}年${m}月`; };
  const odAsof = () => (state.ix.opendata.title.match(/（(.+現在)）/) || [])[1] || state.ix.opendata.asof;
  const odLink = (label) => `<a href="${state.ix.opendata.url}" target="_blank" rel="noopener">${label || `区の施設一覧（${odAsof()}）`}</a>`;
  function afterReport(f, year) {
    const od = state.ix.opendata;
    const s = Y(f, year);
    if (!od || !s || !s.period) return null;
    if (!f.now) return od.missing.includes(f.id) && s.period[1] < od.asof ? { missing: true } : null;
    const end = new Date(s.period[1] + 'T00:00:00Z');
    end.setUTCDate(end.getUTCDate() + 1);
    const nextDay = end.toISOString().slice(0, 10);
    const next = f.now.filter((x) => x.from === nextDay);
    if (!next.length) return null;
    return { rows: next, same: next.every((x) => x.op === s.op) };
  }
  function afterNote(f, year) {
    const a = afterReport(f, year);
    if (!a) return '';
    const src = `<br><span class="small">出典：${odLink()}</span>`;
    if (a.missing) return `<p class="after-note"><b>その後</b>${odLink()}には、この施設が載っていません。</p>`;
    const span = (x) => `${jaYM(x.from)}〜${jaYM(x.to)}`;
    if (a.same) return `<p class="after-note"><b>その後</b>次の期間（${a.rows.map(span).join('、')}）も、同じ団体が指定管理者です。${src}</p>`;
    return `<p class="after-note"><b>その後</b>${a.rows.map((x) => `次の期間（${span(x)}）の指定管理者は「${esc(x.op)}」です。`).join('')}${src}</p>`;
  }

  function gradeCounts(year) {
    const c = { S: 0, A: 0, B: 0, C: 0 };
    listed(year).forEach((f) => { const g = Y(f, year).grade; if (g) c[g]++; });
    return c;
  }
  function gbar(c) {
    const total = c.S + c.A + c.B + c.C;
    const seg = ['S', 'A', 'B', 'C'].filter((g) => c[g]).map((g) =>
      `<span class="${g}" style="flex:${c[g]}" data-tip="${g}：${c[g]}件（${GRADE[g]}）">${g} ${c[g]}</span>`).join('');
    return `<div class="gbar" role="img" aria-label="総合評価の内訳 ${['S', 'A', 'B', 'C'].map((g) => g + ' ' + c[g] + '件').join('、')}（計${total}件の報告）">${seg}</div>`;
  }

  function zcard(f, year, opt) {
    const s = Y(f, year);
    const cat = catOf(f);
    if (!s) {
      return `<a class="zcard off" href="${flink(f.id)}" style="${ccStyle(f)}"><span class="side">${esc(cat.short)}</span>
        <div class="top"><span class="badge-no">No.<b>${String(f.no).padStart(3, '0')}</b></span></div>
        ${Art.icon(f.cat)}<h3>${esc(f.name)}</h3><p class="op">${wareki(year || state.year)}の報告はありません</p></a>`;
    }
    const p = scorePct(s);
    const v = s.voices ? Object.entries(s.voices).map(([k, n]) => `${k} ${n}`).join('・') : '';
    const fee = opt && opt.fee ? `<p class="fee">収入のうち指定管理料<b class="num">${s.fee != null ? yenShort(s.fee) : '—'}</b>${s.fee == null ? `<small>${esc(s.fee_none || '記載なし')}</small>` : ''}</p>` : '';
    return `<a class="zcard" href="${flink(f.id, year)}" style="${ccStyle(f)}">
      <span class="side">${esc(cat.short)}</span>
      <div class="top"><span class="badge-no">No.<b>${String(f.no).padStart(3, '0')}</b></span><span class="tag">${esc(f.area)}</span></div>
      ${Art.icon(f.cat)}
      <h3>${esc(f.name)}</h3>
      ${f.formal ? `<p class="formal">${esc(f.formal)}</p>` : ''}
      ${scopeTags(s) ? `<p class="scope">${scopeTags(s)}</p>` : ''}
      <p class="op">運営<b>${esc(s.op || '—')}</b></p>
      ${fee}
      <div class="foot">${stamp(s.grade, 'sm')}
        <div class="score">${p != null ? `<span class="num">${s.total}<small>/${s.max}点（${p}%）</small></span><div class="meter" style="--g:var(--g-${(s.grade || 'a').toLowerCase()})"><i style="width:${p}%"></i></div>` : '<small>評価なし</small>'}</div>
      </div>
      ${s.gap ? `<p class="formal" style="margin-top:6px">※ 基準では${s.gap.rule}にあたる点数ですが、報告書の評価は${s.grade}です。</p>` : ''}
      ${v ? `<p class="formal" style="margin-top:6px">声：${esc(v)}${s.voices_sum ? '（内訳を足した数）' : ''}</p>` : ''}
    </a>`;
  }

  // ---------------------------------------------------------------- ホーム
  function home() {
    title('');
    const year = state.year;
    const fs = listed(year);
    const ops = new Set(fs.map((f) => Y(f).op).filter(Boolean));
    const gc = gradeCounts(year);
    const withVoice = fs.filter((f) => Y(f).voices && Object.keys(Y(f).voices).length);
    const vs = { 苦情: 0, 要望: 0, 事故: 0, mix: 0 };
    withVoice.forEach((f) => Object.entries(Y(f).voices).forEach(([k, n]) => { if (k === '苦情・要望') vs.mix += n; else if (k in vs) vs[k] += n; }));
    const fees = fs.map((f) => Y(f).fee).filter((v) => v != null);
    const feeSum = fees.reduce((a, b) => a + b, 0);
    const answered = fs.reduce((a, f) => a + (Y(f).voice_items || 0), 0);
    const cats = state.ix.categories.map((c) => {
      const n = fs.filter((f) => f.cat === c.id).length;
      return `<a class="cat-card" href="${link('find')}?cat=${c.id}">${Art.icon(c.id)}<div><h3>${esc(c.name)}</h3><p>${esc(c.desc)}</p><span class="n">${n}<small>件</small></span></div></a>`;
    }).join('');

    // 3年の評価のうつりかわり
    const years = state.ix.years.map((y) => y.year);
    const rows = years.map((y) => `<div class="gbar-row"><span>${wareki(y)}</span>${gbar(gradeCounts(y))}</div>`).join('');
    const firstY = years[0];
    const bFirst = listed(firstY).filter((f) => Y(f, firstY).grade === 'B');
    const bNow = bFirst.filter((f) => Y(f, years[years.length - 1]) && ['A', 'S'].includes(Y(f, years[years.length - 1]).grade));
    const sNow = gradeCounts(years[years.length - 1]).S;
    const sFirst = gradeCounts(firstY).S;

    // 宿題リレーの例（前の年度の「今後の対応」→ この年度の「取組み状況」）
    const prevYear = years[years.indexOf(year) - 1];
    const relay = prevYear ? fs.filter((f) => Y(f, prevYear) && (Y(f, prevYear).next || [])[0] && (Y(f).prev || [])[0])
      .filter((f) => Y(f, prevYear).next[0].length < 150 && Y(f).prev[0].length < 200)
      .filter((f, i, a) => a.findIndex((g) => g.cat === f.cat) === i).slice(0, 3) : [];

    const sList = fs.filter((f) => Y(f).grade === 'S');
    const sQuotes = sList.filter((f) => (Y(f).remarks || [])[0] && Y(f).remarks[0].length >= 40 && Y(f).remarks[0].length <= 230)
      .filter((f, i, a) => a.findIndex((g) => g.cat === f.cat) === i).slice(0, 4);
    const picks = (state.ix.picks[String(year)] || []).filter((p, i, a) => a.findIndex((q) => state.byId[q.id].cat === state.byId[p.id].cat) === i).slice(0, 4);

    app.innerHTML = `
    <section class="hero">
      <div class="hero-in">
        <span class="hero-kicker">SETAGAYA FACILITY GUIDEBOOK ・ ${wareki(year)}</span>
        <h1>いつもの施設、<br><span class="mark">だれが</span>、<span class="mark">どう</span>運営してる？</h1>
        <p class="hero-lead">区民センター、ホール、図書館、プール、福祉の施設。世田谷区には、区にかわって会社や財団、地域の人たちが運営している「指定管理施設」があります。区が毎年公表している事業報告を、施設ごとに読みやすくまとめました。</p>
        <div class="search" role="search">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="6.5" fill="none" stroke="currentColor" stroke-width="2.5"/><path d="M15 15l6 6" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>
          <input type="search" id="homeSearch" autocomplete="off" placeholder="施設の名前・町の名前・運営者でさがす" aria-label="施設をさがす" aria-controls="homeSuggest">
          <div class="suggest" id="homeSuggest" hidden></div>
        </div>
        <div class="hero-try"><span>たとえば</span>
          ${['図書館', '烏山', 'ホール', 'プール', '区民センター'].map((w) => `<button type="button" class="pill" data-try="${w}">${w}</button>`).join('')}
          <a class="btn" href="${link('find')}">ぜんぶ見る（報告${fs.length}件）</a>
        </div>
        ${Art.hero()}
      </div>
    </section>

    <section class="sec"><div class="wrap">
      ${secHead('Category', '種類からさがす')}
      <div class="cat-grid">${cats}</div>
    </div></section>

    <section class="sec alt"><div class="wrap">
      ${secHead('Numbers', `数字で見る ${wareki(year)}`)}
      <div class="tiles">
        <div class="tile y"><div class="tile-q">この年度の報告</div><div class="tile-n num">${fs.length}<small>件</small></div><p class="tile-note">${esc(scopeSummary(year))}</p></div>
        <div class="tile"><div class="tile-q">運営している団体</div><div class="tile-n num">${ops.size}<small>団体</small></div><p class="tile-note">会社、財団、社会福祉法人、NPO、地域の運営協議会など。<a href="${link('op')}">運営者の一覧へ</a></p></div>
        <div class="tile"><div class="tile-q">区が払った指定管理料</div><div class="tile-n num">${(feeSum / 1e8).toFixed(1)}<small>億円</small></div><p class="tile-note">報告${fs.length}件のうち、収支の表に指定管理料の行がある${fees.length}件の合計（${yenShort(feeSum)}）。入っていない${fs.length - fees.length}件は<a href="${link('all')}?go=s-fee">「全体を見る」で確かめられます</a>。</p></div>
        <div class="tile w"><div class="tile-q">区による総合評価</div><div style="margin:14px 0 8px">${gbar(gc)}</div><p class="tile-note">施設を担当する課が、報告ごとに毎年度4段階（S・A・B・C）で評価しています。${gc.B + gc.C === 0 ? 'この年度は、すべてA以上でした。' : ''}</p></div>
        <div class="tile w"><div class="tile-q">書きとめられた苦情・要望</div><div class="tile-n num">${num(vs.苦情 + vs.要望 + vs.mix)}<small>件</small></div><p class="tile-note">苦情${num(vs.苦情)}件、要望${num(vs.要望)}件、分けずに書かれたもの${num(vs.mix)}件。事故は${num(vs.事故)}件。報告${withVoice.length}件に書かれた件数の合計です。うち${num(answered)}件は「内容」と「対応」が対で読めます。</p></div>
      </div>
    </div></section>

    <section class="sec"><div class="wrap">
      ${secHead('How it works', 'そもそも、指定管理ってなに？')}
      <p class="sec-lead">区がもっている施設の運営を、区が選んだ団体（指定管理者）にまかせるしくみです。まかせきりにはせず、毎年度、指定管理者が事業報告を出し、施設を担当する課が点数をつけて評価し、次の年度に向けた「今後の対応」を書きます。このサイトは、その報告と評価をもとにしています。</p>
      ${Art.cycle()}
    </div></section>

    ${picks.length ? `<section class="sec alt"><div class="wrap">
      ${secHead('Voice & Answer', '声に、こうこたえた')}
      <p class="sec-lead">報告書には、寄せられた苦情や要望の内容と、それにどう対応したかが書かれています。${wareki(year)}の報告から、いくつか。</p>
      <div class="pairs">${picks.map((p) => {
        const f = state.byId[p.id];
        return `<div><div class="talk">
          <div class="say"><span>${Art.face('user')}</span><div class="bub"><span class="who">${esc(p.kind)}</span><p>${esc(p.q)}</p></div></div>
          <div class="say ans"><div class="bub"><span class="who">対応</span><p>${esc(p.a)}</p></div><span>${Art.face('staff')}</span></div>
        </div><p class="small" style="text-align:right"><a href="${flink(f.id)}">${esc(f.name)} のページへ</a></p></div>`;
      }).join('')}</div>
    </div></section>` : ''}

    <section class="sec"><div class="wrap">
      ${secHead('3 years', '3年間の評価のうつりかわり')}
      <div class="two">
        <div class="panel">${rows}<div class="legend">${['S', 'A', 'B', 'C'].map((g) => `<span><i style="background:var(--g-${g.toLowerCase()})"></i>${g}：${GRADE[g]}</span>`).join('')}</div></div>
        <div>
          <p>${bFirst.length ? `${wareki(firstY)}に「B（一部に課題がある）」だった${bFirst.length}件は、${bNow.length === bFirst.length ? 'すべて' : bNow.length + '件が'}${wareki(years[years.length - 1])}には「A」以上になっています。` : ''}「S」は ${sFirst}件から ${sNow}件に${sNow > sFirst ? '増えました' : sNow < sFirst ? '減りました' : 'なりました'}。</p>
          ${bFirst.length ? `<div class="op-fac">${bFirst.map((f) => `<a href="${flink(f.id)}">${stamp('B')}→${stamp(Y(f, years[years.length - 1]) ? Y(f, years[years.length - 1]).grade : null)} ${esc(f.name)}</a>`).join('')}</div>` : ''}
          <p style="margin-top:16px"><a class="btn" href="${link('all')}">全体をくわしく見る</a></p>
        </div>
      </div>
    </div></section>

    ${sList.length ? `<section class="sec alt"><div class="wrap">
      ${secHead('Good practice', `区が「優れている」と評価した ${sList.length}件`)}
      <p class="sec-lead">${wareki(year)}に総合評価「S」（配点の80％以上）だった施設と、担当する課が書いた所見です。</p>
      <div class="op-fac" style="margin-bottom:18px">${sList.map((f) => `<a href="${flink(f.id)}">${stamp('S')}${esc(f.name)}</a>`).join('')}</div>
      <div class="pairs">${sQuotes.map((f) => `<div class="quote" style="margin-top:0"><h3>${Art.face('ward')}<a href="${flink(f.id)}">${esc(f.name)}</a></h3><p>${esc(Y(f).remarks[0])}</p><p class="small muted">${esc((Y(f).dept || []).join(' '))}の所見から</p></div>`).join('')}</div>
    </div></section>` : ''}

    ${relay.length ? `<section class="sec"><div class="wrap">
      ${secHead('Relay', '去年の宿題、今年どうなった？')}
      <p class="sec-lead">区の評価には、毎年「今後の対応」が書かれます。次の年度の報告では、それにどう取り組んだかが最初に書かれます。${wareki(prevYear)}から${wareki(year)}へのバトンを、3つの施設で。</p>
      <div class="two">${relay.map((f) => `<div><h3 style="margin-bottom:10px"><a href="${flink(f.id)}">${esc(f.name)}</a></h3><div class="relay">
        <div class="relay-step"><span class="relay-year">${warekiShort(prevYear)}<br>宿題</span><div class="relay-card task"><h4>区が書いた「今後の対応」</h4><p>${esc(Y(f, prevYear).next[0])}</p></div></div>
        <div class="relay-step"><span class="relay-year">${warekiShort(year)}<br>その後</span><div class="relay-card"><h4>評価結果に対する取組み状況</h4><p>${esc(Y(f).prev[0])}</p></div></div>
      </div></div>`).join('')}</div>
    </div></section>` : ''}

    <section class="sec${relay.length ? ' alt' : ''}"><div class="wrap">
      ${secHead('Scale', '評価のものさし')}
      <p class="sec-lead">報告書に書かれている基準です。項目ごとに0〜3点をつけ、合計が配点の何％かで総合評価が決まります。</p>
      <div class="scale">${['S', 'A', 'B', 'C'].map((g) => `<div>${stamp(g, 'sm')}<span><b>${GRADE_RULE[g]}</b><br>${GRADE[g]}</span></div>`).join('')}</div>
      <div class="scale" style="margin-top:12px">
        ${[[3, '要求水準を上回っており、優れている'], [2, '要求水準を満たしている'], [1, '要求水準を満たしているが、一部課題がある'], [0, '要求水準を下回っている（改善指導等が必要）']].map(([n, t]) => `<div><span class="dots">${[0, 1, 2].map((i) => `<i class="${i < n ? 'on' : ''}"></i>`).join('')}</span><span><b>${n}点</b>　${t}</span></div>`).join('')}
      </div>
      <p class="small muted" style="margin-top:10px">点の説明の言い回しは、施設の種類と年度によって少しちがいます。各施設のページから原本を確認できます。</p>
    </div></section>`;

    // 検索の候補
    const input = document.getElementById('homeSearch');
    const box = document.getElementById('homeSuggest');
    let sel = -1;
    const run = () => {
      const q = fold(input.value);
      if (!q) { box.hidden = true; return; }
      const hit = listed(year).filter((f) => matchText(f, year).includes(q)).slice(0, 8);
      sel = -1;
      box.innerHTML = hit.length ? hit.map((f) => `<a href="${flink(f.id)}">${Art.icon(f.cat, 34)}<div><b>${esc(f.name)}</b><br><span>${esc(catOf(f).name)}・${esc(f.area)}・${esc(Y(f).op || '')}</span></div></a>`).join('')
        + `<a href="${link('find')}?q=${encodeURIComponent(input.value)}"><div><b>「${esc(input.value)}」でさがす</b></div></a>`
        : `<a href="${link('find')}"><div><b>見つかりませんでした</b><br><span>一覧からさがす</span></div></a>`;
      box.hidden = false;
    };
    input.addEventListener('input', run);
    input.addEventListener('keydown', (e) => {
      const as = [...box.querySelectorAll('a')];
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (!as.length) return;
        sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + as.length) % as.length;
        as.forEach((a, i) => a.classList.toggle('on', i === sel));
      } else if (e.key === 'Enter') {
        if (as[sel]) location.hash = as[sel].getAttribute('href');
        else if (input.value.trim()) location.hash = link('find') + '?q=' + encodeURIComponent(input.value);
      } else if (e.key === 'Escape') { box.hidden = true; }
    });
    app.querySelectorAll('[data-try]').forEach((b) => b.addEventListener('click', () => { input.value = b.dataset.try; input.focus(); run(); }));
  }

  function matchText(f, year) {
    const s = Y(f, year) || {};
    return fold([f.name, f.formal, f.kana, f.address, f.area, catOf(f).name, s.op, (s.dept || []).join('')].join(' '));
  }

  // ---------------------------------------------------------------- さがす
  function find(r) {
    title('施設をさがす');
    const year = state.year;
    const q = { q: r.q.get('q') || '', cat: r.q.get('cat') || '', area: r.q.get('area') || '', grade: r.q.get('grade') || '', sort: r.q.get('sort') || 'no' };
    const areas = ['世田谷', '北沢', '玉川', '砧', '烏山', '区内各所', '区外'];
    const pill = (group, val, label, color) => `<button type="button" class="pill" data-f="${group}" data-v="${val}" aria-pressed="${q[group] === val}">${color ? `<span class="dot" style="--dot:${color}"></span>` : ''}${label}</button>`;
    const wide = window.matchMedia('(min-width: 720px)').matches;
    app.innerHTML = `<section class="sec"><div class="wrap">
      ${secHead('Find', '施設をさがす', `<span class="pill">${wareki(year)}</span>`)}
      <div class="fq-row"><input type="search" id="fq" value="${esc(q.q)}" placeholder="施設の名前・町の名前・運営者" aria-label="ことばでしぼる" autocomplete="off"></div>
      <details class="filters" id="fbox"${wide || q.cat || q.area || q.grade ? ' open' : ''}>
        <summary>種類・地域・評価でしぼる</summary>
        <div class="filters-in">
          <div class="row"><span>種類</span><div class="pills">${pill('cat', '', 'すべて')}${state.ix.categories.map((c) => pill('cat', c.id, c.name, Art.CAT_COLOR[c.id])).join('')}</div></div>
          <div class="row"><span>地域</span><div class="pills">${pill('area', '', 'すべて')}${areas.map((a) => pill('area', a, a)).join('')}</div></div>
          <div class="row"><span>総合評価</span><div class="pills">${pill('grade', '', 'すべて')}${['S', 'A', 'B', 'C'].map((g) => pill('grade', g, g, `var(--g-${g.toLowerCase()})`)).join('')}</div></div>
        </div>
      </details>
      <div class="active" id="factive" aria-live="polite"></div>
      <div class="result-head"><span id="fcount" role="status"></span>
        <label>ならび <select id="fsort"><option value="no">図鑑の番号</option><option value="score">評価の点（％）が高い順</option><option value="name">名前（五十音に近い順）</option><option value="fee">指定管理料が大きい順</option></select></label></div>
      <p class="small muted" id="fnote" style="margin:-6px 0 12px"></p>
      <div class="zgrid" id="fgrid"></div>
      <p class="small muted" style="margin-top:18px">「地域」は、所在地の町名から5つの総合支所の区域に分けたものです。「種類」はこのサイトでの分け方で、区の公式な区分ではありません。評価の配点（満点）は施設の種類によってちがうので、施設どうしは％を目安にくらべてください。</p>
    </div></section>`;
    const input = document.getElementById('fq');
    const sortSel = document.getElementById('fsort');
    sortSel.value = q.sort;
    const labelOf = { cat: (v) => state.cats[v].name, area: (v) => v + (['区内各所', '区外'].includes(v) ? '' : '地域'), grade: (v) => '総合評価 ' + v, q: (v) => `「${v}」` };
    const apply = (push) => {
      q.q = input.value;                         // 入力欄の、いまの値を条件にする（消したら条件も消える）
      const key = fold(q.q);
      let fs = state.ix.facilities.filter((f) => (!q.cat || f.cat === q.cat) && (!q.area || f.area === q.area));
      fs = fs.filter((f) => !key || matchText(f, year).includes(key));
      if (q.grade) fs = fs.filter((f) => Y(f) && Y(f).grade === q.grade);
      const sorters = {
        no: (a, b) => a.no - b.no,
        score: (a, b) => (scorePct(Y(b)) || -1) - (scorePct(Y(a)) || -1) || a.no - b.no,
        name: (a, b) => (a.kana || a.name).localeCompare(b.kana || b.name, 'ja'),
        fee: (a, b) => { const x = (Y(a) || {}).fee; const y = (Y(b) || {}).fee; return (y == null ? -1 : y) - (x == null ? -1 : x) || a.no - b.no; },
      };
      fs.sort(sorters[q.sort] || sorters.no);
      const has = fs.filter((f) => Y(f)).length;
      const on = ['q', 'cat', 'area', 'grade'].filter((k) => q[k]);
      document.getElementById('factive').innerHTML = on.length
        ? `<span class="active-h">選択中の条件</span>${on.map((k) => `<button type="button" class="chip-x" data-clear="${k}" aria-label="${esc(labelOf[k](q[k]))} の条件をはずす">${esc(labelOf[k](q[k]))}<span aria-hidden="true">×</span></button>`).join('')}<button type="button" class="btn ghost sm" data-clear="all">すべて解除</button>`
        : '';
      document.getElementById('fcount').textContent = `${fs.length}件${has < fs.length ? `（うち${wareki(year)}の報告があるもの ${has}件）` : ''}`;
      document.getElementById('fnote').textContent = q.sort === 'fee' ? '指定管理料は、収支の表から読みとれた金額です。行がない報告は最後にならびます。'
        : q.sort === 'score' ? '配点（満点）は施設の種類によってちがいます。年度の途中からの施設や、複数の施設をまとめた報告には、カードに印をつけています。' : '';
      document.getElementById('fgrid').innerHTML = fs.map((f) => zcard(f, year, { fee: q.sort === 'fee' })).join('');
      if (!fs.length) {
        const hint = on.length > 1 ? '条件をひとつはずすと、見つかるかもしれません。' : q.q ? 'ひらがなでも、町の名前や運営者の名前でもさがせます。' : '';
        document.getElementById('fgrid').innerHTML = `<div class="empty"><p><b>条件に合う施設がありません。</b>${hint}</p><p><button type="button" class="btn" data-clear="all">条件をすべて解除する</button></p></div>`;
      }
      app.querySelectorAll('[data-f]').forEach((b) => b.setAttribute('aria-pressed', String(q[b.dataset.f] === b.dataset.v)));
      const n = ['cat', 'area', 'grade'].filter((k) => q[k]).length;
      document.querySelector('#fbox > summary').textContent = '種類・地域・評価でしぼる' + (n ? `（${n}つ選択中）` : '');
      if (push) {
        const p = new URLSearchParams();
        Object.entries(q).forEach(([k, v]) => { if (v && !(k === 'sort' && v === 'no')) p.set(k, v); });
        history.replaceState(null, '', link('find') + (p.toString() ? '?' + p.toString() : ''));
        setChrome(parseHash());
      }
    };
    app.querySelectorAll('[data-f]').forEach((b) => b.addEventListener('click', () => { q[b.dataset.f] = b.dataset.v; apply(true); }));
    ['input', 'change', 'search'].forEach((ev) => input.addEventListener(ev, () => apply(true)));
    sortSel.addEventListener('change', () => { q.sort = sortSel.value; apply(true); });
    app.firstElementChild.addEventListener('click', (e) => {
      const b = e.target.closest('[data-clear]');
      if (!b) return;
      const k = b.dataset.clear;
      if (k === 'all') { q.cat = q.area = q.grade = ''; input.value = ''; } else if (k === 'q') { input.value = ''; } else { q[k] = ''; }
      apply(true);
      // 条件のボタンは消えるので、フォーカスを件数へ移す（スマホでキーボードが出ないよう、入力欄には移さない）
      const fc = document.getElementById('fcount');
      fc.setAttribute('tabindex', '-1');
      (k === 'q' ? input : fc).focus({ preventScroll: true });
    });
    apply(false);
  }

  // ---------------------------------------------------------------- 施設
  async function load(id) {
    if (!state.cache[id]) {
      const res = await fetch('data/f/' + id + '.json');
      if (!res.ok) throw new Error('施設のデータを読み込めませんでした');
      state.cache[id] = await res.json();
    }
    return state.cache[id];
  }
  const pdfLink = (d, page, label) => `<a href="${d.pdf}#page=${page}" target="_blank" rel="noopener">${label || '原本（PDF）の' + page + 'ページ'}</a>`;

  async function facility(id, r) {
    const f = state.byId[id];
    if (!f) return notFound();
    title(f.name);
    if (!state.cache[id]) app.innerHTML = '<p class="loading">読み込んでいます…</p>';
    const data = await load(id);
    const years = Object.keys(data.years).map(Number).sort();
    let year = state.year;
    const d = data.years[String(year)];
    const cat = catOf(f);
    const tabs = `<div class="yeartabs" role="group" aria-label="年度">${state.ix.years.map((y) => years.includes(y.year)
      ? `<a href="${flink(id, y.year)}" aria-current="${y.year === year}">${y.wareki}</a>` : `<span class="na" style="padding:6px 14px;color:var(--muted)" title="この年度の報告はありません">${y.wareki}</span>`).join('')}</div>`;
    const heroTop = `<section class="f-hero"><div class="f-hero-in"><div>
        <p class="crumbs"><a href="${link('')}">ホーム</a> ＞ <a href="${link('find')}?cat=${f.cat}">${esc(cat.name)}</a></p>
        <div class="f-meta"><span class="badge-no">No.<b>${String(f.no).padStart(3, '0')}</b></span><span class="pill"><span class="dot" style="--dot:${Art.CAT_COLOR[f.cat]}"></span>${esc(cat.name)}</span><span class="pill">${esc(f.area)}${['区内各所', '区外'].includes(f.area) ? '' : '地域'}</span></div>
        <h1>${esc(f.name)}</h1>
        ${f.formal ? `<p class="formal">${esc(f.formal)}</p>` : ''}
        <p class="small" style="margin:6px 0 0">${esc((d && d.address) || f.address || '')}</p>
        ${d && scopeNotes(d).length ? `<p class="scope-note">${scopeNotes(d).map((n) => esc(n.long)).join(' ')}</p>` : ''}
        ${tabs}
      </div><div>${Art.icon(f.cat, 160)}</div></div></section>`;
    if (!d) {
      app.innerHTML = heroTop + `<div class="wrap" style="padding:40px 16px"><p>${wareki(year)}の報告書には、この施設の報告がありません。</p><p>${years.map((y) => `<a class="btn ghost" href="${flink(id, y)}">${wareki(y)}を見る</a>`).join(' ')}</p></div>`;
      return;
    }
    const ev = d.eval;
    const mo = d.money;
    const vo = d.voices;
    const prevD = data.years[String(year - 1)];
    const nextD = data.years[String(year + 1)];
    const p = ev && ev.total != null ? pct(ev.total, ev.max) : null;
    const kind = operatorKind(d.operator);
    const lastD = years.filter((y) => y < year).map((y) => data.years[String(y)]).pop();
    const opChanged = lastD && lastD.operator && d.operator && lastD.operator !== d.operator;

    // ひとめで
    const vcounts = vo ? Object.entries(vo.counts) : [];
    const sum = Y(f, year) || {};
    const gap = gapNote(Object.assign({ grade: ev && ev.grade }, sum));
    const glance = `<div class="glance">
      <div class="gl"><h3>だれが運営？</h3><div class="big">${esc(d.operator || '—')}</div><p><span class="tag">${esc(kind)}</span>${opChanged ? ` <span class="tag" style="background:var(--yellow);color:#1d1b19">この年度から</span>` : ''}</p>${termBar(d.period, year)}${afterNote(f, year)}</div>
      <div class="gl"><h3>区の評価は？</h3><div class="row">${stamp(ev && ev.grade, 'pop')}<div><div class="big">${ev && ev.grade ? esc(GRADE[ev.grade]) : '評価の記載なし'}</div>${p != null ? `<p><span class="num" style="font-size:1.2rem;color:var(--ink)">${ev.total}/${ev.max}</span>点（配点の${p}％）</p>` : ''}</div></div>${gap ? `<p class="gap-note">${esc(gap)}</p>` : ''}<a class="more" href="${flink(id, year)}" data-go="s-eval">くわしく ▸</a></div>
      <div class="gl"><h3>どんな声があった？</h3>${vcounts.length ? `<div class="vcount" style="margin:0">${vcounts.map(([k, n]) => `<div class="vc"><b>${n}<small>件</small></b><span>${esc(k)}</span></div>`).join('')}</div>${vo.computed ? '<p>報告書の内訳を足した件数です。</p>' : ''}` : '<p>件数の記載はありません（本文を見てください）。</p>'}<a class="more" href="${flink(id, year)}" data-go="s-voice">内容と対応 ▸</a></div>
      <div class="gl"><h3>お金は？</h3>${mo && (mo.income != null || mo.expense != null) ? `<dl class="mini">
          <div><dt>収入</dt><dd>${yenShort(mo.income)}</dd></div>
          ${mo.fee != null ? `<div class="sub"><dt>収入のうち、区からの指定管理料</dt><dd>${yenShort(mo.fee)}</dd></div>` : ''}
          <div><dt>支出</dt><dd>${yenShort(mo.expense)}</dd></div></dl>` : '<p>収支の表を読みとれませんでした。</p>'}<a class="more" href="${flink(id, year)}" data-go="s-money">内訳 ▸</a></div>
    </div>`;
    // 章が原本のどのページにあるか。ページをまたぐ章は、ページごとに開けるようにする
    const src = (key, label) => {
      if (!d.pg || !d.pg[key]) return '';
      const a = d.pg[key];
      const b = Math.max(a, Math.min((d.pge && d.pge[key]) || a, d.page + d.pages - 1));
      if (label || b === a) return pdfLink(d, a, label || `原本で見る（PDF ${a}ページ）`);
      const list = [];
      for (let p = a; p <= b; p++) list.push(p);
      const links = list.length > 5 ? `${pdfLink(d, a, String(a))}〜${pdfLink(d, b, String(b))}` : list.map((p) => pdfLink(d, p, String(p))).join('・');
      return `<span class="src-pages">原本で見る（PDF ${links} ページ）</span>`;
    };

    // 区の評価
    let evalHtml = '<p>この年度の報告には、所管課による評価がありません。</p>';
    if (ev) {
      const cats = ev.cats.map((c) => {
        const cp = pct(c.score, c.max);
        const items = ev.items.filter((it) => it.cat === c.no).map((it) => {
          if (it.score == null) return `<div class="item"><span>${esc(it.label)}</span><span class="na">採点なし</span></div>`;
          const cls = it.max === 3 && it.score === 3 ? 'top' : it.score <= 1 && it.max >= 2 ? 'low' : '';
          const dots = Array.from({ length: it.max }, (_, i) => `<i class="${i < it.score ? 'on' : ''}"></i>`).join('');
          return `<div class="item ${cls}"><span>${esc(it.label)}</span><span class="dots" role="img" aria-label="${it.max}点のうち${it.score}点">${dots}</span></div>`;
        }).join('');
        return `<div class="cat-row"><div><h4>${c.no}．${esc(c.label)}</h4><span class="sc">${c.score != null ? c.score : '—'}<small>/${c.max != null ? c.max : '—'}点${cp != null ? `（${cp}%）` : ''}</small></span>${cp != null ? `<div class="meter"><i class="grow" style="width:${cp}%"></i></div>` : ''}</div>
          ${c.comment ? `<p class="cm">${esc(c.comment)}</p>` : '<p></p>'}
          <div class="items">${items}</div></div>`;
      }).join('');
      const bad = (ev.checks || []).filter((c) => !c.ok);
      const chk = bad.map((c) => {
        if (c.what === '項目の点の合計') return c.bad.map((b) => `「${esc(b.cat)}」は、項目の点を足すと ${b.got} ですが、分類の表では ${b.expect} と書かれています。`).join('');
        if (c.what === '総合評価と配点の割合') return `合計は配点の${c.pct}％で、基準どおりなら「${c.got}」ですが、報告書の総合評価は「${c.expect}」です。`;
        return `分類ごとの点を足すと ${c.got}、合計の欄は ${c.expect} です。`;
      }).join('');
      evalHtml = `<p class="src">施設を担当する ${esc((d.dept || []).join(' '))} が書いた評価です。${src('eval')}</p>
        <div class="eval-top">${stamp(ev.grade, 'lg')}<div><div class="total">${ev.total != null ? ev.total : '—'}<small> / ${ev.max != null ? ev.max : '—'}点${p != null ? `（${p}％）` : ''}</small></div>
          <p><b>${ev.grade ? `${ev.grade}：${esc(GRADE[ev.grade])}` : ''}</b>${ev.grade ? `（${GRADE_RULE[ev.grade]}）` : ''}</p>
          ${gap ? `<p class="gap-note">${esc(gap)}</p>` : ''}
          <p class="small">採点された${ev.items.filter((it) => it.score != null).length}項目のうち、3点（優れている）が <b>${ev.items.filter((it) => it.score === 3 && it.max === 3).length}</b>項目、1点以下（課題あり）が <b>${ev.items.filter((it) => it.score != null && it.score <= 1 && it.max >= 2).length}</b>項目。</p>
          ${ev.grade_note && ev.grade_note !== GRADE[ev.grade] + '。' && !/^[0-9０-９.．]+[%％]$/.test(ev.grade_note) ? `<p class="small">${esc(ev.grade_note)}</p>` : ''}${ev.total_note ? `<p class="small">${esc(ev.total_note)}</p>` : ''}</div></div>
        ${ev.remarks.length ? `<div class="quote"><h3>${Art.face('ward')}所管課の所見</h3>${ev.remarks.map((t) => `<p>${esc(t)}</p>`).join('')}</div>` : ''}
        <div class="cat-rows">${cats}</div>
        <p class="small muted" style="margin-top:8px">●は点数。<b>優</b>は3点（要求水準を上回る）、<b>課題</b>は1点以下の項目です。</p>
        ${chk ? `<p class="note-check"><b>原本のまま載せています：</b>${chk}</p>` : ''}
        ${(ev.warn || []).length ? `<p class="note-check">${ev.warn.map(esc).join('／')}</p>` : ''}`;
    }

    // 宿題リレー
    const steps = [];
    if (ev && ev.prev.length) {
      if (prevD && prevD.eval && prevD.eval.next.length) steps.push(`<div class="relay-step"><span class="relay-year">${warekiShort(year - 1)}<br>宿題</span><div class="relay-card task"><h4>前の年度に区が書いた「今後の対応」</h4>${prevD.eval.next.map((t) => `<p>${esc(t)}</p>`).join('')}</div></div>`);
      steps.push(`<div class="relay-step"><span class="relay-year">${warekiShort(year)}<br>その後</span><div class="relay-card"><h4>評価結果に対する現在までの取組み状況</h4>${ev.prev.map((t) => `<p>${esc(t)}</p>`).join('')}</div></div>`);
    }
    if (ev && ev.next.length) {
      steps.push(`<div class="relay-step"><span class="relay-year">${warekiShort(year)}<br>宿題</span><div class="relay-card task"><h4>この年度に区が書いた「今後の対応（指導・調整事項）」</h4>${ev.next.map((t) => `<p>${esc(t)}</p>`).join('')}</div></div>`);
      if (nextD && nextD.eval && nextD.eval.prev.length) steps.push(`<div class="relay-step"><span class="relay-year">${warekiShort(year + 1)}<br>その後</span><div class="relay-card"><h4>次の年度の報告に書かれた取組み状況</h4>${nextD.eval.prev.map((t) => `<p>${esc(t)}</p>`).join('')}<p class="small"><a href="${flink(id, year + 1)}">${wareki(year + 1)}のページへ</a></p></div></div>`);
      else steps.push(`<div class="relay-step"><span class="relay-year" style="background:var(--paper-3);color:var(--ink)">${warekiShort(year + 1)}</span><div class="relay-card wait"><p>次の年度の報告で、どう取り組んだかが書かれます。</p></div></div>`);
    }

    // 声とこたえ
    let voiceHtml = '<p>この報告には、苦情・事故の件数の欄が見あたりません。</p>';
    if (vo) {
      const talk = (kind, it) => `<div class="talk">
            <div class="say"><span>${Art.face('user')}</span><div class="bub"><span class="who">${esc(kind)}</span><p>${esc(it.q)}</p></div></div>
            ${it.a ? `<div class="say ans"><div class="bub"><span class="who">対応</span><p>${esc(it.a)}</p></div><span>${Art.face('staff')}</span></div>` : ''}</div>`;
      const body = (kind, x) => (x.items && x.items.length ? x.items.map((it) => talk(kind, it)).join('') : (x.text || []).map((t) => `<p class="blk-p">${esc(t)}</p>`).join(''));
      const rows = vo.rows.map((row) => {
        const subs = (row.sub || []).map((sb) => `<div class="vsub"><h4>${esc(sb.label)}<span class="num">${sb.n}</span>件</h4>${body(row.kind, sb)}</div>`).join('');
        const main = body(row.kind, row);
        if (!subs && !main) return '';
        const shown = row.items.length;
        const some = shown && shown < row.n ? `<p class="small muted" style="margin:-2px 0 10px">報告書には、${row.n}件のうち主な内容として${shown}つが書かれています。</p>` : '';
        const label = row.label && row.label !== row.kind ? `（原本の項目名：${esc(row.label)}）` : '';
        return `<div class="vkind">${esc(row.kind)}（${row.n}件）${label}</div>${row.computed ? '<p class="small muted" style="margin:-2px 0 10px">件数は、下の内訳を足したものです。</p>' : ''}${some}${subs}${main}`;
      }).join('');
      const zero = vo.rows.length && vo.rows.every((x) => x.n === 0);
      const lst = vo.list;
      const listNote = lst ? (lst.same === false
        ? `<p class="note-check"><b>原本のまま載せています：</b>報告書の「${esc(lst.title)}」では、この施設は 苦情${lst['苦情']}件・事故${lst['事故']}件 と書かれていて、上の件数とちがいます。${pdfLink(d, lst.page, '一覧のページを開く')}</p>`
        : `<p class="small muted">報告書の巻末にある「${esc(lst.title)}」の件数（苦情${lst['苦情']}件・事故${lst['事故']}件）と${lst.same ? '一致しています' : '照らし合わせられます'}。${pdfLink(d, lst.page, '一覧のページを開く')}</p>`) : '';
      voiceHtml = `<p class="src">報告書の「${esc(vo.title)}」から。${src('voices')}</p>
        ${vcounts.length ? `<div class="vcount">${vcounts.map(([k, n]) => `<div class="vc"><b>${n}<small>件</small></b><span>${esc(k)}</span></div>`).join('')}</div>` : ''}
        ${rows || (zero ? '<p>この年度は、苦情・事故などの記載はありませんでした。</p>' : '')}
        ${!rows && !zero ? renderBlocks(vo.raw) : (vo.after && vo.after.length ? renderBlocks(vo.after) : '')}
        ${listNote}`;
    }

    // お金
    let moneyHtml = '<p>収支の表を読みとれませんでした。原本をご覧ください。</p>';
    if (mo && mo.rows.length) {
      const bar = (role, child, label) => {
        const tot = mo.rows.find((x) => x.role === role);
        const kids = mo.rows.filter((x) => x.role === child && x.lv === 1 && x.amount > 0);
        if (!tot || tot.amount == null || !kids.length || (mo.breakdown || {})[role] === 'mismatch') return '';
        const sum = kids.reduce((a, x) => a + x.amount, 0);
        if (sum !== tot.amount) return '';
        return `<div class="mbar"><div class="mbar-head"><span>${label}</span><span class="num">${yen(tot.amount)}</span></div>
          <div class="mbar-track" role="img" aria-label="${label}の内訳">${kids.map((x, i) => `<span class="m${Math.min(i, 7)} grow" style="flex:${x.amount}" data-tip="${esc(x.label)}：${yen(x.amount)}（${pct(x.amount, sum)}%）"></span>`).join('')}</div>
          <div class="mkeys">${kids.map((x, i) => `<span><i class="m${Math.min(i, 7)}"></i>${esc(x.label)} ${pct(x.amount, sum)}%</span>`).join('')}</div></div>`;
      };
      const unit = mo.unit === 1000 ? '千円' : '円';
      const trs = mo.rows.map((x) => {
        const cls = ['income', 'expense', 'balance'].includes(x.role) ? 'tot' : x.lv === 2 ? 'lv2' : x.lv === 1 ? 'lv1' : '';
        const cells = mo.plan_actual
          ? `<td class="a">${x.plan != null ? num(x.plan) : ''}</td><td class="a">${x.amount != null ? num(x.amount) : ''}</td><td class="a">${x.diff != null ? num(x.diff) : ''}</td>`
          : `<td class="a">${x.amount != null ? num(x.amount) : ''}</td>`;
        return `<tr class="${cls}"><td>${esc(x.label)}</td>${cells}<td class="n">${esc(x.note || '')}</td></tr>`;
      }).join('');
      const bad = (mo.checks || []).filter((c) => !c.ok);
      moneyHtml = `<p class="src">報告書の「指定管理に関する業務の収支」${mo.tax ? `（${esc(mo.tax)}）` : ''}から。${mo.title ? esc(mo.title) + '。' : ''}${mo.sheet ? '' : src('money')}</p>
        ${bar('income', 'in', '収入')}${bar('expense', 'out', '支出')}
        ${mo.balance != null ? `<p><span class="balance"><span>${esc((mo.rows.find((x) => x.role === 'balance') || {}).label || '収支差額')}</span><span class="num">${yen(mo.balance)}</span></span></p>` : ''}
        <details class="fold"${mo.rows.length <= 14 ? ' open' : ''}><summary>収支の表（原本の項目のまま）</summary><div class="fold-in scroll-x">
          <table class="mt${mo.plan_actual ? ' pa' : ''}"><thead><tr><th>項目</th>${mo.plan_actual ? '<th style="text-align:right">計画</th><th style="text-align:right">実績</th><th style="text-align:right">計画−実績</th>' : `<th style="text-align:right">金額（${unit}）</th>`}<th>備考</th></tr></thead><tbody>${trs}</tbody></table></div></details>
        ${bad.length ? `<p class="note-check"><b>原本のまま載せています：</b>${bad.map((c) => `${esc(c.what)}を計算すると ${num(c.got)} ですが、表では ${num(c.expect)} です。`).join('')}</p>` : ''}
        ${mo.outside ? `<p class="note-check">原本の表では、「${mo.outside.map(esc).join('」「')}」は支出の合計に入っていません。収入から支出とこれらを引くと、差額の欄の金額になります。</p>` : ''}
        ${mo.rest && mo.rest.length ? renderBlocks(mo.rest) : ''}`;
    }

    // 3年のうつりかわり
    const ys = state.ix.years.map((y) => y.year);
    const before = (y) => { for (let k = y - 1; k >= ys[0]; k--) if (Y(f, k)) return Y(f, k); return null; };
    const cell = (y, fn) => { const s = Y(f, y); return `<td class="${y === year ? 'cur' : ''}">${s ? fn(s, before(y)) : '<span class="muted">報告なし</span>'}</td>`; };
    const delta = (a, b, unit, digits) => {
      if (a == null || b == null) return '';
      const dlt = Math.round((a - b) * (digits ? 10 : 1)) / (digits ? 10 : 1);
      if (!dlt) return '<span class="delta muted">±0</span>';
      return `<span class="delta">${dlt > 0 ? '▲' : '▼'}${Math.abs(dlt).toLocaleString('ja-JP')}${unit}</span>`;
    };
    const trend = `<div class="scroll-x"><table class="trend"><thead><tr><th></th>${ys.map((y) => `<th>${Y(f, y) ? `<a href="${flink(id, y)}">${wareki(y)}</a>` : wareki(y)}</th>`).join('')}</tr></thead><tbody>
      <tr><th scope="row">運営者</th>${ys.map((y) => cell(y, (s, pv) => `${esc(s.op || '—')}${pv && pv.op && pv.op !== s.op ? ' <span class="tag" style="background:var(--yellow);color:#1d1b19">交代</span>' : ''}`)).join('')}</tr>
      ${ys.some((y) => scopeNotes(Y(f, y)).length) ? `<tr><th scope="row">報告の範囲</th>${ys.map((y) => cell(y, (s) => scopeNotes(s).map((n) => esc(n.long)).join('<br>') || '<span class="muted">通年・1施設</span>')).join('')}</tr>` : ''}
      <tr><th scope="row">総合評価</th>${ys.map((y) => cell(y, (s) => stamp(s.grade, 'sm') + (s.gap ? `<p class="gap-note" style="margin:6px 0 0">${esc(gapNote(s))}</p>` : ''))).join('')}</tr>
      <tr><th scope="row">点数</th>${ys.map((y) => cell(y, (s, pv) => s.total != null ? `<span class="num" style="font-size:1.15rem">${s.total}/${s.max}</span>（${scorePct(s)}%）${pv ? delta(scorePct(s), scorePct(pv), 'pt', 1) : ''}${pv && pv.max !== s.max ? '<br><span class="small muted">配点（満点）が前の年度とちがいます</span>' : ''}` : '—')).join('')}</tr>
      <tr><th scope="row">苦情・要望・事故</th>${ys.map((y) => cell(y, (s) => s.voices && Object.keys(s.voices).length ? Object.entries(s.voices).map(([k, n]) => `${esc(k)} <b class="num">${n}</b>`).join('　') + (s.voices_sum ? '<br><span class="small muted">内訳を足した数</span>' : '') : '—')).join('')}</tr>
      ${ys.some((y) => Y(f, y) && Y(f, y).rate) ? `<tr><th scope="row">利用率（合計）</th>${ys.map((y) => cell(y, (s, pv) => s.rate ? `<span class="num" style="font-size:1.15rem">${s.rate.rate}%</span>${pv && pv.rate ? delta(s.rate.rate, pv.rate.rate, 'pt', 1) : ''}` : '—')).join('')}</tr>` : ''}
      <tr><th scope="row">収入</th>${ys.map((y) => cell(y, (s) => s.income != null ? yenShort(s.income) : '—')).join('')}</tr>
      <tr><th scope="row">支出</th>${ys.map((y) => cell(y, (s) => s.expense != null ? yenShort(s.expense) : '—')).join('')}</tr>
      <tr><th scope="row">収入のうち<br>指定管理料</th>${ys.map((y) => cell(y, (s) => s.fee != null ? yenShort(s.fee) : `<span class="small muted">${esc(s.fee_none || '—')}</span>`)).join('')}</tr>
    </tbody></table></div>`;

    const long = (b) => blocksLength(b) > 1400;
    const secs = [
      ['s-eval', '区の評価', 'Evaluation', evalHtml],
      ['s-relay', 'これからの課題と、その後', 'Relay', steps.length ? `<p class="src">区は毎年「今後の対応」を書き、次の年度に、どう取り組んだかを確かめています。${src('eval')}</p><div class="relay">${steps.join('')}</div>` : '<p>この年度の報告には、今後の対応の記載がありません。</p>'],
      ['s-voice', '寄せられた声と、こたえ', 'Voice & Answer', voiceHtml],
      ['s-use', 'どう使われた？', 'Usage', `<p class="src">報告書の「${esc(d.usage_title || '業務実績、利用状況に関する事項')}」から。${src('usage')}</p>` + (d.rate ? `<p><span class="balance"><span>利用率（合計）</span><span class="num">${d.rate.rate}%</span>${d.rate.prev != null ? `<span class="small">前年度 ${d.rate.prev}%</span>` : ''}</span></p>` : '') + (d.usage.length ? clip(renderBlocks(d.usage), long(d.usage)) : '<p>記載がありません。</p>')],
      ['s-money', 'お金の出入り', 'Money', moneyHtml],
      ['s-plan', '1年間のとりくみ', 'Activities', `<p class="src">報告書の「事業計画書で提案した事業等の実施状況」から。${src('plan')}</p>` + (d.plan.length ? clip(renderBlocks(d.plan), long(d.plan)) : '<p>記載がありません。</p>')],
      ['s-self', '運営者のふりかえり', 'Self review', `<p class="src">指定管理者が自分で書いた「事業実績の評価と改善の取組み」です。${src('self')}</p>` + (d.self.length ? `<div class="quote"><h3>${Art.face('staff')}${esc(d.operator || '指定管理者')}</h3>${clip(renderBlocks(d.self), long(d.self))}</div>` : '<p>記載がありません。</p>')],
      ['s-trend', '3年のうつりかわり', '3 years', trend],
      ['s-about', '施設のあらまし', 'Outline', `<div class="kv">
          <div><b>指定管理者</b>${esc(d.operator || '—')} <span class="tag">${esc(kind)}</span><br><a class="small" href="${link('op')}?name=${encodeURIComponent(d.operator || '')}">この運営者のほかの施設</a></div>
          <div><b>指定期間</b>${d.period ? `${dateJa(d.period[0])}〜${dateJa(d.period[1])}` : esc(d.period_raw || '—')}</div>
          <div><b>担当する課</b>${esc((d.dept || []).join(' ') || '—')}</div>
          <div><b>報告を受ける委員会</b>${esc(d.committee || '—')}</div></div>
          ${d.overview.length ? clip(renderBlocks(d.overview), long(d.overview)) : ''}
          ${(d.appendix || []).map((a, i) => `<details class="fold"><summary>別紙 ${i + 1}（PDFの${a.page}ページめ）</summary><div class="fold-in"><p class="src" style="margin-top:10px">大きな表は、列がずれて見えることがあります。${pdfLink(d, a.page, '原本のこのページを開く')}</p>${renderBlocks(a.blocks)}</div></details>`).join('')}`],
      ['s-src', '原本', 'Source', `<p>${wareki(year)}の事業報告書の ${d.printed}ページ（PDFでは${d.page}〜${d.page + d.pages - 1}ページめ）にあります。</p>
        <p><a class="btn" href="${d.pdf}#page=${d.page}" target="_blank" rel="noopener">区の報告書（PDF）のこの施設のページを開く</a></p>
        <p class="small muted">文章は報告書のとおりに写し、行の折り返しだけをつないでいます。表は、罫線と文字の位置から組み立て直しているため、原本とは区切りがちがって見えることがあります。</p>`],
    ];
    const short = { 's-eval': '区の評価', 's-relay': '課題とその後', 's-voice': '声とこたえ', 's-use': '利用', 's-money': 'お金', 's-plan': 'とりくみ', 's-self': 'ふりかえり', 's-trend': '3年の比較', 's-about': 'あらまし', 's-src': '原本' };
    const nav = `<nav class="f-nav" aria-label="このページの目次">${secs.map(([sid, t], i) => `<a href="${flink(id, year)}" data-go="${sid}"><span class="num">${String(i + 1).padStart(2, '0')}</span>${t}</a>`).join('')}</nav>`;
    // せまい画面では、右の目次のかわりに、上に付いてくる章の近道を出す
    const chips = `<nav class="f-chips" aria-label="このページの章へ移動"><span class="f-chips-in">${secs.map(([sid]) => `<a href="${flink(id, year)}" data-go="${sid}">${short[sid]}</a>`).join('')}</span></nav>`;
    app.innerHTML = heroTop + chips + `<div class="f-layout"><div><div class="wrap-in">${glance}
      ${secs.map(([sid, t, en, body]) => `<section class="f-sec" id="${sid}">${secHead(en, t)}${body}</section>`).join('')}
      <p style="margin:26px 0"><a class="btn ghost" href="${link('find')}?cat=${f.cat}">${esc(cat.name)}のほかの施設を見る</a></p>
      </div></div>${nav}</div>`;
    // いま読んでいる章に印をつける（右の目次と、スマホの章の近道）
    const marks = [...app.querySelectorAll('.f-nav a, .f-chips a')];
    const chipBox = app.querySelector('.f-chips');
    let cur = null;
    const spy = () => {
      const line = (parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 80) + 60;
      let now = null;
      secs.forEach(([sid]) => { const el = document.getElementById(sid); if (el && el.getBoundingClientRect().top <= line) now = sid; });
      if (now === cur) return;
      cur = now;
      marks.forEach((a) => a.classList.toggle('on', a.dataset.go === cur));
      const chip = chipBox.querySelector('a.on');
      if (chip && chipBox.scrollWidth > chipBox.clientWidth) chipBox.scrollTo({ left: chip.offsetLeft - (chipBox.clientWidth - chip.offsetWidth) / 2, behavior: 'instant' });
    };
    state.onScroll = spy;
    spy();
  }

  // ---------------------------------------------------------------- 運営者
  function operators(r) {
    title('運営者');
    const year = state.year;
    const want = r.q.get('name') || '';
    const map = new Map();
    listed(year).forEach((f) => { const op = Y(f).op || '（記載なし）'; if (!map.has(op)) map.set(op, []); map.get(op).push(f); });
    const rows = [...map.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0], 'ja'));
    const kinds = {};
    rows.forEach(([op, fs]) => { const k = operatorKind(op); kinds[k] = kinds[k] || { ops: 0, fs: 0 }; kinds[k].ops++; kinds[k].fs += fs.length; });
    const kindRows = Object.entries(kinds).sort((a, b) => b[1].fs - a[1].fs);
    const maxK = Math.max(...kindRows.map(([, v]) => v.fs));
    // 運営者が替わった施設
    const ys = state.ix.years.map((y) => y.year);
    const changes = [];
    state.ix.facilities.forEach((f) => {
      let before = null;      // 報告のない年度は飛ばして、ひとつ前の報告とくらべる
      ys.forEach((y) => {
        const b = Y(f, y);
        if (!b || !b.op) return;
        if (before && before.op !== b.op) changes.push({ f, y, from: before.op, to: b.op });
        before = b;
      });
    });
    changes.sort((a, b) => a.y - b.y || a.f.no - b.f.no);
    // 報告のあと（区の施設一覧）で、指定管理者の名前が変わったもの
    const lastY = ys[ys.length - 1];
    const later = state.ix.opendata ? state.ix.facilities.map((f) => ({ f, a: afterReport(f, lastY) }))
      .filter(({ a }) => a && !a.missing && !a.same) : [];
    app.innerHTML = `<section class="sec"><div class="wrap">
      ${secHead('Operators', 'だれが運営している？', `<span class="pill">${wareki(year)}</span>`)}
      <p class="sec-lead">${wareki(year)}は、${map.size}の団体が、報告${listed(year).length}件ぶんの施設を運営していました。名前の書き方は、（株）を株式会社にするなど、そろえています。</p>
      <div class="two" style="margin-bottom:28px">
        <div class="panel"><h3>団体の種類</h3>${kindRows.map(([k, v]) => `<div class="hbar"><span><b>${esc(k)}</b>（${v.ops}団体）</span><span class="bar grow" style="width:${(v.fs / maxK) * 100}%"></span><span class="num">${v.fs}<small>件</small></span></div>`).join('')}
          <p class="small muted" style="margin:8px 0 0">団体の名前から分けたものです。数字は報告の件数です。</p></div>
        <div class="panel"><h3>運営者が替わった施設</h3>${changes.length ? changes.map((c) => `<div class="termline"><b>${wareki(c.y)}から</b><div><a href="${flink(c.f.id, c.y)}"><b>${esc(c.f.name)}</b></a><br><span class="small">${esc(c.from)} → ${esc(c.to)}</span></div></div>`).join('') : '<p>3年分の報告のなかでは、ありません。</p>'}
          ${later.length ? `${later.map(({ f, a }) => `<div class="termline"><b>${jaYM(a.rows[0].from)}から</b><div><a href="${flink(f.id, lastY)}"><b>${esc(f.name)}</b></a><br><span class="small">${esc(Y(f, lastY).op)} → ${a.rows.map((x) => esc(x.op)).join('、')}</span></div></div>`).join('')}
          <p class="small muted" style="margin:8px 0 0">${jaYM(later[0].a.rows[0].from)}からの分は、報告書ではなく${odLink()}によるものです。</p>` : ''}</div>
      </div>
      <div class="filters open-always"><div class="filters-in" style="border-top:0">
        <div class="row"><span>さがす</span><input type="search" id="opq" placeholder="団体の名前・施設の名前" aria-label="団体の名前や施設の名前でしぼる" autocomplete="off"></div>
        <div class="row"><span>種類</span><div class="pills"><button type="button" class="pill" data-k="" aria-pressed="true">すべて</button>${kindRows.map(([k, v]) => `<button type="button" class="pill" data-k="${esc(k)}" aria-pressed="false">${esc(k)}（${v.ops}）</button>`).join('')}</div></div>
      </div></div>
      <div class="result-head"><span id="opcount" role="status"></span></div>
      <div class="op-list">${rows.map(([op, fs]) => `<div class="op-row${op === want ? ' hit' : ''}" data-kind="${esc(operatorKind(op))}" data-text="${esc(fold(op + ' ' + fs.map((f) => f.name + ' ' + (f.kana || '')).join(' ')))}">
        <div><h3>${esc(op)}</h3><span class="tag">${esc(operatorKind(op))}</span> <span class="n">${fs.length}</span><small>件</small></div>
        <div class="op-fac">${fs.map((f) => `<a href="${flink(f.id)}">${stamp(Y(f).grade)}${esc(f.name)}</a>`).join('')}</div></div>`).join('')}</div>
      <div class="empty" id="opempty" hidden><p><b>条件に合う団体がありません。</b></p><p><button type="button" class="btn" id="opclear">条件を解除する</button></p></div>
    </div></section>`;
    const input = document.getElementById('opq');
    let kind = '';
    const apply = () => {
      const key = fold(input.value);
      let n = 0;
      app.querySelectorAll('.op-row').forEach((row) => {
        const ok = (!kind || row.dataset.kind === kind) && (!key || row.dataset.text.includes(key));
        row.hidden = !ok;
        if (ok) n++;
      });
      document.getElementById('opcount').textContent = `${n}団体${n < rows.length ? `（${rows.length}団体のうち）` : ''}`;
      document.getElementById('opempty').hidden = n > 0;
      app.querySelectorAll('[data-k]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.k === kind)));
    };
    ['input', 'change', 'search'].forEach((ev) => input.addEventListener(ev, apply));
    app.querySelectorAll('[data-k]').forEach((b) => b.addEventListener('click', () => { kind = b.dataset.k; apply(); }));
    document.getElementById('opclear').addEventListener('click', () => { kind = ''; input.value = ''; apply(); input.focus(); });
    apply();
    if (want) { const el = app.querySelector('.op-row.hit'); if (el) requestAnimationFrame(() => el.scrollIntoView({ behavior: 'instant', block: 'center' })); }
  }

  // ---------------------------------------------------------------- 全体
  function overview(r) {
    title('全体を見る');
    const year = state.year;
    const fs = listed(year);
    const ys = state.ix.years.map((y) => y.year);
    // 評価の分布。点・目盛り・境界線を、同じものさし（lo〜100％）で置く
    const scored = fs.filter((f) => scorePct(Y(f)) != null);
    const minP = Math.min(...scored.map((f) => scorePct(Y(f))), 60);
    const lo = Math.max(0, Math.min(60, Math.floor(minP / 10) * 10));
    const X = (v) => ((Math.max(lo, v) - lo) / (100 - lo)) * 100;
    const ticks = [];
    for (let v = lo; v <= 100; v += 10) ticks.push(v);
    const lines = { 60: 'B', 70: 'A', 80: 'S' };
    const mark = (f) => { const n = scopeNotes(Y(f)); return n.length ? '（' + n.map((x) => x.short).join('・') + '）' : ''; };
    const dots = scored.map((f) => {
      const s = Y(f); const p = scorePct(s);
      return `<a href="${flink(f.id)}" class="${s.partial ? 'part' : ''}" data-cat="${f.cat}" data-id="${f.id}" style="left:${X(p)}%;${ccStyle(f)}" data-tip="${esc(f.name)}：${s.total}/${s.max}点（${p}%）・${s.grade}${esc(mark(f))}" aria-label="${esc(f.name)} ${p}パーセント 総合評価${s.grade}${esc(mark(f))}"></a>`;
    }).join('');
    const rowsList = scored.map((f) => {
      const s = Y(f); const p = scorePct(s);
      return `<li data-cat="${f.cat}"><a href="${flink(f.id)}">${stamp(s.grade)}<span class="sl-name">${esc(f.name)}${scopeTags(s) ? ' ' + scopeTags(s) : ''}</span>
        <span class="sl-bar" aria-hidden="true">${ticks.slice(1, -1).map((v) => `<i style="left:${X(v)}%"></i>`).join('')}<b style="left:${X(p)}%;${ccStyle(f)}"></b></span>
        <span class="num sl-p">${p}<small>%</small></span><span class="small muted sl-s">${s.total}/${s.max}点</span></a></li>`;
    }).join('');
    const catCount = state.ix.categories.map((c) => [c, scored.filter((f) => f.cat === c.id).length]).filter(([, n]) => n);
    // 分類ごとの平均
    const cmap = new Map();
    fs.forEach((f) => (Y(f).cats || []).forEach(([label, sc, mx]) => {
      if (sc == null || !mx) return;
      const key = label.replace('取り組み', '取組み');
      if (!cmap.has(key)) cmap.set(key, { s: 0, m: 0, n: 0 });
      const o = cmap.get(key); o.s += sc; o.m += mx; o.n++;
    }));
    const crow = [...cmap.entries()].filter(([, o]) => o.n >= 3).sort((a, b) => b[1].n - a[1].n || b[1].s / b[1].m - a[1].s / a[1].m);
    // 声
    const vrow = ys.map((y) => {
      const t = { 苦情: 0, 要望: 0, 事故: 0, mix: 0, n: 0 };
      listed(y).forEach((f) => { const v = Y(f, y).voices; if (!v || !Object.keys(v).length) return; t.n++; Object.entries(v).forEach(([k, n]) => { if (k === '苦情・要望') t.mix += n; else if (k in t) t[k] += n; }); });
      return [y, t];
    });
    // 指定管理料。行がある報告だけを足す（0円と書かれているものも「行がある」に入れる）
    const hasFee = fs.filter((f) => Y(f).fee != null);
    const noFee = fs.filter((f) => Y(f).fee == null);
    const zeroFee = hasFee.filter((f) => Y(f).fee === 0);
    const fee = hasFee.filter((f) => Y(f).fee > 0).sort((a, b) => Y(b).fee - Y(a).fee);
    const feeSum = hasFee.reduce((a, f) => a + Y(f).fee, 0);
    const maxFee = fee.length ? Y(fee[0]).fee : 1;
    const byCat = state.ix.categories.map((c) => [c, hasFee.filter((f) => f.cat === c.id)]).map(([c, l]) => [c, l.reduce((a, f) => a + Y(f).fee, 0), l.length]).sort((a, b) => b[1] - a[1]);
    const maxCat = Math.max(...byCat.map(([, v]) => v), 1);
    // 報告の範囲
    const bundles = fs.filter((f) => Y(f).bundle);
    const partials = fs.filter((f) => Y(f).partial);
    // 指定期間の終わり
    const ends = new Map();
    fs.forEach((f) => { const p = Y(f).period; if (!p) return; const e = fiscal(p[1]); if (!ends.has(e)) ends.set(e, []); ends.get(e).push(f); });
    const endRows = [...ends.entries()].sort((a, b) => a[0] - b[0]);

    app.innerHTML = `<section class="sec"><div class="wrap">
      ${secHead('Overview', '全体を見る', `<span class="pill">${wareki(year)}</span>`)}
      <div class="panel scope-panel" id="s-scope">
        <h3>このページの数え方：「報告${fs.length}件」</h3>
        <p>このサイトは、報告書の「対象施設一覧」の1行を<b>報告1件</b>として数えています。${wareki(year)}は${fs.length}件です。建物の数とは同じではありません。</p>
        <div class="scope-cols">
          <div><span class="num big">${fs.length - bundles.length}</span><small>件</small><p>1つの施設で1件の報告</p></div>
          <div><span class="num big">${bundles.length}</span><small>件</small><p>いくつかの施設・場所をまとめて1件の報告</p></div>
          ${partials.length ? `<div><span class="num big">${partials.length}</span><small>件</small><p>年度の途中からの実績（上の${fs.length}件にふくむ）</p></div>` : ''}
        </div>
        <details class="more"><summary>まとめて1件になっている報告（${bundles.length}件）${partials.length ? 'と、年度の途中からの報告' : ''}を見る</summary>
          <ul class="plain">${bundles.map((f) => `<li><a href="${flink(f.id)}">${esc(f.name)}</a>：${esc(Y(f).bundle.text)}</li>`).join('')}
          ${partials.map((f) => `<li><a href="${flink(f.id)}">${esc(f.name)}</a>：${esc(dateJa(Y(f).partial.from))}から。${wareki(year)}の実績は${Y(f).partial.months}か月ぶんです。</li>`).join('')}</ul>
          <p class="small muted">まとめ方は、報告書の施設名と施設の概要から読みとったものです。くらべるときは、1件の大きさがちがうことに気をつけてください。</p>
        </details>
      </div>
      <div class="two">
        <div class="panel"><h3>総合評価のうつりかわり</h3>${ys.map((y) => `<div class="gbar-row"><span>${wareki(y)}</span>${gbar(gradeCounts(y))}</div>`).join('')}
          <div class="legend">${['S', 'A', 'B', 'C'].map((g) => `<span><i style="background:var(--g-${g.toLowerCase()})"></i>${g}：${GRADE_RULE[g]}</span>`).join('')}</div>
          <p class="small muted" style="margin:8px 0 0">数字は報告の件数です。</p></div>
        <div class="panel"><h3>寄せられた声の件数</h3><div class="scroll-x"><table class="trend"><thead><tr><th></th><th>苦情</th><th>要望</th><th>事故</th><th>苦情・要望<br><span class="small">（分けずに記載）</span></th></tr></thead><tbody>
          ${vrow.map(([y, t]) => `<tr><th scope="row">${wareki(y)}</th><td class="num">${t.苦情}</td><td class="num">${t.要望}</td><td class="num">${t.事故}</td><td class="num">${t.mix}</td></tr>`).join('')}</tbody></table></div>
          <p class="small muted" style="margin:8px 0 0">${vrow.every(([y, t]) => t.n === listed(y).length) ? '3年度とも、すべての報告に件数が書かれていて、それを足した数です。' : `件数が書かれている報告（${vrow.map(([y, t]) => `${warekiShort(y)} ${t.n}／${listed(y).length}件`).join('、')}）を足した数です。`}施設によって数え方（要望を数えるか、など）がちがうので、施設どうしを件数で比べるのには向きません。</p></div>
      </div>
    </div></section>

    <section class="sec alt" id="s-score"><div class="wrap">
      ${secHead('Scores', '報告ごとの点（配点に対する％）')}
      <p class="sec-lead">点1つが報告1件です。色は施設の種類。配点（満点）は施設の種類によってちがうので、％で並べています。点線は総合評価の基準（60％からB、70％からA、80％からS）です。</p>
      <div class="strip-tools">
        <div class="pills" role="group" aria-label="施設の種類でしぼる"><button type="button" class="pill" data-sc="" aria-pressed="true">すべて（${scored.length}）</button>${catCount.map(([c, n]) => `<button type="button" class="pill" data-sc="${c.id}" aria-pressed="false"><span class="dot" style="--dot:${Art.CAT_COLOR[c.id]}"></span>${esc(c.name)}（${n}）</button>`).join('')}</div>
        <div class="seg" role="group" aria-label="表示の切りかえ"><button type="button" data-sv="dots" aria-pressed="true">点で見る</button><button type="button" data-sv="list" aria-pressed="false">名前つきの一覧で見る</button></div>
      </div>
      <div id="sv-dots">
        <div class="strip-box"><div class="strip">
          ${ticks.map((v) => `<span class="tick${lines[v] ? ' line' : ''}" style="left:${X(v)}%">${lines[v] ? `<b>${lines[v]}</b>` : ''}<em>${v}%</em></span>`).join('')}
          ${dots}
        </div></div>
        <p class="strip-hint" id="stripHint" hidden>← 図は横に動かせます →</p>
        <div class="strip-read" id="stripRead" role="status"><span class="muted">点をえらぶと、ここに名前と点が出て、その施設のページへ進めます。</span></div>
        ${partials.length ? `<p class="small muted" style="margin:6px 0 0"><span class="dot-sample part"></span> ふちが点線の点は、年度の途中からの実績（${partials.map((f) => esc(f.name)).join('、')}）です。通年の報告とは、そのまま比べられません。</p>` : ''}
      </div>
      <div id="sv-list" hidden>
        <p class="small muted" style="margin:0 0 8px">報告書に載っている順です。たて線は ${ticks.slice(1, -1).join('・')}％。</p>
        <ol class="score-list">${rowsList}</ol>
      </div>
    </div></section>

    <section class="sec"><div class="wrap">
      ${secHead('By category', '評価の分類ごとに見ると')}
      <p class="sec-lead">評価の表は「施設の維持管理」「サービス向上の取組み」などの分類に分かれています。同じ名前の分類について、点の合計を配点の合計で割りました（3件以上の報告で使われている分類だけ）。評価の分類や項目は施設の種類でちがうので、分類ごとに使っている報告の数を添えています。</p>
      <div class="panel">${crow.map(([label, o]) => `<div class="hbar"><span><b>${esc(label)}</b>（報告${o.n}件）</span><span class="bar grow" style="width:${(o.s / o.m) * 100}%;--cc:var(--g-a)"></span><span class="num">${pct(o.s, o.m)}%</span></div>`).join('')}</div>
    </div></section>

    <section class="sec alt" id="s-fee"><div class="wrap">
      ${secHead('Money', '区が払った指定管理料')}
      <p class="sec-lead">${wareki(year)}の報告${fs.length}件のうち、収支の表に「指定管理料」の行がある<b>${hasFee.length}件</b>を足すと、<b>${yenShort(feeSum)}</b>（${yen(feeSum)}）です。${zeroFee.length ? `このうち${zeroFee.map((f) => esc(f.name)).join('、')}は、表に「0円」と書かれています。` : ''}残りの${noFee.length}件は、行がないので足していません。利用料金などで運営費をまかなう施設は、指定管理料が小さくなります。</p>
      <div class="panel fee-scope">
        <h3>集計に入れていない報告（${noFee.length}件）</h3>
        <div class="tbl"><div class="tbl-scroll" tabindex="0" role="region" aria-label="指定管理料の集計に入れていない報告"><table><thead><tr><th>報告</th><th>理由</th><th>収支の表の収入の行（原本のまま）</th></tr></thead><tbody>
          ${noFee.map((f) => `<tr><th scope="row"><a href="${flink(f.id)}?go=s-money">${esc(f.name)}</a></th><td>${esc(Y(f).fee_none || '')}</td><td>${(Y(f).fee_rows || []).map((x) => `${esc(x.label)} <span class="nw">${x.amount != null ? yen(x.amount) : ''}</span>${x.note ? `<br><span class="small muted">${esc(x.note)}${x.note.length >= 60 ? '…' : ''}</span>` : ''}`).join('<br>')}</td></tr>`).join('')}
        </tbody></table></div></div>
        <p class="small muted" style="margin:8px 0 0">「受託事業収入」のように、区からのお金が別の名前の行に書かれている報告もあります。行の名前がちがうものを指定管理料とみなして足すことは、していません。<a href="${link('find')}?sort=fee">${hasFee.length}件の金額を一覧で見る</a></p>
      </div>
      <div class="two">
        <div class="panel"><h3>施設の種類ごと</h3>${byCat.filter(([, v]) => v > 0).map(([c, v, n]) => `<div class="hbar"><a href="${link('find')}?cat=${c.id}&sort=fee">${esc(c.name)}（${n}件）</a><span class="bar grow" style="width:${(v / maxCat) * 100}%;--cc:${Art.CAT_COLOR[c.id]}"></span><span class="num">${yenShort(v)}</span></div>`).join('')}</div>
        <div class="panel"><h3>大きい順（上位15件）</h3>${fee.slice(0, 15).map((f) => `<div class="hbar"><a href="${flink(f.id)}">${esc(f.name)}${Y(f).bundle && Y(f).bundle.n ? `（${Y(f).bundle.n}${Y(f).bundle.unit}）` : Y(f).partial ? `（${Y(f).partial.months}か月ぶん）` : ''}</a><span class="bar grow" style="width:${(Y(f).fee / maxFee) * 100}%;${ccStyle(f)}"></span><span class="num">${yenShort(Y(f).fee)}</span></div>`).join('')}
          <p style="margin:10px 0 0"><a class="btn ghost" href="${link('find')}?sort=fee">${hasFee.length}件ぜんぶ見る</a></p></div>
      </div>
    </div></section>

    <section class="sec"><div class="wrap">
      ${secHead('Terms', '指定期間は、いつまで？')}
      <p class="sec-lead">指定管理者は、期間を決めて選ばれます（多くは5年間）。期間が終わる年度には、次の期間の運営者を選びなおします。${wareki(year)}の報告に書かれた期間を、終わる年度ごとに並べました。</p>
      <div class="panel">${endRows.map(([e, list]) => `<div class="termline"><b>${wareki(e)}末<br><span class="small">（令和${e - 2017}年3月）</span></b><div class="op-fac">${list.map((f) => { const a = afterReport(f, year); return `<a href="${flink(f.id)}" style="padding-left:10px">${esc(f.name)}${a ? `<small class="after-mark${a.same ? '' : ' other'}">→ ${a.missing ? '一覧に載っていない' : a.same ? '同じ団体で次の期間へ' : '別の名前の団体へ'}</small>` : ''}</a>`; }).join('')}</div></div>`).join('')}
        ${fs.some((f) => afterReport(f, year)) ? `<p class="small muted" style="margin:10px 0 0">「→」は、その後どうなったかです。${odLink()}で確かめました（報告書とは別の資料です）。</p>` : ''}</div>
    </div></section>`;

    // 点が重ならないように積む。しぼりこみで見えている点だけを数える
    const strip = app.querySelector('.strip');
    const read = document.getElementById('stripRead');
    let cat = '';
    let picked = null;
    function stackDots() {
      if (!strip.clientWidth) return;
      const w = strip.clientWidth;
      const size = parseFloat(getComputedStyle(strip).getPropertyValue('--dot')) || 20;
      const levels = [];
      let top = 0;
      [...strip.querySelectorAll('a')].filter((a) => !a.hidden).map((a) => ({ a, x: (parseFloat(a.style.left) / 100) * w })).sort((p, q) => p.x - q.x).forEach(({ a, x }) => {
        let lv = 0;
        while (levels[lv] != null && x - levels[lv] < size) lv++;
        levels[lv] = x;
        a.style.bottom = (lv * size + 2) + 'px';
        top = Math.max(top, lv);
      });
      strip.style.height = Math.max(64, (top + 1) * size + 34) + 'px';
      // 図が画面より広いとき（スマホ）は、点が集まっているあたりを最初に見せる
      const box = strip.parentElement;
      const wide = box.scrollWidth > box.clientWidth + 2;
      document.getElementById('stripHint').hidden = !wide;
      if (wide && !box.dataset.placed) {
        const xs = [...strip.querySelectorAll('a')].filter((a) => !a.hidden).map((a) => (parseFloat(a.style.left) / 100) * w).sort((p, q) => p - q);
        if (xs.length) box.scrollLeft = xs[Math.floor(xs.length / 2)] + 24 - box.clientWidth / 2;
        box.dataset.placed = '1';
      }
    }
    const show = (a) => {
      const f = state.byId[a.dataset.id]; const s = Y(f);
      strip.querySelectorAll('a.on').forEach((x) => x.classList.remove('on'));
      a.classList.add('on');
      picked = a;
      read.innerHTML = `${stamp(s.grade)}<span><b>${esc(f.name)}</b>${scopeTags(s) ? ' ' + scopeTags(s) : ''}<br><span class="small">${esc(catOf(f).name)}・${s.total}/${s.max}点（${scorePct(s)}%）</span></span><a class="btn sm" href="${flink(f.id)}">この施設のページへ</a>`;
    };
    strip.addEventListener('mouseover', (e) => { const a = e.target.closest('a'); if (a) show(a); });
    strip.addEventListener('focusin', (e) => { const a = e.target.closest('a'); if (a) show(a); });
    // 指でさわる画面では、1回めは名前を出すだけ。2回めでページへ行く。
    // （タップでも mouseover が先に来るので、「押した点」は click だけで覚える）
    let tapped = null;
    strip.addEventListener('click', (e) => {
      const a = e.target.closest('a');
      if (!a) return;
      if (window.matchMedia('(hover: none)').matches && tapped !== a) { e.preventDefault(); tapped = a; show(a); }
    });
    const setCat = (c) => {
      cat = c;
      app.querySelectorAll('[data-sc]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.sc === cat)));
      strip.querySelectorAll('a').forEach((a) => { a.hidden = !!cat && a.dataset.cat !== cat; });
      app.querySelectorAll('.score-list li').forEach((li) => { li.hidden = !!cat && li.dataset.cat !== cat; });
      if (picked && picked.hidden) { picked.classList.remove('on'); picked = null; read.innerHTML = '<span class="muted">点をえらぶと、ここに名前と点が出て、その施設のページへ進めます。</span>'; }
      stackDots();
    };
    const setView = (v) => {
      app.querySelectorAll('[data-sv]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.sv === v)));
      document.getElementById('sv-dots').hidden = v !== 'dots';
      document.getElementById('sv-list').hidden = v !== 'list';
      try { sessionStorage.setItem('shisetsu-scoreview', v); } catch (e) { /* 保存できなくても動く */ }
      if (v === 'dots') stackDots();
    };
    app.querySelectorAll('[data-sc]').forEach((b) => b.addEventListener('click', () => setCat(b.dataset.sc)));
    app.querySelectorAll('[data-sv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.sv)));
    let view = 'dots';
    try { view = sessionStorage.getItem('shisetsu-scoreview') || 'dots'; } catch (e) { /* 既定のまま */ }
    setView(view === 'list' ? 'list' : 'dots');
    stackDots();
    state.onResize = stackDots;
  }

  // ---------------------------------------------------------------- このサイトについて
  function about() {
    title('このサイトについて');
    const c = state.ix.checks;
    const ng = c.ng || [];
    const pairs = Object.entries(c.glyph_fix.pairs).filter(([k]) => /[一-鿿]/.test(k)).sort((a, b) => b[1] - a[1]).map(([k]) => k).join('、');
    app.innerHTML = `<section class="sec"><div class="wrap prose">
      ${secHead('About', 'このサイトについて')}
      <p>世田谷区が公表している「<a href="${state.ix.source}" target="_blank" rel="noopener">指定管理施設事業報告</a>」（令和5・6・7年度）を、施設ごとに読みやすくまとめた、<b>区とは関係のない非公式のサイト</b>です。「いつも使う施設は、だれが運営していて、どんな課題があるのか。区はどう見ているのか」を、報告書を何百ページもめくらずに確かめられるようにしました。</p>
      <p>施設の運営にたずさわる人たちの毎年の取組みと、それを確かめる区の仕事が、見えるようになることを目指しています。良し悪しの判定は、このサイトではしていません。載せている評価は、すべて区の所管課が報告書に書いたものです。</p>

      <h2>もとにした資料</h2>
      <table><thead><tr><th>年度</th><th>報告の数</th><th>資料</th></tr></thead><tbody>
      ${state.ix.years.map((y) => `<tr><td>${y.wareki}</td><td>${y.count}件</td><td><a href="${y.pdf}" target="_blank" rel="noopener">${y.wareki}事業報告書（PDF）</a></td></tr>`).join('')}</tbody></table>
      ${state.ix.opendata ? `<p>報告書のあとに始まった指定期間（施設ページの「その後」など）は、${esc(state.ix.opendata.publisher)}のオープンデータ「${odLink(esc(state.ix.opendata.title))}」（${esc(state.ix.opendata.license)}）をもとに作っています。施設の名前で報告と結びつけ、団体名の書き方をそろえました。${state.ix.opendata.missing.length ? `${state.ix.opendata.missing.map((id) => esc(state.byId[id].name)).join('、')}は、この一覧に見当たりませんでした。` : ''}</p>` : ''}
      <p>報告書は、区の「指定管理者制度運用に係るガイドライン」にもとづいて、指定管理者が区に出した事業報告を区が整理・評価して公表しているものです。1施設ごとに、施設の概要／業務実績・利用状況／収支／事業の実施状況／指定管理者による評価／所管課による評価、の6つの章があります。</p>
      <p>報告書の文章をそのまま載せることは、2026年12月に、事業報告の問い合わせ先である世田谷区 政策経営部 政策企画課へ問い合わせ、了承を得ています。区に確かめたのは載せてよいかどうかだけで、このサイトの読み取りや集計を区が確かめたわけではありません。</p>

      <h2>データの作り方</h2>
      <ul>
        <li>PDFから文字を位置つきで取り出し、行と表を組み立て直しています。文章は報告書のとおりに写し、行の折り返しをつなぐだけにしています。要約や言いかえはしていません。</li>
        <li>表は、ページを画像にして罫線の位置を読みとり、マス（結合されたマスもふくむ）ごとに文字を入れ直しています。罫線のない表だけ、文字の位置から列を決めています。</li>
        <li>報告書の「対象施設一覧」の1行を「報告1件」として数えています。区営住宅・区立住宅や自転車等駐車場のように、いくつもの施設・場所をまとめて1件にしている報告と、年度の途中から始まった報告には、カードと施設のページに印をつけています。くわしくは<a href="${link('all')}?go=s-scope">「全体を見る」の数え方</a>へ。</li>
        <li>運営者の名前だけは、年度や施設で書き方がちがうので、「（株）」を「株式会社」にするなど表記をそろえています。</li>
        <li>「種類」（区民センター、図書館など8つ）と「地域」（所在地の町名から、5つの総合支所の区域に分けたもの）は、このサイトでつけた分け方です。</li>
        <li>各施設のページから、報告書（PDF）のそのページを開けます。</li>
      </ul>

      <h3>文字化けの修正</h3>
      <p>令和7年度のPDFは、一部のフォントで文字の対応表がこわれていて、画面では「運営」と見えるのに、文字を取り出すと別の字になります（${esc(pairs)} など）。同じフォントの正しい対応表が令和6年度のPDFなどに入っているので、それと照らし合わせて ${c.glyph_fix.cmaps}個の対応表・${c.glyph_fix.entries}項目を直してから読んでいます。推測で字を置きかえてはいません。</p>

      <h2>検算</h2>
      <p>${c.reports}件の報告のうち、所管課の評価を読みとれたのは${c.eval}件、収支の表を読みとれたのは${c.money}件です。読みとった数字は、次の3つで確かめています。</p>
      <ul><li>評価：項目の点を足すと分類の点になるか。分類の点を足すと合計になるか。総合評価が配点の割合の基準と合うか。</li>
      <li>収支：内訳を足すと収入・支出の合計になるか。収入−支出が収支差額になるか。</li>
      <li>苦情・要望・事故：報告書の巻末にある「苦情・事故一覧」（所管ごとの一覧表）と、施設ごとの欄から読みとった件数が合うか。</li></ul>
      <p>評価と収支で合わなかったのは次の${ng.length}件です。原本のページを見て、<b>報告書にそう書かれている</b>ことを確かめたうえで、そのまま載せています（各施設のページにも注記があります）。</p>
      <table><thead><tr><th>年度</th><th>施設</th><th>内容</th></tr></thead><tbody>
      ${ng.map((x) => `<tr><td>${wareki(x.year)}</td><td><a href="${flink(x.id, x.year)}">${esc(x.name)}</a></td><td>${x.what === '項目の点の合計' ? x.bad.map((b) => `${esc(b.cat)}：項目の点の合計 ${b.got}／分類の表 ${b.expect}`).join('、') : x.what === '総合評価と配点の割合' ? `配点の${x.pct}％（基準では${x.got}）／報告書の総合評価 ${x.expect}` : `${esc(x.what)}：計算すると ${num(x.got)}／表では ${num(x.expect)}`}</td></tr>`).join('')}</tbody></table>

      <h3>巻末の「苦情・事故一覧」とのつき合わせ</h3>
      <table><thead><tr><th>年度</th><th>一覧</th><th>つき合わせた報告</th><th>食いちがい</th></tr></thead><tbody>
      ${Object.entries(state.ix.lists || {}).map(([y, ls]) => ls.map((l) => `<tr><td>${wareki(+y)}</td><td>${esc(l.title.replace(/^.*?事業報告について（(.*)）$/, '$1'))}<br><a class="small" href="${state.ix.years.find((x) => String(x.year) === y).pdf}#page=${l.page}" target="_blank" rel="noopener">原本（PDF ${l.page}ページ）</a></td><td>${l.n}件</td><td>${l.ng.length ? l.ng.map((x) => `<a href="${flink(x.id, +y)}?go=s-voice">${esc(state.byId[x.id].name)}</a>：一覧は ${Object.entries(x.list).map(([k, v]) => k + v).join('・')}／施設の欄は ${Object.entries(x.report).map(([k, v]) => k + v).join('・')}`).join('<br>') : 'なし'}</td></tr>`).join('')).join('')}</tbody></table>
      <p>一覧に載っていない所管の施設は、施設ごとの欄の件数だけを使っています。食いちがいがある施設は、どちらの数も原本のとおりで、施設のページに両方を出しています。</p>

      <h2>読むときの注意</h2>
      <ul>
        <li>評価の配点（満点）や項目は、施設の種類によってちがいます。施設どうしを比べるときは、点ではなく％を目安にしてください。</li>
        <li>苦情・要望・事故の数え方は施設によってちがいます。件数が多いことは、利用者が多いことや、声をていねいに書きとめていることの表れでもあります。</li>
        <li>収支の項目の立て方も施設ごとにちがいます。指定管理料は、収支の表に「指定管理料」という行がある報告だけを足しています。「受託事業収入」など別の名前で書かれているものは足していません。<a href="${link('all')}?go=s-fee">足していない報告の一覧</a>で確かめられます。</li>
        <li>報告1件の大きさはそろっていません。いくつもの施設をまとめた報告や、年度の途中からの報告は、ほかの報告とそのままは比べられません。</li>
        <li>大きな表や、罫線のない表は、区切りが原本とちがって見えることがあります。各章の「原本で見る」から、報告書のそのページを開けます。</li>
        <li>3年ぶんの報告書に載っている施設だけを扱っています。区の施設のすべてではありません。</li>
      </ul>

      <h2>デザインの参考</h2>
      <p>国内のWebデザインギャラリー3つから1つずつ選び、要素を取り入れました。</p>
      <table><thead><tr><th>ギャラリー</th><th>参考サイト</th><th>取り入れた要素</th><th>使った場所</th></tr></thead><tbody>
        <tr><td>Web Design Clip</td><td><a href="https://futami-akashi-lib.jp/" target="_blank" rel="noopener">明石市立二見図書館 ふたみん</a></td><td>紙の色の地に黒い線とベタぬりの絵、アイコンつきの見出し、太い罫線、「地域の声」の吹き出し、絵のなかの人</td><td>全体の色と線、トップの通りの絵、「声と、こたえ」の吹き出し</td></tr>
        <tr><td>SANKOU!</td><td><a href="https://dodasports.doda.jp/shigotozukan/2026/" target="_blank" rel="noopener">doda パ・リーグ球団 仕事図鑑2026</a></td><td>No.つきの図鑑カード、カードの端の縦書きの分類、左端の縦書きの題、細長い英数字、かかわる人を応援する姿勢</td><td>施設カード、左の背表紙、数字の書体、サイト名「図鑑」</td></tr>
        <tr><td>MUUUUU.ORG</td><td><a href="https://hirakata-elcl.jp/" target="_blank" rel="noopener">キニナル（枚方市立生涯学習交流センター・市駅前図書館）</a></td><td>小さな英字＋日本語の見出し、丸いピルのタグ、「▸」つきの濃い丸ボタン、横に付いてくる近道、角の丸いパネル</td><td>各章の見出し、タグとボタン、施設ページの右の目次</td></tr>
      </tbody></table>
      <p>色は、総合評価（S 黄・A 緑・B 青・C 灰）と施設の種類（8色）で役割を分け、どちらも文字を添えて、色だけに頼らないようにしています。</p>

      <p class="small muted">データを作った日：${esc(state.ix.generated)}</p>
    </div></section>`;
  }

  // ---------------------------------------------------------------- 起動
  document.addEventListener('click', (e) => {
    if (e.target.closest('.skip')) {
      // 本文へスキップ。ページは変えずに、本文へ移動する
      e.preventDefault();
      app.focus({ preventScroll: true });
      app.scrollIntoView({ behavior: 'instant', block: 'start' });
      return;
    }
    const go = e.target.closest('[data-go]');
    if (go) {
      const el = document.getElementById(go.dataset.go);
      if (el) { e.preventDefault(); el.scrollIntoView({ behavior: 'smooth', block: 'start' }); el.setAttribute('tabindex', '-1'); el.focus({ preventScroll: true }); }
      return;
    }
    const cb = e.target.closest('[data-clip]');
    if (cb) {
      const box = document.getElementById(cb.dataset.clip);
      const open = box.classList.toggle('open');
      cb.textContent = open ? 'たたむ' : 'つづきを読む';
      cb.setAttribute('aria-expanded', String(open));
      return;
    }
    if (e.target.closest('.nav-toggle')) {
      const nav = document.querySelector('.site-nav');
      const open = nav.classList.toggle('open');
      e.target.closest('.nav-toggle').setAttribute('aria-expanded', String(open));
      return;
    }
    if (!e.target.closest('.search')) { const s = document.getElementById('homeSuggest'); if (s) s.hidden = true; }
  });

  fetch('data/index.json').then((r) => r.json()).then((ix) => {
    state.ix = ix;
    ix.categories.forEach((c) => { state.cats[c.id] = c; });
    ix.facilities.forEach((f) => { state.byId[f.id] = f; });
    window.Lib.initTips();
    window.addEventListener('hashchange', render);
    // ヘッダーの高さを CSS に伝える（上に付いてくる章の近道と、章へ移動したときの位置あわせに使う）
    const head = document.querySelector('.site-header');
    const measure = () => document.documentElement.style.setProperty('--head-h', head.offsetHeight + 'px');
    measure();
    if (window.ResizeObserver) new ResizeObserver(measure).observe(head);   // メニューを開いたときも測りなおす
    window.addEventListener('resize', () => { measure(); if (state.onResize) state.onResize(); });
    let ticking = false;
    window.addEventListener('scroll', () => {
      if (ticking || !state.onScroll) return;
      ticking = true;
      requestAnimationFrame(() => { ticking = false; if (state.onScroll) state.onScroll(); });
    }, { passive: true });
    render();
  }).catch((e) => {
    app.innerHTML = `<div class="wrap error"><h1>データを読み込めませんでした</h1><p>${esc(e.message)}</p></div>`;
  });
})();
