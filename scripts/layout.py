"""位置つきの文字（data/chars/<年度>.jsonl）を、行と「かたまり」に組み立てる。

PDF の表は、文字を取り出した順番では行と列が崩れる。そこで文字の位置から
  行   = 上下の位置がほぼ同じ文字の集まり
  かたまり = 行のなかで、すきまなく続く文字の集まり（表の1マスにあたることが多い）
を作り直す。標準ライブラリだけで動く。
"""
import json
import os
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHARS = os.path.join(ROOT, "data", "chars")


class Seg:
    __slots__ = ("x0", "x1", "y0", "y1", "t")

    def __init__(self, x0, x1, y0, y1, t):
        self.x0, self.x1, self.y0, self.y1, self.t = x0, x1, y0, y1, t

    def __repr__(self):
        return f"<{self.x0:.0f}-{self.x1:.0f} {self.t}>"


class Line:
    __slots__ = ("y", "y0", "y1", "segs", "page")

    def __init__(self, y, y0, y1, segs, page):
        self.y, self.y0, self.y1, self.segs, self.page = y, y0, y1, segs, page

    @property
    def text(self):
        return " ".join(s.t for s in self.segs)

    @property
    def joined(self):
        return "".join(s.t for s in self.segs)

    @property
    def x0(self):
        return self.segs[0].x0

    @property
    def x1(self):
        return self.segs[-1].x1

    def __repr__(self):
        return f"[p{self.page} y{self.y:.0f}] " + " | ".join(f"{s.x0:.0f}:{s.t}" for s in self.segs)


def nfkc(s):
    """全角の英数字・記号を半角にそろえる（比較や数値化のため）。"""
    return unicodedata.normalize("NFKC", s)


def build_lines(page, gap=0.5):
    """1ページぶんの文字から行を作る。gap は「かたまり」を分けるすきま（文字の高さに対する比）。"""
    chars = []
    for c, x0, y0, x1, y1 in page["c"]:
        if c.strip() == "":
            continue
        chars.append((c, x0, y0, x1, y1))
    if not chars:
        return []
    # 上下の中心でならべ、近いものを同じ行にする
    chars.sort(key=lambda r: ((r[2] + r[4]) / 2, r[1]))
    rows = []
    for ch in chars:
        yc = (ch[2] + ch[4]) / 2
        h = ch[4] - ch[2]
        placed = False
        for row in reversed(rows[-6:]):
            if abs(row["yc"] - yc) <= 2.0:
                row["chars"].append(ch)
                n = len(row["chars"])
                row["yc"] += (yc - row["yc"]) / n
                row["h"] = max(row["h"], h)
                placed = True
                break
        if not placed:
            rows.append({"yc": yc, "h": h, "chars": [ch]})
    lines = []
    for row in rows:
        cs = sorted(row["chars"], key=lambda r: r[1])
        # かたまりを分けるすきま。全角1文字の幅の半分ほど（文字の枠の高さは行の高さなので使わない）
        wide = sorted(x1 - x0 for c, x0, y0, x1, y1 in cs if ord(c[0]) >= 0x2E80)
        em = wide[len(wide) // 2] if wide else (cs[0][4] - cs[0][2]) * 0.62
        limit = max(3.0, em * gap)
        segs = []
        cur = None
        for c, x0, y0, x1, y1 in cs:
            if cur is not None and x0 - cur.x1 <= limit:
                cur.t += c
                cur.x1 = max(cur.x1, x1)
                cur.y0 = min(cur.y0, y0)
                cur.y1 = max(cur.y1, y1)
            else:
                cur = Seg(x0, x1, y0, y1, c)
                segs.append(cur)
        y0 = min(s.y0 for s in segs)
        y1 = max(s.y1 for s in segs)
        lines.append(Line(row["yc"], y0, y1, segs, page["p"]))
    lines.sort(key=lambda l: l.y)
    return lines


def load(year):
    """年度（'r7' など）の全ページを読む。{ページ番号: {"w","h","lines"}}"""
    out = {}
    with open(os.path.join(CHARS, year + ".jsonl"), encoding="utf-8") as f:
        for raw in f:
            page = json.loads(raw)
            out[page["p"]] = {"w": page["w"], "h": page["h"], "lines": build_lines(page), "p": page["p"],
                              "chars": page["c"], "hl": page.get("hl", []), "vl": page.get("vl", [])}
    return out


# ---------------------------------------------------------------- 罫線から表を組み立てる

def _cluster(values, tol=2.0):
    """近い値をまとめて、代表の値（平均）の一覧にする。"""
    out = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= tol:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def tables(pg):
    """1ページぶんの罫線から、表（マスの一覧）を作る。結果はページに覚えておく。

    表 = {"bbox": (x0, y0, x1, y1), "xs": 列の境界, "ys": 行の境界, "cells": [マス]}
    マス = {"r0","r1","c0","c1": 行と列の範囲（結合されたマスは複数の行・列にまたがる）, "lines": [文字の行]}
    """
    if "tables" in pg:
        return pg["tables"]
    H = [(y, a, b) for y, a, b in pg["hl"] if b - a >= 12]
    V = [(x, a, b) for x, a, b in pg["vl"] if b - a >= 10]
    # つながっている線どうしをまとめる
    nodes = [("h",) + h for h in H] + [("v",) + v for v in V]
    parent = list(range(len(nodes)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, h in enumerate(H):
        for j, v in enumerate(V):
            if h[1] - 2.5 <= v[0] <= h[2] + 2.5 and v[1] - 2.5 <= h[0] <= v[2] + 2.5:
                a, b = find(i), find(len(H) + j)
                if a != b:
                    parent[a] = b
    groups = {}
    for i in range(len(nodes)):
        groups.setdefault(find(i), []).append(nodes[i])
    out = []
    for g in groups.values():
        hs = [n[1:] for n in g if n[0] == "h"]
        vs = [n[1:] for n in g if n[0] == "v"]
        if len(hs) < 2 or len(vs) < 2:
            continue
        ys = _cluster([h[0] for h in hs])
        xs = _cluster([v[0] for v in vs])
        if len(ys) < 2 or len(xs) < 2:
            continue
        nr, nc = len(ys) - 1, len(xs) - 1

        def has_v(x, ya, yb):      # 縦の線 x が、ya〜yb の中ほどを通っているか
            mid = (ya + yb) / 2
            return any(abs(v[0] - x) <= 2.5 and v[1] - 1.5 <= mid <= v[2] + 1.5 for v in vs)

        def has_h(y, xa, xb):
            mid = (xa + xb) / 2
            return any(abs(h[0] - y) <= 2.5 and h[1] - 1.5 <= mid <= h[2] + 1.5 for h in hs)

        par = {(r, c): (r, c) for r in range(nr) for c in range(nc)}

        def f2(k):
            while par[k] != k:
                par[k] = par[par[k]]
                k = par[k]
            return k

        for r in range(nr):
            for c in range(nc):
                if c + 1 < nc and not has_v(xs[c + 1], ys[r], ys[r + 1]):
                    par[f2((r, c))] = f2((r, c + 1))
                if r + 1 < nr and not has_h(ys[r + 1], xs[c], xs[c + 1]):
                    par[f2((r, c))] = f2((r + 1, c))
        cells = {}
        for k in par:
            root = f2(k)
            cell = cells.setdefault(root, {"r0": k[0], "r1": k[0], "c0": k[1], "c1": k[1], "chars": []})
            cell["r0"], cell["r1"] = min(cell["r0"], k[0]), max(cell["r1"], k[0])
            cell["c0"], cell["c1"] = min(cell["c0"], k[1]), max(cell["c1"], k[1])
        index = {k: f2(k) for k in par}
        bbox = (xs[0], ys[0], xs[-1], ys[-1])
        out.append({"bbox": bbox, "xs": xs, "ys": ys, "cells": cells, "index": index, "page": pg["p"]})
    # 文字をマスに入れる
    for c, x0, y0, x1, y1 in pg["chars"]:
        if not c.strip():
            continue
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for t in out:
            bx0, by0, bx1, by1 = t["bbox"]
            if not (bx0 - 1 <= cx <= bx1 + 1 and by0 - 1 <= cy <= by1 + 1):
                continue
            r = max(0, min(len(t["ys"]) - 2, sum(1 for y in t["ys"][1:-1] if cy > y)))
            col = max(0, min(len(t["xs"]) - 2, sum(1 for x in t["xs"][1:-1] if cx > x)))
            t["cells"][t["index"][(r, col)]]["chars"].append((c, x0, y0, x1, y1))
            break
    for t in out:
        for cell in t["cells"].values():
            cell["lines"] = build_lines({"c": cell.pop("chars"), "p": pg["p"]})
        t["cells"] = sorted(t["cells"].values(), key=lambda q: (q["r0"], q["c0"]))
        del t["index"]
    out.sort(key=lambda t: t["bbox"][1])
    pg["tables"] = out
    return out


if __name__ == "__main__":
    import sys
    year = sys.argv[1]
    pages = load(year)
    for p in sys.argv[2:]:
        a, _, b = p.partition("-")
        for n in range(int(a), int(b or a) + 1):
            print(f"=========== {year} p{n}  ({pages[n]['w']}x{pages[n]['h']})")
            for l in pages[n]["lines"]:
                print(f"{l.y:6.1f} " + " | ".join(f"{s.x0:.0f}:{s.t}" for s in l.segs))
            for t in tables(pages[n]):
                print("  表", [round(v) for v in t["bbox"]], f"{len(t['ys']) - 1}行×{len(t['xs']) - 1}列")
                for cell in t["cells"]:
                    print(f"    r{cell['r0']}-{cell['r1']} c{cell['c0']}-{cell['c1']}: " + " / ".join(l.joined for l in cell["lines"])[:70])
