#!/usr/bin/env python3
"""区のオープンデータ「指定管理者制度導入施設一覧（令和8年4月現在）」を読み、施設台帳の id に結びつける。

    python3 scripts/opendata.py

入力: data/opendata/shiteikanrisisetsuichiranr8.xlsx
      （https://www.city.setagaya.lg.jp/02005/9240.html 。CC BY 4.0。2026-12-14 に取得）
出力: data/opendata/r8-operators.json   … build.py が読み、施設ごとの「その後の指定管理者」に使う

Excel は標準ライブラリ（zipfile と XML）で読む。セルには、ふりがな（rPh）が入っていることがあるので、それは捨てる。
"""
import json
import os
import re
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "opendata", "shiteikanrisisetsuichiranr8.xlsx")
OUT = os.path.join(ROOT, "data", "opendata", "r8-operators.json")
SOURCE = {
    "title": "指定管理者制度導入施設一覧（令和8年4月現在）",
    "asof": "2026-04-01",
    "url": "https://www.city.setagaya.lg.jp/02005/9240.html",
    "license": "CC BY 4.0",
    "publisher": "世田谷区",
}
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

# 台帳の match だけでは決まらない行（1件の報告に、一覧の何行かがまとまっているもの）
EXTRA = {
    "jutaku": r"^(区営住宅|特定公共賃貸住宅|ファミリー住宅|高齢者借上げ集合住宅)$",
}


def text_of(si):
    """共有文字列1つ。ふりがな（rPh）の中の t は入れない。"""
    parts = []
    for child in si:
        if child.tag == M + "t":
            parts.append(child.text or "")
        elif child.tag == M + "r":
            parts.extend(t.text or "" for t in child.iter(M + "t"))
    return "".join(parts)


def rows(path):
    z = zipfile.ZipFile(path)
    shared = [text_of(si) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(M + "si")]
    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    for row in sheet.iter(M + "row"):
        cells = {}
        for c in row.findall(M + "c"):
            col = re.match(r"[A-Z]+", c.get("r")).group(0)
            v = c.find(M + "v")
            if c.get("t") == "s" and v is not None:
                cells[col] = shared[int(v.text)]
            elif c.get("t") == "inlineStr":
                cells[col] = "".join(t.text or "" for t in c.iter(M + "t"))
            elif v is not None:
                cells[col] = v.text
        yield int(row.get("r")), cells


def clean(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or "")).strip()


def wareki_date(s):
    m = re.match(r"令和(\d+|元)年(\d+)月(\d+)日", s)
    if not m:
        return None
    y = 2018 + (1 if m.group(1) == "元" else int(m.group(1)))
    return f"{y:04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def main():
    if not os.path.exists(SRC):
        sys.exit("Excel がありません: " + SRC)
    reg = json.load(open(os.path.join(ROOT, "data", "registry.json"), encoding="utf-8"))
    out, unmatched = [], []
    for r, c in rows(SRC):
        if r == 1 or not c.get("B"):
            continue
        name = clean(c.get("B"))
        period = re.split(r"[～〜~]", clean(c.get("D")))
        rec = {"row": r, "no": c.get("A"), "name": name, "op": clean(c.get("C")),
               "from": wareki_date(period[0]) if period else None,
               "to": wareki_date(period[1]) if len(period) > 1 else None,
               "dept": [clean(c.get("E")), clean(c.get("F"))]}
        hits = [f["id"] for f in reg["facilities"]
                if re.search(EXTRA.get(f["id"], f["match"]), name) or (f.get("formal") and clean(f["formal"]) == name)]
        hits = list(dict.fromkeys(hits))
        if len(hits) != 1:
            unmatched.append((name, hits))
            rec["id"] = None
        else:
            rec["id"] = hits[0]
        if not rec["from"] or not rec["to"]:
            sys.exit(f"{r}行め: 指定期間を読めません: {c.get('D')}")
        out.append(rec)
    used = {x["id"] for x in out if x["id"]}
    missing = [f["id"] for f in reg["facilities"] if f["id"] not in used]
    with open(OUT, "w", encoding="utf-8") as fp:
        json.dump({"source": SOURCE, "rows": out, "unmatched": [n for n, _ in unmatched], "missing": missing},
                  fp, ensure_ascii=False, indent=1)
    print(f"一覧 {len(out)}行、台帳に結びついた行 {len(out) - len(unmatched)}、施設 {len(used)}/{len(reg['facilities'])}")
    for n, h in unmatched:
        print("  結びつかない行:", n, h)
    for m in missing:
        print("  一覧に見当たらない施設:", m)


if __name__ == "__main__":
    main()
