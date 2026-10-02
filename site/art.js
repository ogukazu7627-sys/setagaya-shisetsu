/* 絵（SVG）。色は CSS の変数で決まる。線は黒 2.5px、面はベタぬり。 */
(function () {
  'use strict';

  const S = 'stroke="var(--ink)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"';
  const N = 'fill="none" ' + S;

  // 分類ごとの絵（96×96）。c は分類の色
  const ICON = {
    hall: (c) => `
      <path d="M12 84V40c0-16 16-26 36-26s36 10 36 26v44z" fill="var(--paper-2)" ${S}/>
      <path d="M22 84V44c0-10 11-17 26-17s26 7 26 17v40z" fill="${c}" ${S}/>
      <path d="M22 44c8 8 10 26 4 40M74 44c-8 8-10 26-4 40" ${N}/>
      <rect x="34" y="62" width="28" height="22" fill="var(--paper-2)" ${S}/>
      <path d="M44 74V64l10-2v10" ${N}/><circle cx="42" cy="75" r="2.6" fill="var(--ink)"/><circle cx="52" cy="73" r="2.6" fill="var(--ink)"/>
      <path d="M6 84h84" ${N}/>`,
    center: (c) => `
      <path d="M10 46 48 18l38 28" ${N}/>
      <path d="M18 42v42h60V42L48 20z" fill="var(--paper-2)" ${S}/>
      <path d="M12 46 48 18l36 28-6 4-30-22-30 22z" fill="${c}" ${S}/>
      <rect x="40" y="60" width="16" height="24" rx="2" fill="${c}" ${S}/>
      <rect x="24" y="54" width="10" height="10" fill="var(--paper)" ${S}/><rect x="62" y="54" width="10" height="10" fill="var(--paper)" ${S}/>
      <path d="M48 18V6h12l-3 4 3 4H48" fill="var(--red)" ${S}/>
      <path d="M6 84h84" ${N}/>`,
    culture: (c) => `
      <path d="M10 36 48 14l38 22z" fill="${c}" ${S}/>
      <rect x="14" y="36" width="68" height="8" fill="var(--paper-2)" ${S}/>
      <path d="M22 44v32M36 44v32M60 44v32M74 44v32" ${N}/>
      <rect x="41" y="50" width="14" height="18" fill="var(--yellow)" ${S}/>
      <path d="M43 64l4-6 3 4 2-2 3 4" ${N}/>
      <rect x="12" y="76" width="72" height="8" fill="var(--paper-2)" ${S}/>
      <path d="M6 84h84" ${N}/>`,
    sports: (c) => `
      <rect x="10" y="38" width="76" height="46" rx="6" fill="${c}" ${S}/>
      <path d="M10 54c8-6 12 6 20 0s12 6 20 0 12 6 20 0 12 4 16 2" ${N}/>
      <path d="M10 68c8-6 12 6 20 0s12 6 20 0 12 6 20 0 12 4 16 2" ${N}/>
      <circle cx="66" cy="24" r="13" fill="var(--yellow)" ${S}/>
      <path d="M54 22c8 2 16 0 24-4M58 34c2-8 8-16 14-22" ${N}/>
      <path d="M24 38V22c0-6 10-6 10 0M38 38V22c0-6-10-6-10 0" ${N}/>`,
    health: (c) => `
      <rect x="16" y="24" width="64" height="60" rx="4" fill="var(--paper-2)" ${S}/>
      <rect x="16" y="24" width="64" height="16" fill="${c}" ${S}/>
      <path d="M48 76c-14-9-20-16-20-24a10 10 0 0 1 20-3 10 10 0 0 1 20 3c0 8-6 15-20 24z" fill="${c}" ${S}/>
      <path d="M48 53v12M42 59h12" stroke="var(--paper-2)" stroke-width="4" stroke-linecap="round"/>
      <path d="M44 32h8M48 28v8" ${N}/>
      <path d="M6 84h84" ${N}/>`,
    welfare: (c) => `
      <path d="M14 48 48 22l34 26v36H14z" fill="var(--paper-2)" ${S}/>
      <path d="M8 50 48 20l40 30" ${N}/>
      <circle cx="36" cy="56" r="7" fill="${c}" ${S}/><circle cx="60" cy="56" r="7" fill="var(--yellow)" ${S}/>
      <path d="M24 84c0-10 5-16 12-16s8 4 12 4 5-4 12-4 12 6 12 16z" fill="${c}" ${S}/>
      <path d="M48 72v12" ${N}/>
      <path d="M6 84h84" ${N}/>`,
    library: (c) => `
      <path d="M48 28c-10-8-24-8-36-4v52c12-4 26-4 36 4 10-8 24-8 36-4V24c-12-4-26-4-36 4z" fill="var(--paper-2)" ${S}/>
      <path d="M48 28v52" ${N}/>
      <path d="M20 38c7-2 14-2 20 1M20 50c7-2 14-2 20 1M20 62c7-2 14-2 20 1" ${N}/>
      <rect x="56" y="36" width="8" height="26" fill="${c}" ${S}/><rect x="64" y="40" width="7" height="22" fill="var(--yellow)" ${S}/><rect x="71" y="34" width="7" height="28" fill="var(--green)" ${S}/>
      <path d="M52 16l6 10M44 16l-6 10" ${N}/>`,
    town: (c) => `
      <rect x="14" y="14" width="34" height="70" fill="var(--paper-2)" ${S}/>
      <path d="M22 26h6M34 26h6M22 38h6M34 38h6M22 50h6M34 50h6M22 62h6M34 62h6" ${N}/>
      <circle cx="58" cy="72" r="11" fill="var(--paper-2)" ${S}/><circle cx="82" cy="72" r="11" fill="var(--paper-2)" ${S}/>
      <path d="M58 72l8-18h10l6 18M66 54l10 18H58M62 48h8M74 48h8" ${N}/>
      <rect x="14" y="14" width="34" height="8" fill="${c}" ${S}/>
      <path d="M6 84h84" ${N}/>`,
  };

  const CAT_COLOR = {
    hall: 'var(--c-hall)', center: 'var(--c-center)', culture: 'var(--c-culture)', sports: 'var(--c-sports)',
    health: 'var(--c-health)', welfare: 'var(--c-welfare)', library: 'var(--c-library)', town: 'var(--c-town)',
  };

  function icon(cat, size) {
    const draw = ICON[cat] || ICON.center;
    return `<svg class="cat-icon" viewBox="0 0 96 96" width="${size || 96}" height="${size || 96}" aria-hidden="true">${draw(CAT_COLOR[cat] || 'var(--yellow)')}</svg>`;
  }

  // 人（小さい立ち姿）。hair: 0〜3
  function person(x, y, color, hair, s) {
    s = s || 1;
    const hairs = [
      `<path d="M-9-27a9 9 0 0 1 18 0c-4-4-14-4-18 0z" fill="var(--ink)"/>`,
      `<path d="M-10-24a10 10 0 0 1 20 0v6c-2-8-18-8-20 0z" fill="var(--ink)"/>`,
      `<circle cx="0" cy="-36" r="4" fill="var(--ink)"/><path d="M-9-27a9 9 0 0 1 18 0c-4-3-14-3-18 0z" fill="var(--ink)"/>`,
      `<path d="M-9-28a9 9 0 0 1 18 0z" fill="var(--muted)"/>`,
    ];
    return `<g transform="translate(${x} ${y}) scale(${s})">
      <path d="M-10 0v-9c0-7 5-10 10-10s10 3 10 10v9z" fill="${color}" ${S}/>
      <circle cx="0" cy="-26" r="9" fill="var(--skin)" ${S}/>
      ${hairs[hair % hairs.length]}
      <circle cx="-3" cy="-25" r="1.2" fill="var(--ink)"/><circle cx="3" cy="-25" r="1.2" fill="var(--ink)"/>
    </g>`;
  }

  function tree(x, y, s) {
    s = s || 1;
    return `<g transform="translate(${x} ${y}) scale(${s})"><path d="M0 0v-18" ${N}/><ellipse cx="0" cy="-32" rx="13" ry="18" fill="var(--green)" ${S}/><path d="M0-24l-5-5M0-30l5-5" ${N}/></g>`;
  }

  function cloud(x, y, s) {
    return `<g transform="translate(${x} ${y}) scale(${s || 1})"><path d="M-30 8c-12 0-12-16 0-16 2-12 20-14 26-4 10-6 22 2 18 12 8 0 8 8 0 8z" fill="var(--paper-2)" ${S}/></g>`;
  }

  // トップの絵：施設がならぶ通り
  function hero() {
    const order = ['library', 'hall', 'welfare', 'culture', 'center', 'sports', 'health', 'town'];
    const xs = [40, 190, 335, 480, 630, 775, 920, 1065];
    const sc = [1.25, 1.55, 1.2, 1.5, 1.3, 1.45, 1.25, 1.5];
    let b = '';
    order.forEach((cat, i) => {
      const s = sc[i];
      b += `<g transform="translate(${xs[i]} ${300 - 84 * s}) scale(${s})">${ICON[cat](CAT_COLOR[cat])}</g>`;
    });
    const people =
      person(150, 330, 'var(--red)', 0, 1.1) + person(178, 334, 'var(--yellow)', 2, 0.9) +
      person(322, 332, 'var(--blue)', 1, 1.1) + person(452, 336, 'var(--green)', 3, 1.05) +
      person(612, 330, 'var(--c-culture)', 2, 1.1) + person(640, 336, 'var(--yellow)', 0, 0.8) +
      person(760, 334, 'var(--red)', 1, 1.05) + person(905, 332, 'var(--blue)', 3, 1.1) +
      person(1048, 334, 'var(--green)', 0, 1.05) + person(1076, 338, 'var(--c-health)', 2, 0.85);
    return `<svg class="hero-art" viewBox="0 0 1200 360" role="img" aria-label="図書館、ホール、福祉施設、美術館、区民センター、プール、保健センター、住宅と自転車がならぶ通りと、そこを使う人たちの絵">
      ${cloud(120, 46, 1)}${cloud(560, 30, 0.8)}${cloud(980, 52, 1.1)}
      <path d="M0 300h1200" ${N}/>
      <rect x="0" y="300" width="1200" height="60" fill="var(--ground)"/>
      <path d="M0 300h1200" ${N}/>
      ${tree(18, 300, 1)}${tree(172, 300, 0.8)}${tree(468, 300, 0.9)}${tree(612, 300, 0.75)}${tree(906, 300, 0.85)}${tree(1186, 300, 1)}
      ${b}
      <g class="bob">${people}</g>
    </svg>`;
  }

  // 吹き出しの顔。who: 'user'（区民）| 'staff'（運営する人）| 'ward'（区の担当）
  function face(who) {
    if (who === 'staff') {
      return `<svg class="face" viewBox="0 0 48 48" aria-hidden="true">
        <circle cx="24" cy="26" r="16" fill="var(--skin)" ${S}/>
        <path d="M8 22c0-10 7-16 16-16s16 6 16 16c-6-6-26-6-32 0z" fill="var(--green)" ${S}/>
        <path d="M14 20h20" ${N}/>
        <circle cx="18" cy="27" r="1.8" fill="var(--ink)"/><circle cx="30" cy="27" r="1.8" fill="var(--ink)"/>
        <path d="M18 34c4 3 8 3 12 0" ${N}/></svg>`;
    }
    if (who === 'ward') {
      return `<svg class="face" viewBox="0 0 48 48" aria-hidden="true">
        <circle cx="24" cy="25" r="16" fill="var(--skin)" ${S}/>
        <path d="M9 21c1-9 7-14 15-14s14 5 15 14c-4-5-9-7-15-7s-11 2-15 7z" fill="var(--ink)"/>
        <rect x="12" y="21" width="10" height="8" rx="3" fill="var(--paper-2)" ${S}/><rect x="26" y="21" width="10" height="8" rx="3" fill="var(--paper-2)" ${S}/><path d="M22 25h4" ${N}/>
        <path d="M19 35c3 2 7 2 10 0" ${N}/></svg>`;
    }
    return `<svg class="face" viewBox="0 0 48 48" aria-hidden="true">
      <circle cx="24" cy="25" r="16" fill="var(--skin)" ${S}/>
      <path d="M8 24c0-11 7-17 16-17s16 6 16 17c-3-7-8-10-16-10S11 17 8 24z" fill="var(--ink)"/>
      <circle cx="18" cy="26" r="1.8" fill="var(--ink)"/><circle cx="30" cy="26" r="1.8" fill="var(--ink)"/>
      <path d="M19 33c3 3 7 3 10 0" ${N}/></svg>`;
  }

  // しくみの図（区 → 指定管理者 → 区民、1年のめぐり）
  // しくみの図。横長（広い画面）と縦長（スマホ）の2つを出し、CSSで切りかえる。
  // 黄色の箱の上の文字は、ダークモードでも黒（on-y）にする。
  function cycle() {
    const box = (x, y, w, h, fill) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="${fill}" ${S}/>`;
    const label = 'role="img" aria-label="区が指定管理者を選んで施設の運営をまかせ、指定管理者が区民にサービスを届ける。指定管理者は毎年度、事業報告を区に出し、区の所管課が評価して次の年度の改善につなげる、というめぐりの図"';
    const marker = (id) => `<defs><marker id="${id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M1 1l8 4-8 4z" fill="var(--ink)"/></marker></defs>`;
    const halo = 'style="paint-order:stroke;stroke:var(--paper);stroke-width:6px"';
    const wide = (() => {
      const arrow = (d) => `<path d="${d}" ${N} marker-end="url(#ah)"/>`;
      return `<svg class="cycle-art wide" viewBox="0 0 760 330" ${label}>${marker('ah')}
      ${box(20, 30, 180, 110, 'var(--yellow)')}
      <text x="110" y="72" class="cy-t on-y">世田谷区</text><text x="110" y="98" class="cy-s on-y">（施設の所管課）</text><text x="110" y="122" class="cy-s on-y">施設をもっている</text>
      ${box(290, 30, 180, 110, 'var(--c-welfare-soft)')}
      <text x="380" y="72" class="cy-t">指定管理者</text><text x="380" y="98" class="cy-s">会社・財団・NPO・</text><text x="380" y="122" class="cy-s">地域の協議会 など</text>
      ${box(560, 30, 180, 110, 'var(--paper-2)')}
      <text x="650" y="72" class="cy-t">区民</text><text x="650" y="98" class="cy-s">施設を使う</text><text x="650" y="122" class="cy-s">声をとどける</text>
      ${arrow('M204 70h80')}<text x="245" y="58" class="cy-a">運営をまかせる</text>
      ${arrow('M286 104h-80')}<text x="245" y="124" class="cy-a">事業報告</text>
      ${arrow('M474 70h80')}<text x="515" y="58" class="cy-a">サービス</text>
      ${arrow('M556 104h-80')}<text x="515" y="124" class="cy-a">苦情・要望</text>
      ${box(60, 215, 150, 74, 'var(--paper-2)')}<text x="135" y="247" class="cy-m">① 事業計画</text><text x="135" y="270" class="cy-s">年度のはじめ</text>
      ${box(230, 215, 150, 74, 'var(--paper-2)')}<text x="305" y="247" class="cy-m">② 運営する</text><text x="305" y="270" class="cy-s">1年間</text>
      ${box(400, 215, 150, 74, 'var(--paper-2)')}<text x="475" y="247" class="cy-m">③ 事業報告</text><text x="475" y="270" class="cy-s">指定管理者 → 区</text>
      ${box(570, 215, 150, 74, 'var(--yellow)')}<text x="645" y="247" class="cy-m on-y">④ 区の評価</text><text x="645" y="270" class="cy-s on-y">S・A・B・C と所見</text>
      ${arrow('M212 252h14')}${arrow('M382 252h14')}${arrow('M552 252h14')}
      <path d="M645 291v22H135v-20" ${N} marker-end="url(#ah)"/>
      <text x="390" y="308" class="cy-a" ${halo}>評価をふまえて、次の年度へ</text>
      <text x="380" y="190" class="cy-a">1年のめぐり</text>
    </svg>`;
    })();
    const tall = (() => {
      const arrow = (d) => `<path d="${d}" ${N} marker-end="url(#ahv)"/>`;
      const step = (y, t, sub, fill) => `${box(40, y, 250, 64, fill || 'var(--paper-2)')}<text x="165" y="${y + 28}" class="cy-m${fill ? ' on-y' : ''}">${t}</text><text x="165" y="${y + 50}" class="cy-s${fill ? ' on-y' : ''}">${sub}</text>`;
      return `<svg class="cycle-art tall" viewBox="0 0 360 826" ${label}>${marker('ahv')}
      ${box(50, 8, 260, 88, 'var(--yellow)')}
      <text x="180" y="44" class="cy-t on-y">世田谷区</text><text x="180" y="72" class="cy-s on-y">（施設の所管課）施設をもっている</text>
      ${arrow('M130 100v52')}<text x="68" y="131" class="cy-a">運営をまかせる</text>
      ${arrow('M230 152v-52')}<text x="286" y="131" class="cy-a">事業報告</text>
      ${box(50, 156, 260, 104, 'var(--c-welfare-soft)')}
      <text x="180" y="192" class="cy-t">指定管理者</text><text x="180" y="218" class="cy-s">会社・財団・NPO・</text><text x="180" y="240" class="cy-s">地域の協議会 など</text>
      ${arrow('M130 264v52')}<text x="84" y="295" class="cy-a">サービス</text>
      ${arrow('M230 316v-52')}<text x="286" y="295" class="cy-a">苦情・要望</text>
      ${box(50, 320, 260, 88, 'var(--paper-2)')}
      <text x="180" y="356" class="cy-t">区民</text><text x="180" y="384" class="cy-s">施設を使う・声をとどける</text>
      <text x="180" y="452" class="cy-m">1年のめぐり</text>
      ${step(468, '① 事業計画', '年度のはじめ')}${arrow('M165 534v14')}
      ${step(552, '② 運営する', '1年間')}${arrow('M165 618v14')}
      ${step(636, '③ 事業報告', '指定管理者 → 区')}${arrow('M165 702v14')}
      ${step(720, '④ 区の評価', 'S・A・B・C と所見', 'var(--yellow)')}
      <path d="M292 752h36V500h-32" ${N} marker-end="url(#ahv)"/>
      <text x="180" y="812" class="cy-a">評価をふまえて、次の年度の ① へ</text>
    </svg>`;
    })();
    return wide + tall;
  }

  window.Art = { icon, hero, face, cycle, person, CAT_COLOR };
})();
