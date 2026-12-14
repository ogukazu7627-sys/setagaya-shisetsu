"""事業報告書（位置つきの文字）→ 検算 → site/data/*.json

  python3 scripts/build.py            データを作る
  python3 scripts/build.py --report   検算の結果をくわしく出す

出すもの
  site/data/index.json      施設の一覧（年度ごとの要点）、分類、年度、検算のまとめ
  site/data/f/<id>.json     施設ごとの全文（年度ごと）

標準ライブラリだけで動く。先に scripts/fixpdf.py と bin/pdfchars で data/chars/*.jsonl を作っておく。
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import parse      # noqa: E402
import report     # noqa: E402
from layout import nfkc  # noqa: E402

ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, "site", "data")
YEAR_KEYS = ["r5", "r6", "r7"]

CORP = [
    (r"^\(株\)", "株式会社"), (r"\(株\)$", "株式会社"),
    (r"^\(公財\)", "公益財団法人"), (r"^\(公社\)", "公益社団法人"),
    (r"^\(社福\)", "社会福祉法人"), (r"^NPO法人", "特定非営利活動法人"),
]


def norm_operator(s):
    """運営者の名前の書き方をそろえる（（株）→株式会社、空白をとる など）。"""
    if not s:
        return None
    t = nfkc(s).replace(" ", "").replace("\u3000", "").lstrip(":：")
    for rx, full in CORP:
        t = re.sub(rx, full, t)
    return t


def operator_kind(name):
    if not name:
        return "その他"
    if "運営協議会" in name:
        return "地域の運営協議会"
    if "グループ" in name:
        return "共同事業体"
    for key, label in (("株式会社", "株式会社"), ("公益財団法人", "公益財団法人"), ("公益社団法人", "公益社団法人"),
                       ("社会福祉法人", "社会福祉法人"), ("特定非営利活動法人", "NPO法人"),
                       ("労働者協同組合", "労働者協同組合")):
        if key in name:
            return label
    return "その他"


def area_of(address, areas):
    if not address:
        return None
    t = nfkc(address).replace(" ", "")
    if "群馬県" in t:
        return "区外"
    m = re.search(r"世田谷区(.+)", t)
    town = m.group(1) if m else t
    best = None
    for area, towns in areas.items():
        for name in towns:
            if town.startswith(name) and (best is None or len(name) > len(best[1])):
                best = (area, name)
    return best[0] if best else None


def clean_address(s):
    if not s:
        return None
    t = s.strip().lstrip("）)").strip()
    t = re.sub(r"^(移転前|大蔵運動場)[:：]", "", t)
    return t


def fee_of(mo):
    """収入のうち、区が払う指定管理料。"""
    if not mo:
        return None
    if mo.get("fee_sheet") is not None:
        return mo["fee_sheet"]
    for r in mo["rows"]:
        if r["role"] == "in" and r.get("lv") == 1 and r.get("amount") is not None:
            if "指定管理料" in nfkc(r["label"]) or "指定管理料" in nfkc(r.get("note", "")):
                return r["amount"]
    return None


def split_appendix(f):
    """報告の末尾につく「別紙」のページを切り分ける。{ページ: 行}"""
    pages = {}
    order = []
    for l in f.lines:
        pages.setdefault(l.page, []).append(l)
        if l.page not in order:
            order.append(l.page)
    app = []
    for p in order:
        head = " ".join(nfkc(l.joined) for l in pages[p][:3])
        if re.search(r"別紙\s*\d", head) and p != order[0]:
            app.append(p)
    if not app:
        return []
    app_set = set(app)
    for key in list(f.sections):
        f.sections[key] = [l for l in f.sections[key] if l.page not in app_set]
    return [(p, pages[p]) for p in app]


def bundle_of(entry, f, name_raw):
    """何か所ぶんをまとめた報告か（区営住宅・自転車等駐車場・レンタサイクルポート、分館や分場をふくむ施設）。"""
    text = "".join(nfkc(l.joined) for l in f.all_lines)
    if entry["id"] == "jutaku":
        m = re.search(r"(\d+)施設", nfkc(name_raw or ""))
        return {"n": int(m.group(1)), "unit": "施設", "text": f"区営住宅・区立住宅 {m.group(1)}施設をまとめた報告"} if m else None
    if entry["id"] == "churinjo":
        m = re.search(r"自転車等駐車場\(?(\d+)か所", text)
        return {"n": int(m.group(1)), "unit": "か所", "text": f"{m.group(1)}か所をまとめた報告"} if m else None
    if entry["id"] == "rental-cycle":
        m = re.search(r"レンタサイクルポート\(?(\d+)か所", text)
        return {"n": int(m.group(1)), "unit": "か所", "text": f"{m.group(1)}か所をまとめた報告"} if m else None
    if entry.get("bundle"):
        return {"n": None, "unit": "", "text": entry["bundle"] + "をまとめた報告"}
    return None


def partial_of(period, year):
    """指定期間が年度の途中から始まっているとき、その年度に入る月数。"""
    if not period:
        return None
    y, m, d = (int(x) for x in period[0].split("-"))
    fy = y if m >= 4 else y - 1
    if fy != year or (m == 4 and d == 1):
        return None
    months = (3 - m) % 12 + 1
    return {"from": period[0], "months": months}


def build_year(key, reg, known):
    facs, pages = report.facilities(key)
    year = report.YEARS[key]
    out = []
    problems = []
    lists = []
    for f in facs:
        f.all_lines = list(f.lines)
        if f.group_pages:
            cl = parse.complaint_list(pages, f.group_pages)
            if cl:
                lists.append(cl)
        m = parse.meta(f)
        head_text = " ".join(nfkc(l.joined) for l in f.lines[:40])
        name_raw = m["name"]
        probe = nfkc(name_raw) if name_raw else ("レンタサイクル" if "レンタサイクル" in head_text[:600] else
                                                 ("自転車等駐車場" if "自転車等駐車場" in head_text else nfkc(f.title)))
        probe = probe.replace(" ", "")
        hit = [r for r in reg["facilities"] if re.search(r["match"], probe)]
        if len(hit) != 1:
            raise SystemExit(f"{key} p{f.printed}: 台帳と1対1に対応しません（{probe} → {[h['id'] for h in hit]}）")
        entry = hit[0]
        appendix = split_appendix(f)
        ev = parse.evaluation(f)
        mo = parse.money(f)
        if (not mo or not mo["rows"]) and appendix:
            for p, lines in appendix:
                if re.search(r"別紙\s*2", " ".join(nfkc(l.joined) for l in lines[:2])):
                    mo = parse.money_sheet(lines)
        vo = parse.voices(f, pages)
        period = parse.parse_period(m["period"])
        op = norm_operator(m["operator"])
        rec = {
            "id": entry["id"], "year": year, "key": key, "wareki": report.WAREKI[key],
            "pdf": report.PDF_URL[key], "page": f.page_nums[0], "pages": len(f.page_nums), "printed": f.printed,
            "name_raw": name_raw, "address": clean_address(m["address"]), "operator": op,
            "operator_raw": m["operator"], "period": period, "period_raw": m["period"],
            "dept": list(report.split_dept(f.dept)), "committee": f.committee,
            "partial": partial_of(period, year), "bundle": bundle_of(entry, f, name_raw),
            # 章ごとの、原本（PDF）のページ
            "pg": {k: v[0].page for k, v in f.sections.items() if v and k != "head"},
            "pge": {k: v[-1].page for k, v in f.sections.items() if v and k != "head"},     # 章の終わりのページ
        }
        # 本文
        usage_lines = f.sections.get("usage", [])[1:]
        if vo and vo["section"] == "usage":
            i, end = vo["range"]
            usage_lines = f.sections["usage"][1:i] + f.sections["usage"][end:]
        rec["overview"] = parse.blocks(f.sections.get("overview", [])[1:], pages)
        rec["usage"] = parse.blocks(usage_lines, pages)
        rec["usage_title"] = parse.seg_join(f.sections["usage"][0]) if f.sections.get("usage") else None
        rec["rate"] = parse.usage_rate(f.sections.get("usage", []))
        rec["plan"] = parse.blocks(f.sections.get("plan", [])[1:], pages)
        rec["self"] = parse.blocks(f.sections.get("self", [])[1:], pages)
        if vo:
            sec = f.sections[vo["section"]]
            i, end = vo["range"]
            rec["voices"] = {"title": vo["title"], "form": vo["form"], "by": vo.get("by"), "counts": vo["counts"],
                             "computed": bool(vo.get("computed")), "page": vo.get("page"),
                             "rows": vo["rows"], "raw": parse.blocks(sec[i + 1:end], pages),
                             "after": parse.blocks(vo.get("after", []), pages)}
            rec["pg"]["voices"] = vo.get("page")
        else:
            rec["voices"] = None
        if mo:
            rest = parse.blocks(mo.pop("rest"), pages) if mo.get("rest") else []
            mo.pop("rest", None)
            mo["rest"] = rest
            mo["fee"] = fee_of(mo)
            rec["money"] = mo
        else:
            rec["money"] = None
        if ev:
            rec["eval"] = ev
            # 検算
            cs = ev["cats"]
            sc = sum(c["score"] or 0 for c in cs)
            mx = sum(c["max"] or 0 for c in cs)
            checks = []
            checks.append({"what": "分類ごとの点の合計", "expect": f"{ev['total']}/{ev['max']}", "got": f"{sc}/{mx}",
                           "ok": (sc, mx) == (ev["total"], ev["max"])})
            bad = []
            for c in cs:
                its = [it for it in ev["items"] if it["cat"] == c["no"] and it["score"] is not None]
                got = (sum(it["score"] for it in its), sum(it["max"] for it in its))
                if got != (c["score"], c["max"]):
                    bad.append({"cat": c["label"], "expect": f"{c['score']}/{c['max']}", "got": f"{got[0]}/{got[1]}"})
            checks.append({"what": "項目の点の合計", "ok": not bad, "bad": bad})
            if ev["total"] and ev["max"]:
                pct = ev["total"] / ev["max"] * 100
                rule = "S" if pct >= 80 else "A" if pct >= 70 else "B" if pct >= 60 else "C"
                checks.append({"what": "総合評価と配点の割合", "ok": rule == ev["grade"], "expect": ev["grade"],
                               "got": rule, "pct": round(pct, 1)})
            ev["checks"] = checks
            if getattr(f, "eval_heading_missing", False):
                ev["warn"].append("原本に章の見出し（6.事業実績の評価）がありません")
        else:
            rec["eval"] = None
        rec["appendix"] = [{"page": p, "blocks": parse.blocks(lines, pages)} for p, lines in appendix]
        rec["sections"] = f.order
        out.append((entry, rec))
        for w in (ev or {}).get("warn", []):
            problems.append(f"{key} p{f.printed} {entry['name']}: {w}")

    # 所管ごとの「苦情・事故一覧」と、施設ごとの報告の件数を突きあわせる
    by_id = {entry["id"]: rec for entry, rec in out}
    list_out = []
    for cl in lists:
        tot = {}
        for e in cl["entries"]:
            hit = [r for r in reg["facilities"] if re.search(r["match"], e["name"])]
            if len(hit) != 1:
                raise SystemExit(f"{key}: 一覧の「{e['name']}」が台帳と1対1に対応しません")
            t = tot.setdefault(hit[0]["id"], {"苦情": 0, "事故": 0, "page": e["page"]})
            t["苦情"] += e["苦情"] or 0
            t["事故"] += e["事故"] or 0
        ng = []
        for fid, t in tot.items():
            rec = by_id.get(fid)
            if rec is None:
                continue
            mine = (rec["voices"] or {}).get("counts") or {}
            same = mine.get("苦情") == t["苦情"] and mine.get("事故", 0) == t["事故"] if "苦情" in mine else None
            if rec["voices"] is not None:
                rec["voices"]["list"] = dict(t, title=cl["title"], same=same)
            if same is False:
                ng.append({"id": fid, "list": {"苦情": t["苦情"], "事故": t["事故"]}, "report": mine})
        list_out.append({"title": cl["title"], "page": cl["pages"][0], "pages": len(cl["pages"]),
                         "n": len(tot), "ng": ng})
    return out, problems, list_out


def summary(rec):
    """一覧に載せる、年度ごとの要点。"""
    ev, mo, vo = rec["eval"], rec["money"], rec["voices"]
    s = {
        "op": rec["operator"], "period": rec["period"], "dept": rec["dept"], "page": rec["page"],
        "printed": rec["printed"], "pages": rec["pages"],
    }
    if rec.get("partial"):
        s["partial"] = rec["partial"]
    if rec.get("bundle"):
        s["bundle"] = rec["bundle"]
    if ev:
        gap = next((c for c in ev.get("checks", []) if c["what"] == "総合評価と配点の割合" and not c["ok"]), None)
        if gap:
            s["gap"] = {"pct": gap["pct"], "rule": gap["got"]}
        s["items"] = sum(1 for it in ev["items"] if it["score"] is not None)
        s.update({"grade": ev["grade"], "total": ev["total"], "max": ev["max"],
                  "cats": [[c["label"], c["score"], c["max"]] for c in ev["cats"]],
                  "next": ev["next"][:1], "remarks": ev["remarks"][:1], "prev": ev["prev"][:1],
                  "top": sum(1 for it in ev["items"] if it["score"] is not None and it["score"] == it["max"] and it["max"] == 3),
                  "low": sum(1 for it in ev["items"] if it["score"] is not None and it["score"] <= 1)})
    if mo:
        s.update({"income": mo.get("income"), "expense": mo.get("expense"), "balance": mo.get("balance"),
                  "fee": mo.get("fee")})
        s["fee_none"] = None if mo.get("fee") is not None else (
            "収支が別紙にあり、指定管理料の行がありません" if mo.get("sheet") else "収支の表に指定管理料の行がありません")
        if s["fee_none"]:
            # 集計に入らない報告は、収入の行の名前を出して、何が書かれているかを確かめられるようにする
            s["fee_rows"] = [{"label": r["label"], "amount": r.get("amount"), "note": r.get("note", "")[:60]}
                             for r in mo["rows"] if r["role"] == "in" and r.get("lv") == 1][:5]
    if vo:
        s["voices"] = vo["counts"]
        s["voices_sum"] = bool(vo.get("computed"))
        s["voice_items"] = sum(len(r["items"]) + sum(len(sb.get("items", [])) for sb in r.get("sub") or [])
                               for r in vo["rows"])
    if rec.get("rate"):
        s["rate"] = rec["rate"]
    return s


def main():
    verbose = "--report" in sys.argv
    reg = json.load(open(os.path.join(ROOT, "data", "registry.json"), encoding="utf-8"))
    # 1回め: 点のついた項目名を集める（点の書かれていない項目を見分けるため）
    for key in YEAR_KEYS:
        for f in report.facilities(key)[0]:
            parse.evaluation(f)
    parse.KNOWN_ITEMS |= parse.KNOWN_ITEMS_SEEN

    by_id = {}
    problems = []
    counts = {}
    lists = {}
    for key in YEAR_KEYS:
        recs, probs, lst = build_year(key, reg, parse.KNOWN_ITEMS)
        lists[str(report.YEARS[key])] = lst
        problems += probs
        counts[key] = len(recs)
        seen = set()
        for entry, rec in recs:
            if entry["id"] in seen:
                raise SystemExit(f"{key}: {entry['id']} が2回出てきます")
            seen.add(entry["id"])
            by_id.setdefault(entry["id"], {"entry": entry, "years": {}})["years"][str(rec["year"])] = rec

    os.makedirs(os.path.join(SITE, "f"), exist_ok=True)
    facilities = []
    check_rows = []
    for no, entry in enumerate(reg["facilities"], 1):
        if entry["id"] not in by_id:
            continue
        years = by_id[entry["id"]]["years"]
        latest = years[max(years)]
        address = entry.get("address") or latest["address"]
        area = entry.get("area") or area_of(address, reg["areas"])
        if area is None:
            raise SystemExit(f"{entry['name']}: 住所から地域が決まりません（{address}）")
        head = {"id": entry["id"], "no": no, "name": entry["name"], "formal": entry.get("formal"),
                "kana": entry.get("kana", ""), "cat": entry["cat"], "area": area, "address": address}
        facilities.append(dict(head, years={y: summary(r) for y, r in years.items()}))
        with open(os.path.join(SITE, "f", entry["id"] + ".json"), "w", encoding="utf-8") as fp:
            json.dump(dict(head, years=years), fp, ensure_ascii=False, separators=(",", ":"))
        for y, r in sorted(years.items()):
            for c in (r["eval"] or {}).get("checks", []):
                if not c["ok"]:
                    check_rows.append({"id": entry["id"], "name": entry["name"], "year": int(y), "kind": "eval", **c})
            for c in (r["money"] or {}).get("checks", []):
                if not c["ok"]:
                    check_rows.append({"id": entry["id"], "name": entry["name"], "year": int(y), "kind": "money", **c})

    # その後の指定管理者（区のオープンデータ「指定管理者制度導入施設一覧」）。報告書とは別の資料なので、別の欄に入れる
    opendata = None
    od_path = os.path.join(ROOT, "data", "opendata", "r8-operators.json")
    if os.path.exists(od_path):
        od = json.load(open(od_path, encoding="utf-8"))
        rows = {}
        for r in od["rows"]:
            if r["id"]:
                rows.setdefault(r["id"], []).append({"name": r["name"], "op": norm_operator(r["op"]), "from": r["from"], "to": r["to"]})
        for f in facilities:
            if f["id"] in rows:
                # 同じ団体・同じ期間の行（区営住宅の4行など）は1つにまとめる
                seen, uniq = set(), []
                for x in rows[f["id"]]:
                    k = (x["op"], x["from"], x["to"])
                    if k not in seen:
                        seen.add(k)
                        uniq.append(x)
                f["now"] = uniq
        opendata = dict(od["source"], missing=[m for m in od["missing"] if m in by_id])

    # トップに出す「声とこたえ」の例（1施設1つまで、長すぎないもの。原本の並び順で先頭から）
    picks = {}
    for entry in reg["facilities"]:
        if entry["id"] not in by_id:
            continue
        for y, r in by_id[entry["id"]]["years"].items():
            for row in (r["voices"] or {}).get("rows", []):
                hit = [it for it in row["items"] if 10 <= len(it["q"]) <= 80 and 12 <= len(it["a"]) <= 130
                       and not re.match(r"^[0-9０-９①-⑳\.．・\s]", it["q"])]
                if hit:
                    picks.setdefault(y, []).append({"id": entry["id"], "kind": row["kind"], "q": hit[0]["q"], "a": hit[0]["a"]})
                    break
    n_eval = sum(1 for f in facilities for s in f["years"].values() if s.get("grade"))
    n_money = sum(1 for f in facilities for s in f["years"].values() if s.get("income") is not None or s.get("expense") is not None)
    fix = json.load(open(os.path.join(ROOT, "data", "fixed", "r7-fix.json"), encoding="utf-8"))
    index = {
        "generated": datetime.date.today().isoformat(),
        "source": "https://www.city.setagaya.lg.jp/02005/9241.html",
        "years": [{"year": report.YEARS[k], "key": k, "wareki": report.WAREKI[k], "pdf": report.PDF_URL[k],
                   "count": counts[k]} for k in YEAR_KEYS],
        "categories": reg["categories"],
        "facilities": facilities,
        "picks": picks,
        "lists": lists,
        "opendata": opendata,
        "checks": {"reports": sum(counts.values()), "eval": n_eval, "money": n_money, "ng": check_rows,
                   "glyph_fix": {"cmaps": len(fix["cmaps"]), "entries": sum(c["fixed"] for c in fix["cmaps"]),
                                 "pairs": fix["pairs"], "by_rule": fix["by_rule"]}},
    }
    with open(os.path.join(SITE, "index.json"), "w", encoding="utf-8") as fp:
        json.dump(index, fp, ensure_ascii=False, separators=(",", ":"))
    if opendata and verbose:
        last = str(max(report.YEARS.values()))
        later, other = [], []
        for f in facilities:
            s = f["years"].get(last)
            if not s or "now" not in f:
                continue
            for x in f["now"]:
                if s.get("period") and x["from"] > s["period"][1]:
                    later.append(f"{f['name']}（{'同じ団体' if x['op'] == s['op'] else x['op']}）")
                elif x["op"] != s["op"]:
                    other.append(f"{f['name']}: 報告 {s['op']} ／ 一覧 {x['op']}")
        print(f"区の施設一覧（{opendata['asof']} 現在）: 報告のあとに次の期間が始まった施設 {len(later)}")
        for t in later:
            print("   ", t)
        print(f"   報告と運営者がちがう行 {len(other)}、一覧に見当たらない施設 {len(opendata['missing'])} {opendata['missing']}")
        for t in other:
            print("   ", t)

    print(f"報告 {sum(counts.values())} 件（" + "、".join(f"{report.WAREKI[k]} {counts[k]}件" for k in YEAR_KEYS) + f"）、施設 {len(facilities)}")
    print(f"評価を読めた報告 {n_eval} 件、収支を読めた報告 {n_money} 件")
    if check_rows:
        print(f"検算で合わなかったもの {len(check_rows)} 件（原本の表どうしの食いちがい。画面にそのまま出す）")
        for c in check_rows:
            if c.get("bad"):
                detail = "、".join(f"{b['cat']}: 項目の合計 {b['got']} ／ 分類の表 {b['expect']}" for b in c["bad"])
            else:
                detail = f"{c.get('got')} ／ 報告書 {c.get('expect')}"
            print(f"   {report.WAREKI['r' + str(c['year'] - 2018)]} {c['name']}  {c['what']}  {detail}")
    else:
        print("検算: すべて一致")
    for y, lst in lists.items():
        for l in lst:
            print(f"{y} {l['title'][:34]}: {l['n']}施設と照合、食いちがい {len(l['ng'])}")
            for x in l["ng"]:
                print("     ", x)
    if problems and verbose:
        print("注意:")
        for p in problems:
            print("  ", p)
    size = sum(os.path.getsize(os.path.join(SITE, "f", x)) for x in os.listdir(os.path.join(SITE, "f")))
    print(f"index.json {os.path.getsize(os.path.join(SITE, 'index.json')) // 1024}KB、施設ごと 計 {size // 1024}KB")


if __name__ == "__main__":
    main()
