"""施設ごとの報告（report.Facility）から、画面で使う形のデータを読み取る。

  meta(f)     施設名・住所・指定管理者・指定期間
  evaluation(f)  所管課による評価（項目別の点、分類ごとの点と説明、合計、総合評価、所見、今後の対応）
  money(f)    収支の表と説明
  voices(f)   苦情・要望・事故の件数と、内容・対応
  blocks(lines)  そのほかの章を、見出し・段落・表（位置を保った行）に分ける

原本の言葉は書きかえない。行の折り返しをつなぐだけにする。
"""
import re

from layout import Seg, nfkc
from layout import tables as layout_tables

BULLET = re.compile(r"^(?:[・●○◆◇■□※＊\*◎➢▶►→⇒〇\[［]|[①-⑳]|[\(（][0-9０-９]{1,2}[\)）]|[\(（](?:内容|対応)[\)）]|[0-9０-９]{1,2}[\)）]|[ア-オ][\.．\)）]|<|＜|【)")
SUBHEAD = re.compile(r"^(?:[\(（][0-9０-９]{1,2}[\)）]|[①-⑳]|[0-9０-９]{1,2}[\)）]|＜.+＞$|<.+>$|【.+】$)")
NUM = re.compile(r"^[▲△\-−‐－]?[0-9][0-9,]*(?:\.[0-9]+)?$")


def seg_join(line, wide=9.0):
    """行のかたまりをつなぐ。すきまが広いところだけ空白を入れる。"""
    out = ""
    prev = None
    for s in line.segs:
        if prev is not None:
            out += " " if s.x0 - prev.x1 >= wide else ""
        out += s.t
        prev = s
    return out


def merged_segs(line, gap=13.0):
    """すきまが gap 未満のかたまりを1つにまとめる（文中の空白で切れたものを戻す）。"""
    out = []
    for s in line.segs:
        if out and s.x0 - out[-1][1] < gap:
            out[-1][1] = s.x1
            out[-1][2] += (" " if s.x0 - out[-1][3] >= 6 else "") + s.t
            out[-1][3] = s.x1
        else:
            out.append([s.x0, s.x1, s.t, s.x1])
    return [(a, b, t) for a, b, t, _ in out]


def paragraphs(lines, right=None):
    """折り返された行をつないで、段落の一覧にする。"""
    lines = [l for l in lines if l.segs]
    if not lines:
        return []
    local = max(l.x1 for l in lines)
    if right is None or len(lines) >= 3:
        right = local
    out = []
    prev = None
    prev_bullet = False
    for l in lines:
        t = seg_join(l)
        new = prev is None
        if not new:
            short = prev.x1 < right - 21
            samepage = prev.page == l.page
            gap = (l.y - prev.y) if samepage else 0
            if short or BULLET.match(t) or (samepage and gap > 26):
                new = True
            elif l.x0 > prev.x0 + 7 and not prev_bullet:
                # 字下げで始まる行は、新しい段落（箇条書きの2行目の字下げは続き）
                new = True
        prev_bullet = bool(BULLET.match(t)) if new else False
        if new:
            out.append(t)
        else:
            a = out[-1]
            glue = " " if re.search(r"[A-Za-z0-9]$", a) and re.match(r"[A-Za-z]", t) else ""
            out[-1] = a + glue + t
        prev = l
    return [p.strip() for p in out if p.strip()]


def vcoord(lines):
    """ページをまたいで続く行に、通しの縦位置をあたえる関数を返す。"""
    off = {}
    acc = 0.0
    for p in sorted(set(l.page for l in lines)):
        ys = [l.y for l in lines if l.page == p]
        off[p] = acc - min(ys)
        acc += (max(ys) - min(ys)) + 16
    return lambda l: off[l.page] + l.y


def break_cost(text, x1, right):
    """この行のあとで表の行（マス）が変わる、と見ることへの罰点。
    文が終わっている・行が右端まで届いていない なら 0。文の途中なら大きい。"""
    t = nfkc(text).rstrip()
    if not t:
        return 0.0
    if t.count("(") > t.count(")") or t.endswith(("、", ",", "・", "(", "及び", "や", "の", "を", "に", "と", "が", "は")):
        return 16.0
    if t.endswith(("。", ".", "｡", "など", "等", "増", "減", "のみ", "含む", "ため")):
        return 0.0
    if x1 < right - 14:
        return 0.0
    return 11.0


def assign_rows(anchors, items, empty_cost=30.0, breaks=None, gap=False, strict=None, counts=None, pages=None):
    """表の行分け。anchors は行の見出しの縦位置、items は中身の行の縦位置（どちらも上から順）。
    中身の行を、見出しごとの連続したまとまりに分けて、[(開始, 終了)] を返す。
    - 見出しは、まとまりの上端か中央にあるものとして、ずれの合計がいちばん小さい分け方を選ぶ。
    - breaks[q] は「q番めの行のあとで区切る」ことへの罰点（文の途中では区切らない）。
    - gap=True のとき、まとまりの中の行の間隔が、いちばん狭い間隔より大きく空いていたら罰点。
    - strict[k] が真の見出しは、同じ高さにある行だけを受けとる（「0件」の行など）。
    - counts=(starts, want) があれば、まとまりの中の「項目の書き出し」の数が、見出しの件数とずれるほど罰点。
    - pages=(見出しのページ, 中身の行のページ) があれば、ページをまたぐ行の中央を、見出しと同じページの部分でとる。
    （原本の表は罫線で区切られているが、文字の位置しか取れないため）"""
    n, m = len(anchors), len(items)
    INF = float("inf")
    gaps = [b - a for a, b in zip(items, items[1:]) if 4 < b - a < 60]
    pitch = min(gaps) if gaps else 14.0
    pre = [0]
    if counts:
        for v in counts[0]:
            pre.append(pre[-1] + v)

    def cost(k, i, j):
        if strict and strict[k]:
            # 中身がないはずの行（0件など）。同じ高さにある行だけを受けとる
            if i == j:
                return 0.0
            return 0.0 if all(abs(items[q] - anchors[k]) < 3 for q in range(i, j)) else 1e6
        if i == j:
            return empty_cost
        top, bot = items[i], items[j - 1]
        mid = (top + bot) / 2
        if pages:
            # ページをまたぐ行では、見出しは「同じページにある部分」の中央に置かれる
            same = [items[q] for q in range(i, j) if pages[1][q] == pages[0][k]]
            if same and len(same) < j - i:
                mid = (same[0] + same[-1]) / 2
        c = min(abs(mid - anchors[k]), abs(top - anchors[k]))
        if gap:
            for q in range(i, j - 1):
                c += max(0.0, (items[q + 1] - items[q]) - pitch * 1.3)
        if breaks and j < m:
            c += breaks[j - 1]
        if counts:
            c += 7.0 * min(3, abs((pre[j] - pre[i]) - counts[1][k]))
        return c

    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    bk = [[0] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    for k in range(1, n + 1):
        for j in range(m + 1):
            best, arg = INF, 0
            for i in range(j + 1):
                if dp[k - 1][i] == INF:
                    continue
                v = dp[k - 1][i] + cost(k - 1, i, j)
                if v < best:
                    best, arg = v, i
            dp[k][j], bk[k][j] = best, arg
    out = []
    j = m
    for k in range(n, 0, -1):
        i = bk[k][j]
        out.append((i, j))
        j = i
    return out[::-1]


# ---------------------------------------------------------------- 概要

def _value_after(lines, key_rx, stop_rx=None):
    for i, l in enumerate(lines):
        t = nfkc(l.joined)
        m = key_rx.search(t)
        if not m:
            continue
        rest = t[m.end():].lstrip(":：　 ")
        if stop_rx and stop_rx.match(nfkc(l.joined)):
            continue
        # 値の続き（次の行が字下げされた続きなら足す）
        raw = seg_join(l)
        km = key_rx.search(nfkc(raw))
        val = raw[km.end():] if km else rest
        val = val.strip().lstrip(":：　 ").strip()
        return val, i
    return None, None


def meta(f):
    lines = f.sections.get("head", []) + f.sections.get("overview", [])
    out = {}
    name, i = _value_after(lines, re.compile(r"施設(の)?名称"))
    if name is not None:
        # 名称が2行にわたるとき（「…（三茶しゃれなあどホー」「ル）」）
        j = i + 1
        while name.count("（") + name.count("(") > name.count("）") + name.count(")") and j < len(lines):
            name += seg_join(lines[j]).strip()
            j += 1
    out["name"] = name
    addr, i = _value_after(lines, re.compile(r"施設住所|所在地|施設所在地"))
    out["address"] = addr
    op, _ = _value_after(lines, re.compile(r"指定管理者(?!情報|制度|の|に|が|は|と|を)(名)?"))
    out["operator"] = op
    per, _ = _value_after(lines, re.compile(r"指定(管理)?期間"))
    out["period"] = per
    return out


def parse_period(s):
    """「令和3年4月1日〜令和8年3月31日」→ ('2021-04-01', '2026-03-31')"""
    if not s:
        return None
    t = nfkc(s).replace(" ", "")
    ds = re.findall(r"(令和|平成)(元|\d+)年(\d+)月(\d+)日", t)
    if len(ds) < 2:
        return None
    out = []
    for era, y, m, d in ds[:2]:
        y = 1 if y == "元" else int(y)
        year = (2018 if era == "令和" else 1988) + y
        out.append(f"{year:04d}-{int(m):02d}-{int(d):02d}")
    return out


# ---------------------------------------------------------------- 所管課による評価

SCORE = re.compile(r"^(\d+)/(\d+)$")
CAT = re.compile(r"^([1-9])[\.．](.+)$")
DASH = set("―ー－-—–‐")
NA = re.compile(r"^(?:[―ー－\-—–‐]+(?:/(?:[―ー－\-—–‐]+|\d))?|[\(（]?対象外[\)）]?)$")
# 点のついた項目名（全報告を1度読んで集める。点の書かれていない項目を見分けるのに使う）
KNOWN_ITEMS = set()
KNOWN_ITEMS_SEEN = set()


def _na(t):
    return bool(NA.match(nfkc(t).replace(" ", "")))


def _score(t):
    t = nfkc(t).replace(" ", "")
    m = SCORE.match(t)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def evaluation(f):
    lines = list(f.sections.get("eval", []))
    if not lines:
        # 見出し「6.事業実績の評価（…所管課による評価）」が抜けている報告
        for key in ("self", "plan"):
            sec = f.sections.get(key, [])
            for i, l in enumerate(sec):
                if re.search(r"年度評価結果に対する現在までの取組み状況", nfkc(l.joined)):
                    lines = sec[i:]
                    f.sections[key] = sec[:i]
                    f.sections["eval"] = lines
                    f.eval_heading_missing = True
                    break
            if lines:
                break
    if not lines:
        return None
    T = [nfkc(l.joined) for l in lines]

    def find(rx, start=0):
        for i in range(start, len(T)):
            if rx.search(T[i]):
                return i
        return None

    i_prev = find(re.compile(r"度評価結果に対する現在までの取組み状況"))
    i_item = find(re.compile(r"項目別評価結果"), (i_prev or 0))
    i_table = find(re.compile(r"^評価分類及び評価"))
    i_cat = find(re.compile(r"^評価分類評価評価結果説明"))
    i_total = find(re.compile(r"^合計"), i_cat or 0)
    i_grade = None
    i_rem = find(re.compile(r"年度評価所見"), i_cat or 0)
    i_next = find(re.compile(r"評価結果に対する今後の対応"), i_cat or 0)
    out = {"warn": []}

    # ① 前年度の評価結果に対する取組み
    if i_prev is not None and i_item is not None and i_item > i_prev:
        out["prev"] = paragraphs(lines[i_prev + 1:i_item])
        m = re.search(r"(令和)?(\d+)年?度評価結果", T[i_prev])
        out["prev_label"] = T[i_prev]
    else:
        out["prev"] = []

    # ② 項目別の点。表は「名前・点・名前・点」の2組が横にならぶ
    items = []
    cats_from_items = []
    if i_table is not None:
        end = i_cat if i_cat is not None else len(lines)
        j = find(re.compile(r"項目別評価結果"), i_table + 1)   # ③の見出し
        if j is not None and j < end:
            end = j
        cur = None
        scores, labels = [], []
        for l in lines[i_table + 1:end]:
            segs = []
            for sg in l.segs:
                t = nfkc(sg.t).replace(" ", "")
                if segs and re.fullmatch(r"\d+/", segs[-1][1]) and re.fullmatch(r"\d+", t):
                    segs[-1] = (segs[-1][0], segs[-1][1] + t)
                else:
                    segs.append((sg.x0, t))
            first = segs[0][1]
            if CAT.match(first) and segs[0][0] < 120 and not _score(first):
                label = CAT.match(first).group(2)
                sc = None
                for _, t in segs[1:]:
                    if _score(t):
                        sc = _score(t)
                    elif re.fullmatch(r"\d+", t) and sc is None:
                        sc = (int(t), None)
                mm = re.match(r"^(.*?)(\d+)/(\d+)$", label)
                if mm and sc is None:
                    label, sc = mm.group(1), (int(mm.group(2)), int(mm.group(3)))
                cur = {"no": int(CAT.match(first).group(1)), "label": label,
                       "score": sc[0] if sc else None, "max": sc[1] if sc else None}
                cats_from_items.append(cur)
                continue
            for x, t in segs:
                pos = (l.page, l.y)
                sc = _score(t)
                if sc or _na(t):
                    scores.append({"pos": pos, "x": x, "sc": sc, "cat": cur})
                    continue
                mm = re.match(r"^(.*?[^0-9])(\d)/(\d)$", t)
                if mm:   # 名前と点がくっついている
                    labels.append({"pos": pos, "x": x, "t": mm.group(1), "cat": cur, "used": False})
                    scores.append({"pos": pos, "x": x + 1, "sc": (int(mm.group(2)), int(mm.group(3))), "cat": cur})
                    continue
                labels.append({"pos": pos, "x": x, "t": t, "cat": cur, "used": False})
        for sc in scores:
            same = [lb for lb in labels if lb["pos"][0] == sc["pos"][0] and abs(lb["pos"][1] - sc["pos"][1]) < 3
                    and lb["x"] < sc["x"] and not lb["used"]]
            if not same:
                out["warn"].append(f"点に対応する項目名がありません（{sc['pos']}）")
                continue
            lb = max(same, key=lambda q: q["x"])
            lb["used"] = True
            items.append({"cat": sc["cat"]["no"] if sc["cat"] else None, "label": lb["t"],
                          "score": sc["sc"][0] if sc["sc"] else None, "max": sc["sc"][1] if sc["sc"] else None,
                          "_pos": lb["pos"], "_x": lb["x"]})
        for it in items:
            KNOWN_ITEMS_SEEN.add(it["label"])
        for lb in labels:
            if lb["used"]:
                continue
            # 点のない名前は、すぐ上の項目名の続き（2行にわたる名前）
            if re.fullmatch(r"\d+", lb["t"]):
                continue                                  # ページ番号がまぎれこんだもの
            above = [it for it in items if it["_pos"][0] == lb["pos"][0] and 0 < lb["pos"][1] - it["_pos"][1] < 18
                     and (lb["cat"] is None or it["cat"] == lb["cat"]["no"])]
            if lb["t"] in KNOWN_ITEMS:
                items.append({"cat": lb["cat"]["no"] if lb["cat"] else None, "label": lb["t"],
                              "score": None, "max": None, "_pos": lb["pos"], "_x": lb["x"]})
            elif above:
                near = min(above, key=lambda it: abs(it["_x"] - lb["x"]))
                near["label"] += lb["t"]
            else:
                out["warn"].append(f"点のない項目名: {lb['t']}")
        items.sort(key=lambda it: (it["_pos"], it["_x"]))    # 行ごとに左→右
        for it in items:
            it.pop("_pos")
            it.pop("_x")
    out["items"] = items

    # ③ 分類ごとの点と説明。「評価結果説明」の列より左が点、右が説明。
    #    分類名は行の中央に置かれ、説明は数行にわたるので、縦位置から行を分ける
    cats = []
    if i_cat is not None:
        xc = 262.0
        for sg in lines[i_cat].segs:
            if "評価結果説明" in nfkc(sg.t):
                xc = sg.x0 - 6
        end = min(x for x in (i_total, i_grade, i_rem, i_next, len(lines)) if x is not None and x > i_cat)
        known = {c["no"]: (c["score"], c["max"]) for c in cats_from_items}
        vy = vcoord(lines[i_cat:end + 1])
        score_bits, comments = [], []
        for l in lines[i_cat + 1:end]:
            y = vy(l)
            segs = [(sg.x0, sg.t) for sg in l.segs]
            first = nfkc(segs[0][1])
            m = CAT.match(first)
            if m and segs[0][0] < 120:
                label = m.group(2)
                # 分類名に点（と説明）がくっついている
                mm = re.match(r"^(.*?[^0-9/ ])\s*(\d+/\d+.*)$", label)
                if mm:
                    label = mm.group(1)
                    score_bits.append((y, segs[0][0] + 1, mm.group(2)))
                cats.append({"no": int(m.group(1)), "label": label, "_ys": [y]})
                segs = segs[1:]
            open_score = False      # 「6/」のあとに「9…」が別のかたまりで続くとき
            for x, t in segs:
                tn = nfkc(t).replace(" ", "")
                if x < xc and re.fullmatch(r"\d+/?\d*", tn) and len(tn) <= 7:
                    score_bits.append((y, x, tn))
                    open_score = tn.endswith("/")
                elif x < xc and open_score and re.match(r"^\d", tn):
                    mm2 = re.match(r"^\s*([0-9０-９]+)(.*)$", t)     # 「9」と説明に分ける
                    score_bits.append((y, x, nfkc(mm2.group(1))))
                    if mm2.group(2).strip():
                        comments.append((y, x + 1, mm2.group(2)))
                    open_score = False
                elif x < xc and re.match(r"^\d+/\d+\D", tn) and x < 262:
                    mm2 = re.match(r"^\s*([0-9０-９]+\s*[/／]\s*[0-9０-９]+)(.*)$", t)   # 点と説明がくっついている
                    score_bits.append((y, x, nfkc(mm2.group(1)).replace(" ", "")))
                    comments.append((y, x + 1, mm2.group(2)))
                elif cats and x < 200 and not re.match(r"^\d", tn):
                    cats[-1]["label"] += nfkc(t)       # 分類名の続き（「…への対」「応」）
                    cats[-1]["_ys"].append(y)
                else:
                    comments.append((y, x, t))
        anchors = [sum(c["_ys"]) / len(c["_ys"]) for c in cats]
        # 点は、いちばん近い分類へ
        raw = ["" for _ in cats]
        extra = [[] for _ in cats]
        for y, x, t in sorted(score_bits, key=lambda q: (round(q[0] / 4), q[1])):
            if not cats:
                break
            k = min(range(len(cats)), key=lambda q: abs(anchors[q] - y))
            raw[k] += t
        for k, c in enumerate(cats):
            m2 = re.match(r"^(\d+)/(\d+)(.*)$", raw[k])
            c["score"] = c["max"] = None
            if m2:
                digits = m2.group(2)
                cands = [(int(m2.group(1)), int(digits[:q]), digits[q:] + m2.group(3)) for q in range(1, len(digits) + 1)]
                kn = known.get(c["no"])
                pick = [q for q in cands if kn and kn[0] == q[0] and kn[1] == q[1]]
                if not pick and not m2.group(3):
                    pick = [cands[-1]]
                if not pick:
                    pick = [q for q in cands if q[1] >= q[0]][-1:] or [cands[-1]]
                c["score"], c["max"] = pick[0][0], pick[0][1]
                if pick[0][2]:
                    extra[k].append(pick[0][2])
        # 説明の行を分類に分ける
        comments.sort(key=lambda q: (q[0], q[1]))
        rows = []
        for y, x, t in comments:
            if rows and abs(rows[-1][0] - y) < 2.5:
                rows[-1][1] += t
            else:
                rows.append([y, t])
        x1s = {}
        for l in lines[i_cat + 1:end]:
            x1s[round(vy(l), 1)] = max(sg.x1 for sg in l.segs)
        right = max(x1s.values()) if x1s else 0
        brk = [break_cost(r[1], x1s.get(round(r[0], 1), right), right) for r in rows]
        pg = {}
        for l in lines[i_cat + 1:end]:
            pg[round(vy(l), 1)] = l.page
        ap = [pg.get(round(c["_ys"][0], 1)) for c in cats]
        ip = [pg.get(round(r[0], 1)) for r in rows]
        parts = assign_rows(anchors, [r[0] for r in rows], empty_cost=12.0, breaks=brk, pages=(ap, ip)) if cats else []
        for k, c in enumerate(cats):
            i, j = parts[k]
            c["comment"] = ("".join(extra[k]) + "".join(r[1] for r in rows[i:j])).strip()
            c["label"] = c["label"].strip()
            c.pop("_ys")
    out["cats"] = cats
    if not cats and cats_from_items:
        out["cats"] = [dict(c, comment="") for c in cats_from_items]

    # 合計と総合評価。見出しの行と値の行が上下に少しずれていることがあるので、近くの行もあわせて見る
    def near(i, dy=9):
        base = lines[i]
        got = [base]
        for k in range(i + 1, min(i + 4, len(lines))):
            if lines[k].page == base.page and lines[k].y - base.y <= dy:
                got.append(lines[k])
        segs = sorted((sg for l in got for sg in l.segs), key=lambda sg: sg.x0)
        return got, segs

    out["total"] = out["max"] = None
    out["total_note"] = ""
    if i_total is not None:
        base = lines[i_total]
        note = []
        for k in range(i_total, min(i_total + 5, len(lines))):
            l = lines[k]
            if l.page != base.page or l.y - base.y > 40:
                break
            if k > i_total and re.match(r"^(総合)?評価", T[k]):
                break
            for sg in l.segs:
                tn = nfkc(sg.t).replace(" ", "")
                m = re.match(r"^(\d+)/(\d+)$", tn)
                if m and out["total"] is None:
                    out["total"], out["max"] = int(m.group(1)), int(m.group(2))
                elif tn not in ("合計", "合", "計") and not m:
                    note.append(sg.t)
        if out["total"] is None:
            m = re.search(r"(\d+)/(\d+)", T[i_total].replace(" ", ""))
            if m:
                out["total"], out["max"] = int(m.group(1)), int(m.group(2))
        out["total_note"] = "".join(note).strip()
        if re.fullmatch(r"合計(\d+/\d+)?", nfkc(out["total_note"]).replace(" ", "")):
            out["total_note"] = ""
    out["grade"] = None
    out["grade_note"] = ""
    i_grade = None
    start = (i_total if i_total is not None else (i_cat or 0)) + 1
    stop = min(x for x in (i_rem, i_next, len(lines)) if x is not None and x >= start) if start <= len(lines) else len(lines)
    for k in range(start, stop):
        if re.match(r"^(総合)?評価", T[k]) or re.match(r"^[SABC]", T[k]):
            got, segs = near(k)
            texts = [nfkc(sg.t) for sg in segs]
            for idx, t in enumerate(texts):
                m = re.match(r"^(?:総合)?(?:評価)?([SABC])(.*)$", t)
                if m and (t[0] in "SABC" or "評価" in t):
                    out["grade"] = m.group(1)
                    note = m.group(2) + "".join(texts[idx + 1:])
                    last = max(lines.index(g) for g in got)
                    for kk in range(last + 1, stop):
                        note += seg_join(lines[kk])
                    out["grade_note"] = note.strip()
                    i_grade = k
                    break
            if out["grade"]:
                break

    # ④ 所見、⑤ 今後の対応
    if i_rem is not None:
        end = i_next if (i_next is not None and i_next > i_rem) else len(lines)
        out["remarks"] = paragraphs(lines[i_rem + 1:end])
    else:
        out["remarks"] = []
    if i_next is not None:
        out["next"] = paragraphs(lines[i_next + 1:])
    else:
        out["next"] = []
    return out


# ---------------------------------------------------------------- 収支

AMOUNT = re.compile(r"^([▲△\-−‐－―—–])?([0-9][0-9,]*)円?$")
INCOME = re.compile(r"^[【\[]?収入[】\]]?[\(（]?(合計|計|総額)?[\)）]?$")
EXPENSE = re.compile(r"^[【\[]?支出[】\]]?[\(（]?(合計|計|総額)?[\)）]?$")
BALANCE = re.compile(r"収支差額|^【?収入[-−‐－ー―]支出】?|^差引|^【?収支】?$|当期収支")


def _amount(t):
    if re.match(r"^[①-⑳]", t):
        return None
    tn = nfkc(t).replace(" ", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3}){2,}円?", tn):
        tn = tn.replace(".", ",")          # 桁区切りが「.」で書かれている（117.889.860）
    m = AMOUNT.match(tn)
    if not m:
        return None
    digits = m.group(2).replace(",", "")
    if "," not in m.group(2) and len(digits) > 3 and not tn.endswith("円"):
        return None            # 桁区切りのない長い数字（電話番号や年度など）は金額としない
    v = int(digits)
    return -v if m.group(1) else v


def money(f):
    """収支の表。{rows, income, expense, balance, unit, checks, rest}"""
    sec = f.sections.get("money", [])
    if len(sec) < 2:
        return None
    head, lines = sec[0], sec[1:]
    out = {"tax": None, "unit": 1, "rows": [], "rest": [], "warn": []}
    ht = nfkc(head.joined)
    m = re.search(r"税込|税別|税抜", ht + "".join(nfkc(l.joined) for l in lines[:3]))
    if m:
        out["tax"] = m.group(0)
    if re.search(r"千円", "".join(nfkc(l.joined) for l in lines[:4])):
        out["unit"] = 1000

    # 金額の列（右端がそろっている）を探す
    nums = []
    for i, l in enumerate(lines):
        for s in l.segs:
            v = _amount(s.t)
            if v is None and re.match(r"^(総額|合計|計)([0-9][0-9,]*)円?$", nfkc(s.t).replace(" ", "")):
                v = 0          # ことばと金額がくっついたもの。行として数える
            if v is not None:
                nums.append((i, s, v))
    if not nums:
        out["rest"] = lines
        return out
    # 表の終わり: 小見出しか、左端から始まる長い文（金額なし）が出たところ
    first = nums[0][0]
    has_amount = set(i for i, s, v in nums)
    left = min(l.x0 for l in lines[first:])
    width = max(l.x1 for l in lines[first:]) - left
    last = first
    for i in range(first + 1, len(lines)):
        l = lines[i]
        t = nfkc(l.joined)
        if i not in has_amount:
            if re.match(r"^(\(\d+\)|\(参考\)|【課税|【参考|<|\d[\.．])", t):
                break
            if t.startswith("※") and l.x0 <= left + 30:
                break
            if len(l.segs) == 1 and l.x0 <= left + 30 and (l.x1 - l.x0) >= 0.6 * width and len(t) >= 24:
                break
            if lines[i].page == lines[last].page and l.y - lines[last].y > 60:
                break
        else:
            if re.match(r"^(\(参考\)|【課税|【参考)", t):
                break
            last = i
            continue
        # 金額のない行は、あとに金額の行が続くなら表の一部
        last_candidate = i
        if any(j in has_amount for j in range(i + 1, min(i + 7, len(lines)))):
            continue
        # 表の最後の行の続き（項目名や備考の2行め以降）。すぐ下に続く短い行だけを含める
        near = lines[i].page == lines[i - 1].page and l.y - lines[i - 1].y < 24
        wide_line = len(l.segs) == 1 and (l.x1 - l.x0) >= 0.6 * width
        if near and not wide_line and i - max(has_amount) <= 4:
            last = i
            continue
        break
    # 最後の金額の行のあとに続く注記
    j = max(i for i in has_amount if i <= max(last, first)) if has_amount else first
    last = max(last, j)
    table = lines[first:last + 1]
    cols = {}
    for l in table:
        for s in l.segs:
            if _amount(s.t) is not None:
                key = round(s.x1 / 6)
                cols[key] = cols.get(key, 0) + 1
    # となりあう列をまとめる
    keys = sorted(cols)
    groups = []
    for k in keys:
        if groups and k - groups[-1][-1] <= 1:
            groups[-1].append(k)
        else:
            groups.append([k])
    gcount = [(sum(cols[k] for k in g), g) for g in groups]
    main = [g for c, g in gcount if c >= max(2, 0.4 * max(c2 for c2, _ in gcount))]
    main_x = [(min(g) * 6 - 4, max(g) * 6 + 8) for g in main]

    def col_of(s):
        for ci, (a, b) in enumerate(main_x):
            if a <= s.x1 <= b:
                return ci
        return None

    header = [nfkc(l.joined) for l in lines[:first]][-5:]
    out["header"] = [seg_join(l) for l in lines[:first] if not re.search(r"^\(\d+\)収支$", nfkc(l.joined))]
    plan_actual = any("計画" in h for h in header) and any("実績" in h for h in header) and len(main_x) >= 2
    if not plan_actual and len(main_x) > 1:
        best = max(gcount, key=lambda q: (q[0], -min(q[1])))[1]
        main_x = [(min(best) * 6 - 4, max(best) * 6 + 8)]
    left_edge = min(s.x0 for l in table for s in l.segs)
    right_edge = max(b for a, b in main_x)
    amount_left = min(s.x0 for l in table for s in l.segs if _amount(s.t) is not None and col_of(s) is not None)

    vy = vcoord(table)
    anchors, rows = [], []
    label_lines, note_lines = [], []
    for l in table:
        vals = {}
        labels, notes = [], []
        for s in l.segs:
            v = _amount(s.t)
            ci = col_of(s) if v is not None else None
            glued = re.match(r"^(総額|合計|計)([0-9][0-9,]*)円?$", nfkc(s.t).replace(" ", ""))
            if glued and 0 not in vals:
                # 「総額400,928,766」のように、ことばと金額がくっついている（金額の列からも外れている）
                vals[0] = int(glued.group(2).replace(",", ""))
                labels.append(Seg(s.x0, s.x0 + 20, s.y0, s.y1, glued.group(1)))
                continue
            if v is not None and ci is not None and ci not in vals:
                vals[ci] = v
            elif s.x0 >= right_edge - 2:
                notes.append(s)
            elif s.x0 < amount_left - 2 or v is None and s.x1 < right_edge:
                labels.append(s)
            else:
                notes.append(s)
        y = vy(l)
        if vals:
            anchors.append(y)
            rows.append({"vals": vals, "x": None})
        if labels:
            label_lines.append((y, labels))
        if notes:
            note_lines.append((y, notes))
    if not rows:
        out["rest"] = lines
        return out
    def brks(rows_):
        if not rows_:
            return []
        right = max(ss[-1].x1 for _, ss in rows_)
        return [break_cost("".join(q.t for q in ss), ss[-1].x1, right) for _, ss in rows_]
    lb = [16.0 if nfkc("".join(q.t for q in ss)).count("(") > nfkc("".join(q.t for q in ss)).count(")") else 0.0
          for _, ss in label_lines]
    lp = assign_rows(anchors, [y for y, _ in label_lines], empty_cost=60.0, breaks=lb, gap=True)
    np_ = assign_rows(anchors, [y for y, _ in note_lines], empty_cost=8.0, breaks=brks(note_lines))
    for k, r in enumerate(rows):
        i, j = lp[k]
        segs = [s for _, ss in label_lines[i:j] for s in ss]
        # 行をまたいで縦に書かれた「内訳」の字は、名前に入れない
        segs = [s for s in segs if not (len(s.t) == 1 and s.t in "内訳" and len(segs) > 1)]
        r["label"] = "".join(s.t for s in segs).strip()
        same = [s.x0 for y, ss in label_lines[i:j] if abs(y - anchors[k]) < 3 for s in ss
                if not (len(s.t) == 1 and s.t in "内訳")]
        r["x"] = min(same) if same else min((s.x0 for s in segs), default=None)
        i, j = np_[k]
        r["note"] = "".join(("" if q == 0 else "") + "".join(
            (" " if n and s.x0 - ss[n - 1].x1 > 8 else "") + s.t for n, s in enumerate(ss))
            for q, (_, ss) in enumerate(note_lines[i:j])).strip()
        if plan_actual:
            r["plan"] = r["vals"].get(0)
            r["amount"] = r["vals"].get(1)
            r["diff"] = r["vals"].get(2)
        else:
            r["amount"] = r["vals"].get(0)
            if len(r["vals"]) > 1 or 0 not in r["vals"]:
                r["more"] = [r["vals"].get(c) for c in range(len(main_x))]
        del r["vals"]
    out["plan_actual"] = plan_actual
    out["ncols"] = len(main_x)

    # 収入・支出・差額の行と、その内訳
    kind = None
    for r in rows:
        key = nfkc(r["label"]).replace(" ", "").replace("　", "")
        if INCOME.match(key):
            r["role"] = kind = "income"
        elif EXPENSE.match(key):
            r["role"] = kind = "expense"
        elif BALANCE.search(key):
            r["role"] = "balance"
            kind = "after"
        else:
            r["role"] = {"income": "in", "expense": "out"}.get(kind, "other")
    # 内訳の段。原本の字下げはそろっていないことがあるので、合計と合う読み方を選ぶ
    #   a. 全部が同じ段  b. いちばん左にある行だけが1段目（それより右は、その内訳）
    out["breakdown"] = {}
    for role, child in (("income", "in"), ("expense", "out")):
        tot = [r for r in rows if r["role"] == role and r.get("amount") is not None]
        kids = [r for r in rows if r["role"] == child]
        if not kids:
            continue
        for r in kids:
            r["lv"] = 1
        if not tot:
            continue
        total = tot[0]["amount"]
        have = [r for r in kids if r.get("amount") is not None]
        if sum(r["amount"] for r in have) == total:
            out["breakdown"][role] = "flat"
            continue
        # すぐ下の何行かを足すとその行の金額になるなら、下の行はその内訳
        lv = [1] * len(have)
        i = 0
        while i < len(have):
            acc = 0
            for j in range(i + 1, len(have)):
                acc += have[j]["amount"]
                if acc == have[i]["amount"] and j > i:
                    for q in range(i + 1, j + 1):
                        lv[q] = 2
                    i = j
                    break
                if abs(acc) > abs(have[i]["amount"]):
                    break
            i += 1
        if 2 in lv and sum(r["amount"] for r, v in zip(have, lv) if v == 1) == total:
            for r, v in zip(have, lv):
                r["lv"] = v
            out["breakdown"][role] = "nested"
            continue
        # 上から何行かで合計になるなら、残りは合計の外（繰越金・戻入など）
        acc = 0
        cut = None
        for i, r in enumerate(have):
            acc += r["amount"]
            if acc == total:
                cut = i
                break
        if cut is not None:
            for r in have[cut + 1:]:
                r["role"] = "after"
                r.pop("lv", None)
            out["breakdown"][role] = "prefix"
            continue
        xs = [r["x"] for r in have if r["x"] is not None]
        if xs:
            top = min(xs)
            lv1 = [r for r in have if r["x"] is not None and r["x"] - top <= 6]
            if sum(r["amount"] for r in lv1) == total:
                for r in kids:
                    r["lv"] = 1 if (r["x"] is not None and r["x"] - top <= 6) else 2
                out["breakdown"][role] = "indent"
                continue
        out["breakdown"][role] = "mismatch"
    out["rows"] = rows
    for r in rows:
        r.pop("x", None)

    def val(role):
        for r in rows:
            if r["role"] == role and r.get("amount") is not None:
                return r["amount"]
        return None
    out["income"], out["expense"], out["balance"] = val("income"), val("expense"), val("balance")
    # 検算
    checks = []
    for role, child, name in (("income", "in", "収入"), ("expense", "out", "支出")):
        total = val(role)
        kids = [r["amount"] for r in rows if r["role"] == child and r.get("lv") == 1 and r.get("amount") is not None]
        if total is not None and kids:
            checks.append({"what": name + "の内訳の合計", "expect": total, "got": sum(kids), "ok": sum(kids) == total})
    if out["income"] is not None and out["expense"] is not None and out["balance"] is not None:
        diff = out["income"] - out["expense"]
        after = [r for r in rows if r["role"] == "after" and r.get("amount") is not None]
        if diff != out["balance"] and after and diff - sum(r["amount"] for r in after) == out["balance"]:
            # 支出計の外に書かれた項目（事業所税、繰越金、戻入など）を引くと、差額の欄と合う
            out["outside"] = [r["label"] for r in after]
            checks.append({"what": "収入−支出−（支出計の外の項目）", "expect": out["balance"],
                           "got": diff - sum(r["amount"] for r in after), "ok": True})
        else:
            checks.append({"what": "収入−支出", "expect": out["balance"], "got": diff, "ok": diff == out["balance"]})
    out["checks"] = checks
    out["rest"] = lines[last + 1:]
    return out


def money_sheet(lines):
    """自転車等駐車場・レンタサイクルの「別紙2 収支」。[収入]・[支出]・[納付額] の見出しで区切られている。"""
    out = {"tax": None, "unit": 1, "rows": [], "rest": [], "warn": [], "sheet": True, "header": [],
           "plan_actual": False, "ncols": 1, "breakdown": {}, "checks": []}
    kind = None
    title = None
    for l in lines:
        t = nfkc(l.joined).replace(" ", "")
        if t.startswith("別紙"):
            continue
        m = re.fullmatch(r"\[(.+?)\]", t)
        if m:
            kind = m.group(1)
            continue
        vals = [(s, _amount(s.t)) for s in l.segs if _amount(s.t) is not None]
        if not vals:
            if title is None and "収支" in t:
                title = seg_join(l)
            elif out["rows"] or t.startswith("※"):
                out["rest"].append(l)
            continue
        label = "".join(s.t for s in l.segs if _amount(s.t) is None).strip()
        amount = vals[-1][1]
        role = "other"
        if kind == "収入":
            role = "in"
        elif kind == "支出":
            role = "expense" if re.fullmatch(r"支出計", nfkc(label).replace(" ", "")) else "out"
        elif kind == "納付額":
            role = "balance"
            label = "納付額（" + label + "）" if label and label != "計" else "納付額"
        row = {"label": label, "amount": amount, "note": "", "role": role}
        if kind not in ("収入", "支出", "納付額") and kind:
            row["label"] = f"［{kind}］{label}"
            if kind == "指定管理料" and nfkc(label).replace(" ", "").startswith("収入"):
                out["fee_sheet"] = amount
        if role in ("in", "out"):
            row["lv"] = 1
        out["rows"].append(row)
    out["title"] = title
    ins = [r["amount"] for r in out["rows"] if r["role"] == "in"]
    outs = [r["amount"] for r in out["rows"] if r["role"] == "out"]
    exp = [r["amount"] for r in out["rows"] if r["role"] == "expense"]
    bal = [r["amount"] for r in out["rows"] if r["role"] == "balance"]
    out["income"] = ins[0] if len(ins) == 1 else None
    out["expense"] = exp[0] if exp else None
    out["balance"] = bal[0] if bal else None
    if exp and outs:
        out["checks"].append({"what": "支出の内訳の合計", "expect": exp[0], "got": sum(outs), "ok": sum(outs) == exp[0]})
        out["breakdown"]["expense"] = "flat" if sum(outs) == exp[0] else "mismatch"
    if out["income"] is not None and exp and bal:
        out["checks"].append({"what": "収入−支出", "expect": bal[0], "got": out["income"] - exp[0],
                              "ok": out["income"] - exp[0] == bal[0]})
    return out


# ---------------------------------------------------------------- 本文（見出し・段落・表）

def _is_wide(l, left, width):
    return len(l.segs) == 1 and (l.x1 - l.x0) >= 0.62 * width


def grid(lines):
    """表らしい行のまとまりを、列に分けた行の一覧にする。
    列は、文字のない縦のすきまで決める（数字の右そろえにも強い）。"""
    L = min(l.x0 for l in lines)
    R = max(l.x1 for l in lines)
    width = max(R - L, 1)
    # 1) 短いかたまり（数字や短い語）の位置から、列の候補を作る
    def merge(spans, tol):
        out = []
        for a, b in sorted(spans):
            if out and a <= out[-1][1] + tol:
                out[-1][1] = max(out[-1][1], b)
            else:
                out.append([a, b])
        return out

    allsegs = [s for l in lines for s in l.segs]
    lim = min(0.2 * width, 64.0)
    short = [(s.x0, s.x1) for s in allsegs if (s.x1 - s.x0) < lim]
    cols = merge(short, 3.0) if short else []
    # 2) 長い文のかたまりで、どの列にもほとんど重ならないものは、それ自体を列にする（文章だけの列）
    extra = []
    for s in allsegs:
        w = s.x1 - s.x0
        if w < lim or w > 0.9 * width:
            continue
        ov = sum(max(0.0, min(b, s.x1) - max(a, s.x0)) for a, b in cols)
        if ov < 0.3 * w:
            extra.append((s.x0, s.x1))
    if extra:
        cols = merge([tuple(c) for c in cols] + extra, 3.0)
    if not cols:
        cols = merge([(l.x0, l.x1) for l in lines], 3.0)
    if len(cols) > 16:          # 列が細かく割れすぎたら、すきまの条件をゆるめてまとめる
        cols = merge([tuple(c) for c in cols], 7.0)
    starts = [c[0] for c in cols]

    def col_at(x0, x1):
        best, bi = -1.0, 0
        for i, (a, b) in enumerate(cols):
            ov = min(b, x1) - max(a, x0)
            if ov > best:
                best, bi = ov, i
        return bi

    def col_end(x1):
        k = 0
        for i, (a, b) in enumerate(cols):
            if a < x1 - 2:
                k = i
        return k

    rows = []
    prev = None
    pitches = [b.y - a.y for a, b in zip(lines, lines[1:]) if a.page == b.page and 4 < b.y - a.y < 40]
    pitch = min(pitches) if pitches else 14
    for l in lines:
        cells = []
        for s in l.segs:
            c0 = col_at(s.x0, s.x1)
            c1 = max(c0, col_end(s.x1))
            if cells and cells[-1][0] == c0:
                cells[-1][2] += " " + s.t
                cells[-1][1] = max(cells[-1][1], c1)
            else:
                cells.append([c0, c1, s.t])
        gap = (prev is not None and (prev.page != l.page or l.y - prev.y > pitch * 1.28))
        rows.append({"c": [[a, b - a + 1, t] for a, b, t in cells], "g": 1 if gap else 0})
        prev = l
    widths = []
    for i, (a, b) in enumerate(cols):
        nxt = cols[i + 1][0] if i + 1 < len(cols) else R
        widths.append(max(nxt - a, b - a + 6, 18))
    total = sum(widths)
    widths = [round(w / total * 100, 1) for w in widths]
    first = [c[2] for c in rows[0]["c"]] if rows else []
    head = len(first) >= 3 and len(rows) >= 3 and all(len(t) <= 14 and not re.search(r"\d{2,}", nfkc(t)) for t in first)
    return {"t": "g", "w": widths, "rows": rows, "pt": round(width), "head": 1 if head else 0}


CELL_END = re.compile(r"[。．\.円名件日回人台冊点％%）\)】」分時間月年度]$")


def cell_paras(cell, right=None):
    """表の1マスの中の文章。マスの右端まで届いて、文の途中で終わっている行だけ、次の行とつなぐ。"""
    lines = cell["lines"]
    out = []
    full = False
    for l in lines:
        t = seg_join(l)
        if out and full and not BULLET.match(t) and not CELL_END.search(nfkc(out[-1])):
            out[-1] += t
        else:
            out.append(t)
        full = right is not None and l.x1 >= right - 10
    return [x.strip() for x in out if x.strip()]


def table_block(t):
    """罫線から組み立てた表（layout.tables）を、画面用の形にする。1列しかない囲みは None。"""
    nr, nc = len(t["ys"]) - 1, len(t["xs"]) - 1
    if nc < 2:
        return None
    rows = [[] for _ in range(nr)]
    any_text = False
    for c in t["cells"]:
        text = "\n".join(cell_paras(c, t["xs"][c["c1"] + 1]))
        any_text = any_text or bool(text)
        rows[c["r0"]].append({"x": text, "c": c["c0"], "cs": c["c1"] - c["c0"] + 1, "rs": c["r1"] - c["r0"] + 1})
    if not any_text:
        return None
    width = t["xs"][-1] - t["xs"][0]
    w = [round((t["xs"][i + 1] - t["xs"][i]) / width * 100, 1) for i in range(nc)]
    first = [c["x"] for c in rows[0]]
    head = nr >= 2 and len(first) >= 2 and all(c["rs"] == 1 for c in rows[0]) and \
        all(t_ and len(t_) <= 16 and not re.search(r"\d{3,}", nfkc(t_)) for t_ in first)
    return {"t": "tb", "w": w, "rows": rows, "head": 1 if head else 0, "pt": round(width),
            "_xs": t["xs"], "_page": t["page"], "_top": t["ys"][0]}


def _table_of(line, pages):
    """この行が入っている表（2列以上）を返す。なければ None。"""
    if not pages or line.page not in pages:
        return None
    cx = (line.segs[0].x0 + line.segs[0].x1) / 2
    for t in layout_tables(pages[line.page]):
        x0, y0, x1, y1 = t["bbox"]
        if len(t["xs"]) > 2 and x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= line.y <= y1 + 1:
            return t
    return None


def blocks(lines, pages=None):
    """行のならびを、見出し（h）・段落（p）・表に分ける。
    罫線のある表は、マスごとに文字をまとめた表（tb）にする。罫線のない表らしい行は、位置から列を決めた表（g）にする。"""
    lines = [l for l in lines if l.segs]
    if not lines:
        return []
    out = []
    run = []
    seen = set()

    def flush():
        if run:
            out.extend(_text_blocks(run))
            run.clear()

    for l in lines:
        t = _table_of(l, pages)
        if t is None:
            run.append(l)
            continue
        if id(t) in seen:
            continue
        seen.add(id(t))
        tb = table_block(t)
        if tb is None:
            run.append(l)
            seen.discard(id(t))
            continue
        flush()
        prev = out[-1] if out else None
        if prev and prev.get("t") == "tb" and prev["_page"] == tb["_page"] - 1 and tb["_top"] < 130 \
                and len(prev["_xs"]) == len(tb["_xs"]) and all(abs(a - b) < 4 for a, b in zip(prev["_xs"], tb["_xs"])):
            # ページをまたいで続く表は、1つにつなぐ
            prev["rows"].extend(tb["rows"])
            prev["_page"] = tb["_page"]
        else:
            out.append(tb)
    flush()
    for b in out:
        for k in ("_xs", "_page", "_top"):
            b.pop(k, None)
    return out


def _text_blocks(lines):
    """表の外の行を、見出し（h）・段落（p）・位置から組み立てた表（g）に分ける。"""
    if not lines:
        return []
    left = min(l.x0 for l in lines)
    right = max(l.x1 for l in lines)
    width = max(right - left, 1)
    kinds = []
    for l in lines:
        ms = merged_segs(l)
        t = seg_join(l)
        tn = nfkc(l.joined)
        if len(ms) >= 2:
            kinds.append("T")
        elif SUBHEAD.match(t.strip()) and len(tn) <= 44 and not re.search(r"[。、]$", tn):
            kinds.append("H")
        else:
            kinds.append("S")
    out = []
    i = 0
    n = len(lines)
    while i < n:
        if kinds[i] == "T":
            j = i
            last_t = i
            while j + 1 < n:
                k = j + 1
                if kinds[k] == "T":
                    j = last_t = k
                    continue
                if kinds[k] == "H" and lines[k].x0 <= left + 30:
                    break
                # 表のなかの1マスだけの行（あとに表の行が続く）
                ahead = [q for q in range(k + 1, min(k + 5, n)) if kinds[q] == "T"]
                wide = _is_wide(lines[k], left, width) and lines[k].x0 <= left + 24
                if ahead and not wide and not any(kinds[q] == "H" and lines[q].x0 <= left + 30 for q in range(k, ahead[0])):
                    j = k
                    continue
                # 表の最後のマスの続き（左端から始まらない短い行）
                same = lines[k].page == lines[j].page
                if same and lines[k].y - lines[j].y < 22 and lines[k].x0 > left + 34 and not wide:
                    j = k
                    continue
                break
            out.append(grid(lines[i:j + 1]))
            i = j + 1
        elif kinds[i] == "H":
            t = seg_join(lines[i]).strip()
            lv = 2
            if re.match(r"^[①-⑳]|^[0-9０-９]{1,2}[\)）]|^[ア-オ][\.．\)）]", t):
                lv = 3
            elif re.match(r"^(＜|<|【)", t):
                lv = 3
            out.append({"t": "h", "lv": lv, "x": t})
            i += 1
        else:
            j = i
            while j + 1 < n and kinds[j + 1] == "S":
                j += 1
            for ptext in paragraphs(lines[i:j + 1], right):
                out.append({"t": "p", "x": ptext})
            i = j + 1
    return out


# ---------------------------------------------------------------- 苦情・要望・事故

KIND = re.compile(r"^(苦情・要望|苦情|要望|事故等|事故|意見|その他)$")
COUNT = re.compile(r"^(\d+)件[~～]?$")
VOICE_HEAD = re.compile(r"苦情")
VOICE_HEAD_COUNT = re.compile(r"(苦情|事故).*件数|苦情・事故")      # 件数の欄の見出し（こちらを先に探す）
KIND_CELL = re.compile(r"^(苦情・要望|苦情要望|窓口への相談・要望|相談・要望|苦情|要望|事故|意見)(等|受付|対応|発生|報告)?$")
# 原本の項目名がちがうだけで、同じ欄にあたるもの。画面には原本の名前（label）も出す
KIND_ALIAS = {"苦情要望": "苦情・要望", "窓口への相談・要望": "苦情・要望", "相談・要望": "苦情・要望"}
Q_MARK = re.compile(r"[\[［\(（【]?内容[\]］\)）】][:：]?")
A_MARK = re.compile(r"[\[［\(（【]?対応[\]］\)）】][:：]?|\n[⇒→]")
Q_START = re.compile(r"^(?:\d{1,2}[\.\)]?|[・●○])?\s*[\[\(【]?内容[\]\)】]")


def _voice_section(f):
    """苦情・事故の欄が始まる行と終わる行を探す。(章の名前, 開始, 終了)"""
    for head_rx, key in [(rx, k) for rx in (VOICE_HEAD_COUNT, VOICE_HEAD) for k in ("usage", "plan", "overview", "self")]:
        sec = f.sections.get(key, [])
        for i, l in enumerate(sec):
            t = nfkc(l.joined)
            if not head_rx.search(t) or len(t) > 46:
                continue
            if not re.match(r"^([\(（]\d+[\)）]|[①-⑳●■◆]|\d+[\.\)])", l.joined.strip()):
                continue
            if re.search(r"マニュアル|寄せられた際|総件数", t):
                continue
            # 終わり: 同じ深さか、より浅い見出し
            m = re.match(r"^([\(（]\d+[\)）]|[①-⑳]|[●■◆]|\d+[\.\)])", l.joined.strip())
            style = "paren" if m.group(1)[0] in "(（" else ("circle" if re.match(r"[①-⑳]", m.group(1)) else "other")
            end = len(sec)
            for j in range(i + 1, len(sec)):
                tj = sec[j].joined.strip()
                if sec[j].x0 > l.x0 + 6:
                    continue
                if re.match(r"^[\(（]\d+[\)）]", tj) and len(nfkc(tj)) <= 44:
                    end = j
                    break
                if style == "circle" and re.match(r"^[①-⑳]", tj) and len(nfkc(tj)) <= 44 and sec[j].x0 <= l.x0 + 2:
                    if not re.search(r"内容|対応", nfkc(tj)[:6]):
                        end = j
                        break
            return key, i, end
    # 見出しがなく、表だけがある報告
    for key in ("usage",):
        sec = f.sections.get(key, [])
        for i, l in enumerate(sec):
            segs = [nfkc(q.t).replace(" ", "") for q in l.segs]
            hit = any(KIND.match(a) and COUNT.match(b) for a, b in zip(segs, segs[1:])) or \
                any(re.match(r"^(苦情|要望|事故)\d+件", a) for a in segs[:1])
            if not hit or l.segs[0].x0 > 220:
                continue
            start = i
            for k in range(i - 1, max(i - 8, 0), -1):
                t = nfkc(sec[k].joined)
                if "件数" in t and "項目" in t:
                    start = k
                    break
            end = len(sec)
            for j in range(i + 1, len(sec)):
                tj = sec[j].joined.strip()
                if re.match(r"^[\(（]\d+[\)）]", tj) and len(nfkc(tj)) <= 44 and sec[j].x0 <= l.x0 + 6:
                    end = j
                    break
            f.voice_head_missing = True
            return key, start, end
    return None, None, None


def _items(paras):
    """「①[内容]…[対応]…」の形を、声と対応の組にする。"""
    text = "\n" + "\n".join(paras)
    if Q_MARK.search(text) and A_MARK.search(text):
        parts = Q_MARK.split(text)
        out = []
        for part in parts[1:]:
            qa = A_MARK.split(part, maxsplit=1)
            q = qa[0]
            a = qa[1] if len(qa) > 1 else ""
            a = re.sub(r"\n?[①-⑳]\s*$", "", a)       # 次の番号
            q = q.replace("\n", "").strip()
            a = a.replace("\n", "").strip()
            out.append({"q": q, "a": a})
        return out
    # 「・…」と「→…」の組
    if any(p.startswith(("→", "⇒")) for p in paras):
        out = []
        for p in paras:
            if p.startswith(("→", "⇒")) and out:
                out[-1]["a"] += ("" if not out[-1]["a"] else " ") + p.lstrip("→⇒").strip()
            else:
                out.append({"q": re.sub(r"^[・●○]", "", p).strip(), "a": ""})
        return out
    return []


def _voices_cells(body, pages):
    """罫線のある表から、種類・件数・内容を読む。(行の一覧, 表に使った行の集合) を返す。表がなければ None。"""
    tabs = []
    for l in body:
        t = _table_of(l, pages)
        if t is not None and all(t is not q for q in tabs):
            tabs.append(t)
    rows = []
    used = set()
    hit = False
    cur = None           # いま内容を足している行
    for t in tabs:
        cells = t["cells"]
        text = {id(c): nfkc("".join(l.joined for l in c["lines"])).replace(" ", "") for c in cells}
        counts = [c for c in cells if COUNT.match(text[id(c)])]
        kinds = [c for c in cells if KIND_CELL.match(text[id(c)])]
        if not counts and not (cur is not None and kinds == []):
            continue
        if counts and not kinds and cur is None:
            continue
        hit = hit or bool(counts and kinds)
        x0, y0, x1, y1 = t["bbox"]
        for l in body:
            if l.page == t["page"] and y0 - 1 <= l.y <= y1 + 1:
                used.add(id(l))
        count_rows = {}
        for c in counts:
            count_rows[c["r0"]] = c
        last_kind = None
        for r in range(len(t["ys"]) - 1):
            row = [c for c in cells if c["r0"] == r]
            cc = count_rows.get(r)
            if cc is None:
                # 件数のない行。見出し行か、前のページから続く内容
                body_cells = [c for c in row if text[id(c)] and not KIND_CELL.match(text[id(c)])
                              and text[id(c)] not in ("項目", "件数", "主な内容と対応", "内容と対応", "主な内容", "対応", "内容")]
                if cur is not None and body_cells and not any(KIND_CELL.match(text[id(c)]) for c in row):
                    for c in sorted(body_cells, key=lambda q: q["c0"]):
                        cur["text"].extend(cell_paras(c, t["xs"][c["c1"] + 1]))
                continue
            kind_cell = next((k for k in kinds if k["r0"] <= r <= k["r1"] and k["c1"] < cc["c0"]), None)
            written = KIND_CELL.match(text[id(kind_cell)]).group(1) if kind_cell else None
            kind = KIND_ALIAS.get(written, written) if kind_cell \
                else (last_kind or (cur["kind"] if cur else None))
            as_written = text[id(kind_cell)] if kind_cell and (
                KIND_CELL.match(text[id(kind_cell)]).group(2) not in (None, "等") or written in ("窓口への相談・要望", "相談・要望")) else None
            if kind is None:
                continue
            n = int(COUNT.match(text[id(cc)]).group(1))
            left = [c for c in cells if c["r0"] <= r <= c["r1"] and c["c1"] < cc["c0"] and c is not kind_cell
                    and not KIND_CELL.match(text[id(c)])]
            label = "".join(text_ for text_ in ("".join(cell_paras(c)) for c in sorted(left, key=lambda q: q["c0"])) if text_)
            content = []
            for c in sorted((c for c in cells if c["c0"] > cc["c1"] and c["r0"] <= r <= c["r1"]), key=lambda q: q["c0"]):
                content.extend(cell_paras(c, t["xs"][c["c1"] + 1]))
            content = [p for p in content if not re.fullmatch(r"[―ー－\-—–‐\s]+|なし|無し|特になし", nfkc(p).strip())]
            if label and rows and rows[-1]["kind"] == kind and rows[-1].get("sub") is not None:
                rows[-1]["sub"].append({"label": label, "n": n, "text": content})
                rows[-1]["n"] += n
                cur = rows[-1]["sub"][-1]
            elif label:
                # 種類の下に、さらに区分ごとの件数がある（「①入居者間トラブル 11件」など）。件数は足しあわせる
                rows.append({"kind": kind, "n": n, "text": [], "items": [], "computed": True,
                             "sub": [{"label": label, "n": n, "text": content}]})
                if as_written:
                    rows[-1]["label"] = as_written
                cur = rows[-1]["sub"][-1]
            else:
                rows.append({"kind": kind, "n": n, "text": content, "items": []})
                if as_written:
                    rows[-1]["label"] = as_written      # 「苦情受付」「苦情対応」など、原本の書き方
                cur = rows[-1]
            last_kind = kind
    if not hit:
        return None
    for r in rows:
        r["items"] = _items(r["text"])
        for sb in r.get("sub") or []:
            sb["items"] = _items(sb["text"])
    return rows, used


def _voices_venues(body):
    """「①苦情受付件数」の下に、場所ごとの件数がならぶ形（総合運動場）。件数は足しあわせる。"""
    rows = []
    cur = None
    for l in body:
        t = nfkc(l.joined).replace(" ", "")
        m = re.match(r"^(?:[①-⑳]|\d+[\.\)])?(苦情|要望|事故)[^0-9]{0,8}件数$", nfkc(l.joined).replace(" ", "")) or \
            re.match(r"^[①-⑳](苦情|要望|事故)[^0-9]{0,8}件数$", l.joined.replace(" ", ""))
        if m:
            cur = {"kind": m.group(1), "n": 0, "text": [], "items": [], "computed": True, "sub": [], "_lines": []}
            rows.append(cur)
            continue
        if cur is None:
            continue
        mv = re.match(r"^[・･](.+?)(\d+)件$", t)
        if mv and len(l.segs) >= 2:
            cur["sub"].append({"label": mv.group(1), "n": int(mv.group(2)), "text": [], "items": []})
            cur["n"] += int(mv.group(2))
        else:
            cur["_lines"].append(l)
    rows = [r for r in rows if r["sub"]]
    for r in rows:
        r["text"] = paragraphs(r.pop("_lines"))
    return rows or None


def voices(f, pages=None):
    key, i, end = _voice_section(f)
    if key is None:
        return None
    sec = f.sections[key]
    head = sec[i]
    body = sec[i + 1:end]
    out = {"title": seg_join(head), "rows": [], "counts": {}, "form": None, "section": key, "range": (i, end),
           "page": head.page}
    if getattr(f, "voice_head_missing", False):
        out["title"] = "苦情・事故件数等（見出しなし）"
        body = sec[i:end]

    def finish():
        for r in out["rows"]:
            k = {"事故等": "事故"}.get(r["kind"], r["kind"])
            out["counts"][k] = out["counts"].get(k, 0) + r["n"]
        out["computed"] = any(r.get("computed") for r in out["rows"])
        return out

    got = _voices_cells(body, pages) if pages else None
    if got:
        out["rows"], used = got
        out["form"], out["by"] = "table", "cells"
        out["after"] = [l for l in body if id(l) not in used]
        return finish()
    venues = _voices_venues(body)
    if venues:
        out["rows"] = venues
        out["form"], out["by"] = "venues", "sum"
        out["after"] = []
        return finish()
    # 見出しの行に件数まで書いてある（「①苦情受付件数 ０件」）
    listing = []
    for l in [head] + body:
        t = nfkc(l.joined).replace(" ", "")
        m = re.match(r"^[①-⑳\d\.\)\(（）]*(苦情|要望|事故|意見)(?!・)[^0-9・、]{0,10}?(\d+)件(.*)$", t)
        if m and len(l.segs) <= 3 and l.x0 < 200 and not any(KIND.match(nfkc(s.t)) for s in l.segs):
            listing.append((l, m.group(1), int(m.group(2)), m.group(3)))
            # 同じ行に続けて書かれた種類（「苦情報告件数2件、事故報告件数1件」）
            for m2 in re.finditer(r"[、,](苦情|要望|事故|意見)(?!・)[^0-9・、]{0,10}?(\d+)件", m.group(3)):
                listing.append((l, m2.group(1), int(m2.group(2)), ""))
    # 表の形（項目・件数・主な内容と対応）
    anchors = []
    for bi, l in enumerate(body):
        for k, sg in enumerate(l.segs):
            st = nfkc(sg.t).replace(" ", "")
            mc = COUNT.match(st)
            if not mc and re.fullmatch(r"\d+", st) and k >= 1 and bi + 1 < len(body):
                # 「１２」と「件」が2行に分かれている（せまいマスで折り返されたもの）
                for nx in body[bi + 1:bi + 4]:
                    if nx.page == l.page and nx.y - l.y < 16 and any(
                            nfkc(q.t).strip() == "件" and abs(q.x0 - sg.x0) < 16 for q in nx.segs):
                        mc = re.match(r"(\d+)", st)
                        break
            if mc and k >= 1 and sg.x0 < 260:
                kind = nfkc("".join(q.t for q in l.segs[:k])).replace(" ", "")
                if KIND.match(kind):
                    anchors.append({"l": l, "kind": kind, "n": int(mc.group(1)), "x": sg.x1})
                break
            m2 = re.match(r"^(苦情・要望|苦情|要望|事故等|事故|意見)(\d+)件$", st)
            if m2 and sg.x0 < 220 and k == 0:
                anchors.append({"l": l, "kind": m2.group(1), "n": int(m2.group(2)), "x": sg.x1})
                break
    if len(anchors) >= 2 or (anchors and not listing):
        out["form"] = "table"
        vy = vcoord(body)
        xcut = max(a["x"] for a in anchors) + 2
        first = body.index(anchors[0]["l"])
        # 表の終わり: 最後の項目のあと、左端から始まる行が出たところ
        content = []
        last_anchor = body.index(anchors[-1]["l"])
        stop = len(body)
        for q in range(last_anchor + 1, len(body)):
            if body[q].x0 < min(a["l"].x0 for a in anchors) + 30 and not any(s.x0 >= xcut for s in body[q].segs[:1]):
                stop = q
                break
        for l in body[max(0, first - 12):stop]:
            if body.index(l) < first and not any(s.x0 >= xcut for s in l.segs):
                continue
            segs = [s for s in l.segs if s.x0 >= xcut - 1]
            if not segs:
                continue
            tt = nfkc("".join(s.t for s in segs)).replace(" ", "")
            if tt in ("主な内容と対応", "内容と対応", "主な内容", "対応", "件"):
                continue
            if re.fullmatch(r"[―ー－\-—–‐]+|なし|無し|特になし", tt):
                continue          # 「―」「なし」だけのマスは、中身なしとして扱う
            if body.index(l) < first and re.search(r"主な内容|項目|件数", nfkc(l.joined)):
                continue
            content.append((vy(l), l, segs))
        ys = [vy(a["l"]) for a in anchors]
        cright = max((c[2][-1].x1 for c in content), default=0)
        cbrk = [break_cost("".join(q.t for q in c[2]), c[2][-1].x1, cright) for c in content]
        # 「内容」の印（なければ ①・● などの行頭）の数が、件数の合計とぴったり合うときは、
        # 位置ではなく、上から件数どおりに割りあてる（ページをまたぐ大きな表でも確実）
        texts = [nfkc("".join(q.t for q in c[2])).strip() for c in content]
        want = [a["n"] for a in anchors]
        parts = None
        for rx in (Q_START, re.compile(r"^(?:[①-⑳]|[・●○◆■]|\d+[\.\)])")):
            starts = [k for k, t in enumerate(texts) if rx.match(t)]
            if starts and len(starts) == sum(want):
                parts = []
                at = 0          # 何番めの項目から
                for k, nk in enumerate(want):
                    lo = starts[at] if at < len(starts) and nk else (parts[-1][1] if parts else 0)
                    if k == 0 and nk:
                        lo = 0
                    hi = starts[at + nk] if at + nk < len(starts) else len(content)
                    if nk == 0:
                        hi = lo
                    parts.append((lo, hi))
                    at += nk
                # 最後の件数ありの行が、残りをすべて受けとる
                last = max((k for k, nk in enumerate(want) if nk), default=None)
                if last is not None:
                    parts[last] = (parts[last][0], len(content))
                    for k in range(last + 1, len(parts)):
                        parts[k] = (len(content), len(content))
                break
        if parts is None:
            # 「内容」の印があるときは、印のない行の手前では区切らない
            marks = [bool(Q_START.match(t)) for t in texts]
            if any(marks):
                for q in range(len(cbrk) - 1):
                    if not marks[q + 1]:
                        cbrk[q] += 14.0
            parts = assign_rows(ys, [c[0] for c in content], empty_cost=6.0, breaks=cbrk,
                                strict=[a["n"] == 0 for a in anchors],
                                pages=([a["l"].page for a in anchors], [c[1].page for c in content]))
            out["by"] = "position"
        else:
            out["by"] = "count"

        class _L:      # paragraphs() に渡すための、右の列だけの行
            def __init__(self, l, segs):
                self.segs, self.page, self.y = segs, l.page, l.y
                self.x0, self.x1 = segs[0].x0, segs[-1].x1
        for a, (p0, p1) in zip(anchors, parts):
            ls = [_L(l, segs) for _, l, segs in content[p0:p1]]
            paras = paragraphs(ls) if ls else []
            paras = [p for p in paras if not re.fullmatch(r"[―ー－\-—–‐\s]+|なし|無し|特になし", nfkc(p).strip())]
            row = {"kind": a["kind"], "n": a["n"], "text": paras, "items": _items(paras)}
            out["rows"].append(row)
        out["after"] = body[stop:]
    elif listing:
        out["form"] = "list"
        used = set()
        for l, kind, n, rest in listing:
            used.add(id(l))
            out["rows"].append({"kind": kind, "n": n, "text": [], "items": []})
        rest_lines = [l for l in body if id(l) not in used]
        out["after"] = rest_lines
    else:
        # 文で書かれている（「苦情報告件数2件、事故報告件数1件」）
        out["form"] = "text"
        text = "".join(nfkc(l.joined) for l in body[:3])
        for m in re.finditer(r"(苦情・要望|苦情|要望|事故)(?!・)[^0-9、。・]{0,8}?(\d+)件", text):
            if m.group(1) not in [r["kind"] for r in out["rows"]]:
                out["rows"].append({"kind": m.group(1), "n": int(m.group(2)), "text": [], "items": []})
        out["after"] = body
    for r in out["rows"]:
        k = {"事故等": "事故", "苦情・要望": "苦情・要望"}.get(r["kind"], r["kind"])
        out["counts"][k] = out["counts"].get(k, 0) + r["n"]
    return out


def usage_rate(lines):
    """「利用率」の列がある表の、合計の行の値（％）。なければ None。"""
    col = None
    prevcol = None
    for l in lines:
        for s in l.segs:
            st = nfkc(s.t).replace(" ", "")
            if st == "利用率":
                col = (s.x0 + s.x1) / 2
                prevcol = None
            elif st in ("前年度", "前年度利用率") and col is not None and prevcol is None:
                prevcol = (s.x0 + s.x1) / 2
        first = nfkc("".join(s.t for s in l.segs[:2])).replace(" ", "")
        if col is not None and re.match(r"^(合計|総合計|計)", first):
            best = None
            prev = None
            for s in l.segs:
                m = re.fullmatch(r"(\d+(?:\.\d+)?)%", nfkc(s.t).replace(" ", ""))
                if not m:
                    continue
                cx = (s.x0 + s.x1) / 2
                if abs(cx - col) < 28 and best is None:
                    best = float(m.group(1))
                elif prevcol is not None and abs(cx - prevcol) < 28 and prev is None:
                    prev = float(m.group(1))
            if best is not None:
                return {"rate": best, "prev": prev}
    return None


# ---------------------------------------------------------------- 所管ごとの「苦情・事故一覧」

def complaint_list(pages, nums):
    """報告書に付いている、所管ごとの苦情・事故の一覧を読む。
    {"title", "pages", "entries": [{"name", "苦情", "事故", "page"}]}。施設ごとの報告の件数と突きあわせるのに使う。"""
    if not nums:
        return None
    first = pages[nums[0]]["lines"]
    title = "".join(seg_join(l) for l in first[:2]) if "一覧" not in nfkc(first[0].joined) else seg_join(first[0])
    entries = []
    cur = None
    mode = None
    for n in nums:
        pg = pages[n]
        # 表の形（障害福祉部）: 施設名称・指定管理者・苦情報告・事故報告
        done = False
        for t in layout_tables(pg):
            head = nfkc("".join("".join(l.joined for l in c["lines"]) for c in t["cells"] if c["r0"] <= 1))
            if "苦情報告" in head and "事故報告" in head:
                nc = len(t["xs"]) - 1
                for r in range(len(t["ys"]) - 1):
                    row = sorted((c for c in t["cells"] if c["r0"] == r), key=lambda q: q["c0"])
                    texts = [nfkc("".join(l.joined for l in c["lines"])).replace(" ", "") for c in row]
                    if len(row) >= 4 and re.fullmatch(r"\d+", texts[-1]) and re.fullmatch(r"\d+", texts[-2]) and texts[0]:
                        entries.append({"name": texts[0], "苦情": int(texts[-2]), "事故": int(texts[-1]), "page": n})
                done = True
        if done:
            continue
        # 箇条書きの形（区民生活）: 【施設名】 苦情 N件、事故 N件
        for l in pg["lines"]:
            t = nfkc(l.joined).replace(" ", "")
            m = re.match(r"^【(.+?)】$", t)
            if m:
                cur = {"name": m.group(1), "苦情": None, "事故": None, "page": n}
                entries.append(cur)
                mode = None
                continue
            if cur is None:
                continue
            m = re.match(r"^苦情(\d+)件[、,]?事故(\d+)件", t)
            if m:
                cur["苦情"], cur["事故"] = int(m.group(1)), int(m.group(2))
                continue
            m = re.match(r"^<(苦情|事故)>$", t)
            if m:
                mode = m.group(1)
                continue
            m = re.match(r"^[・･](.+?)(\d+)件$", t)
            if m and mode and l.x0 < 80:
                cur.setdefault("_venue", True)
                cur[mode] = (cur[mode] or 0) + int(m.group(2))
    for e in entries:
        e.pop("_venue", None)
    return {"title": title, "pages": nums, "entries": entries}
