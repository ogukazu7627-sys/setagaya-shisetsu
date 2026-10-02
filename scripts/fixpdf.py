"""令和7年度の報告書PDFにある「文字の対応表（ToUnicode）」の不具合を直した、作業用のコピーを作る。

何が起きているか
  PDF の文字は「フォントのなかの番号（グリフ番号）」で置かれていて、番号と文字の対応表が別に付いている。
  令和7年度のPDFでは、MS明朝・MS P明朝の一部（11個）で、グリフ番号 33FF〜34FF（と 46FF〜47FF）の
  対応表が「先頭の文字から順に1ずつ増やした符号」になっている。実際のフォントは符号に飛びがあるので、
  画面では「運営」と見えるのに、文字を取り出すと「遀営」になる（進→逭、適→遚、部→邪、配→郤 など）。

どう直すか（推測では直さない）
  1. 同じフォントの正しい対応表が、令和6年度のPDFと、令和7年度のPDFの壊れていないフォントに入っている。
     そこからグリフ番号→文字の「参照表」を作る（食いちがいが1つでもあれば止まる）。
  2. 壊れた対応表の項目を、参照表の文字に置きかえる。
  3. 参照表にないグリフ番号は、次のどちらかで決める。どちらも当てはまらなければ止まる。
     a. 「フォントの文字を符号順に並べた順番＝グリフ番号の順番（JIS X 0213）」という規則。
        その範囲の、参照表にある項目すべてで合っていることを確かめてから使う。
     b. 両どなりのグリフが参照表にあって、符号がちょうど1つ空いているとき、そのあいだの文字。
  4. 元のPDFは書きかえず、対応表だけを追記（増分更新）したコピーを data/fixed/ に出す。

使い方: python3 scripts/fixpdf.py        → data/fixed/r7.pdf と data/fixed/r7-fix.json（直した一覧）
"""
import collections
import json
import os
import re
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "fixed")

SRC = {"r7": "r7jigyouhoukokusho.pdf", "r6": "r6jigyouhoukokusho.pdf"}
# グリフ番号を共有するフォント（同じ TTC に入っている MS 明朝・MS ゴシックの仲間）
FAMILY = {"MS-Mincho", "MS-PMincho", "MS-Gothic", "MS-PGothic"}


def read_objects(data):
    objs = {}
    for m in re.finditer(rb"(\d+) (\d+) obj\b", data):
        st = m.end()
        en = data.find(b"endobj", st)
        objs[int(m.group(1))] = data[st:en]
    return objs


def read_stream(body):
    i = body.find(b"stream")
    if i < 0:
        return None
    j = i + 6
    if body[j:j + 2] == b"\r\n":
        j += 2
    elif body[j:j + 1] == b"\n":
        j += 1
    raw = body[j:body.rfind(b"endstream")]
    if b"FlateDecode" in body[:i]:
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return zlib.decompressobj().decompress(raw)
    return raw


RANGE = re.compile(r"<([0-9A-Fa-f]+)>(\s*)<([0-9A-Fa-f]+)>(\s*)<([0-9A-Fa-f]+)>")


def entries(text):
    out = []
    for blk in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for a, _, b, _, c in RANGE.findall(blk):
            out.append((int(a, 16), int(b, 16), int(c, 16)))
    for blk in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for a, c in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
            out.append((int(a, 16), int(a, 16), int(c, 16)))
    return out


def font_cmaps(objs):
    """{ToUnicode のオブジェクト番号: フォント名}"""
    out = {}
    for body in objs.values():
        head = body.split(b"stream")[0]
        if not re.search(rb"/Type\s*/Font\b", head):
            continue
        bf = re.search(rb"/BaseFont\s*/([^\s/\]>]+)", head)
        tu = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", head)
        if bf and tu:
            out[int(tu.group(1))] = re.sub(r"^[A-Z]{6}\+", "", bf.group(1).decode("latin1"))
    return out


def jisx0213_sorted():
    out = []
    for cp in range(0x3000, 0xA000):
        try:
            chr(cp).encode("euc_jis_2004")
            out.append(cp)
        except UnicodeEncodeError:
            pass
    return out


def main():
    data = {k: open(os.path.join(RAW, v), "rb").read() for k, v in SRC.items()}
    objs = {k: read_objects(v) for k, v in data.items()}

    # 1. 参照表を作る。こわれた範囲（上位バイトをまたぐ範囲）に入る項目は、令和7年度のものは使わない
    ref = collections.defaultdict(collections.Counter)
    bad = {}
    for year in ("r6", "r7"):
        for n, name in font_cmaps(objs[year]).items():
            if name not in FAMILY:
                continue
            text = read_stream(objs[year][n]).decode("latin1")
            ents = entries(text)
            cross = [e for e in ents if (e[0] >> 8) != (e[1] >> 8)]
            if year == "r7" and cross:
                bad[n] = (name, text, cross)
            for a, b, c in ents:
                if (a >> 8) != (b >> 8):
                    continue
                if year == "r7" and any(x[0] <= a <= x[1] for x in cross):
                    continue
                for g in range(a, b + 1):
                    ref[g][c + g - a] += 1
    conflicts = {hex(g): {hex(u): k for u, k in c.items()} for g, c in ref.items() if len(c) > 1}
    if conflicts:
        sys.exit(f"参照表に食いちがいがあります: {conflicts}")
    ref = {g: next(iter(c)) for g, c in ref.items()}

    # 3. 並び順の規則を、範囲ごとに、参照表にある項目すべてで確かめる。
    #    1つでも合わない範囲では規則を使わない（参照表にない項目があれば止まる）
    jis = jisx0213_sorted()
    pos = {cp: i for i, cp in enumerate(jis)}
    rule_ok = {}
    model_checked = 0
    for n, (name, text, cross) in bad.items():
        for g0, g1, u0 in cross:
            key = (g0, g1, u0)
            if key in rule_ok:
                continue
            known = [g for g in range(g0, g1 + 1) if g in ref]
            ok = bool(known) and all(
                pos[u0] + g - g0 < len(jis) and jis[pos[u0] + g - g0] == ref[g] for g in known)
            rule_ok[key] = ok
            if ok:
                model_checked += len(known)

    # 2. こわれた対応表を書きなおす
    report = {"cmaps": [], "pairs": {}, "by_rule": {}, "model_checked": model_checked}
    new_objs = {}
    for n, (name, text, cross) in sorted(bad.items()):
        fixed = []

        def repl(m, cross=cross, fixed=fixed):
            a, b, c = int(m.group(1), 16), int(m.group(3), 16), int(m.group(5), 16)
            hit = [x for x in cross if x[0] <= a <= x[1]]
            if not hit:
                return m.group(0)
            g0, g1, u0 = hit[0]
            if (a, b, c) == (g0, g1, u0):
                # 範囲そのもの。先頭の1文字だけは正しいので、そこだけ残す
                return f"<{a:04x}>{m.group(2)}<{a:04x}>{m.group(4)}<{c:04x}>"
            if a != b:
                sys.exit(f"想定していない範囲です: {m.group(0)}")
            if a in ref:
                true, how = ref[a], "ref"
            elif rule_ok[(g0, g1, u0)]:
                true, how = jis[pos[u0] + a - g0], "rule"
            elif a - 1 in ref and a + 1 in ref and ref[a + 1] - ref[a - 1] == 2:
                # 両どなりのグリフが参照表にあり、符号がちょうど1つ空いている（コ・□・サ → ゴ）
                true, how = ref[a - 1] + 1, "rule"
            else:
                sys.exit(f"直せない項目があります: グリフ {a:04X}（参照表になく、規則も使えない範囲）")
            if true != c:
                fixed.append((a, c, true, how))
            return f"<{a:04x}>{m.group(2)}<{b:04x}>{m.group(4)}<{true:04x}>"

        new_text = re.sub(
            r"beginbfrange(.*?)endbfrange",
            lambda blk: "beginbfrange" + RANGE.sub(repl, blk.group(1)) + "endbfrange",
            text, flags=re.S)
        new_objs[n] = new_text.encode("latin1")
        report["cmaps"].append({"object": n, "font": name, "fixed": len(fixed),
                                "range": [f"{x[0]:04X}-{x[1]:04X}→U+{x[2]:04X}" for x in cross]})
        for g, wrong, true, how in fixed:
            key = f"{chr(wrong)}→{chr(true)}"
            report["pairs"][key] = report["pairs"].get(key, 0) + 1
            if how == "rule":
                report["by_rule"][f"{g:04X}"] = key

    # 4. 追記（増分更新）で書き出す
    src = data["r7"]
    prev = int(re.findall(rb"startxref\s+(\d+)", src)[-1])
    trailer = src[src.rfind(b"trailer"):]
    root = re.search(rb"/Root\s+(\d+\s+\d+\s+R)", trailer).group(1)
    size = int(re.search(rb"/Size\s+(\d+)", trailer).group(1))
    info = re.search(rb"/Info\s+(\d+\s+\d+\s+R)", trailer)
    out = bytearray(src)
    if not out.endswith(b"\n"):
        out += b"\n"
    offsets = {}
    for n, stream in sorted(new_objs.items()):
        offsets[n] = len(out)
        out += b"%d 0 obj\n<< /Length %d >>\nstream\n" % (n, len(stream))
        out += stream + b"\nendstream\nendobj\n"
    xref_at = len(out)
    out += b"xref\n"
    for n in sorted(offsets):
        out += b"%d 1\n" % n
        out += b"%010d %05d n \n" % (offsets[n], 0)
    out += b"trailer\n<< /Size %d /Root %s " % (size, root)
    if info:
        out += b"/Info %s " % info.group(1)
    out += b"/Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (prev, xref_at)

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "r7.pdf"), "wb") as f:
        f.write(out)
    with open(os.path.join(OUT, "r7-fix.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    total = sum(c["fixed"] for c in report["cmaps"])
    print(f"対応表 {len(report['cmaps'])} 個、{total} 項目を直しました（規則で決めた項目 {len(report['by_rule'])}、"
          f"規則の検証 {model_checked} 項目すべて一致）")
    print("直した文字:", " ".join(f"{k}×{v}" for k, v in sorted(report["pairs"].items(), key=lambda kv: -kv[1])))
    if report["by_rule"]:
        print("規則で決めた項目:", report["by_rule"])


if __name__ == "__main__":
    main()
