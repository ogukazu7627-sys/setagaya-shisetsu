"""事業報告書（位置つきの文字）から、施設ごとの報告を切り出して読む。

  index_rows(year)   対象施設一覧（報告書の2〜5ページ）→ 施設ごとの開始ページ・所管課・委員会
  facilities(year)   施設ごとの報告（章に分けた行のならび）

章の見出しは番号ではなく、ことばで見分ける（施設によって番号がちがうため）。
"""
import json
import os
import re

import layout
from layout import nfkc

YEARS = {"r5": 2023, "r6": 2024, "r7": 2025}
WAREKI = {"r5": "令和5年度", "r6": "令和6年度", "r7": "令和7年度"}
PDF_URL = {
    "r5": "https://www.city.setagaya.lg.jp/documents/9241/r5jigyouhoukokusyo.pdf",
    "r6": "https://www.city.setagaya.lg.jp/documents/9241/r6jigyouhoukokusho.pdf",
    "r7": "https://www.city.setagaya.lg.jp/documents/9241/r7jigyouhoukokusho.pdf",
}

# 章の見分け方（上から順に試す）
SECTION_KEYS = [
    ("eval", re.compile(r"事業実績の評価\(?(施設)?(管理)?所管課")),
    ("self", re.compile(r"事業実績の評価と改善")),
    ("plan", re.compile(r"事業計画書?で提案した事業等の実施状")),
    ("money", re.compile(r"指定管理に関する業務の収支")),
    ("usage", re.compile(r"業務実績|^[0-9]+[\.．]利用状況|指定管理業務の実施状況$")),
    ("overview", re.compile(r"指定管理施設の概要|指定管理業務の実施状況に関する事項")),
]
HEAD = re.compile(r"^([1-9])[\.．]?(.+)$")

# 対象施設一覧の誤記。{(年度, 一覧に書かれたページ, 直前の行のページ): 実際の開始ページ}
INDEX_FIX = {
    ("r6", 208, 298): 308,   # 松原けやき寮。一覧は「208」だが、報告は308ページから始まる
}


def raw_pages(year):
    out = {}
    with open(os.path.join(layout.CHARS, year + ".jsonl"), encoding="utf-8") as f:
        for raw in f:
            page = json.loads(raw)
            out[page["p"]] = page
    return out


def printed_numbers(pages):
    """{PDFのページ番号: 紙面の下に刷られたページ番号}"""
    out = {}
    for n, pg in pages.items():
        for l in reversed(pg["lines"]):
            if l.y < pg["h"] - 45:
                break
            t = nfkc(l.joined)
            if re.fullmatch(r"\d{1,3}", t):
                out[n] = int(t)
                break
    return out


def index_rows(year, pages=None, raw=None):
    """対象施設一覧を読む。[{printed, dept, committee}]（紙面のページ番号の順）"""
    pages = pages or layout.load(year)
    rows = []
    committee = None
    dept_carry = None
    for n in range(2, 9):
        pg = pages.get(n)
        if not pg:
            break
        texts = [nfkc(l.joined) for l in pg["lines"]]
        if n > 2 and not any("所管課" in t or re.match(r"^\d{1,3}", t) for t in texts[:6]) \
                and not any("常任委員会所管分" in t for t in texts):
            break
        if any("事業報告" in t and "１．" in "".join(texts[:4]) for t in texts[:2]):
            break
        events = []  # (y, kind, value)
        dept_lines = []
        for l in pg["lines"]:
            t = nfkc(l.joined)
            if "常任委員会所管分" in t:
                events.append((l.y, "committee", t.replace("■", "").replace("所管分", "")))
                continue
            if t.startswith("ページ") or "対象施設一覧" in t:
                continue
            for s in l.segs:
                st = nfkc(s.t)
                if s.x0 < 100 and re.fullmatch(r"\d{1,3}", st):
                    events.append((l.y, "row", int(st)))
                elif s.x0 >= 452:
                    dept_lines.append((l.y, st))
        # 所管課のかたまり（「…課」または「中央図書館」で終わる）
        blocks = []
        cur = None
        for y, t in dept_lines:
            if cur is None:
                cur = [y, t]
            else:
                cur[1] += t
            if t.endswith("課") or t.endswith("図書館"):
                blocks.append((cur[0], cur[1]))
                cur = None
        if cur:
            blocks.append((cur[0], cur[1]))
        for y, t in blocks:
            events.append((y - 7, "dept", t))
        events.sort(key=lambda e: e[0])
        for y, kind, v in events:
            if kind == "committee":
                committee = v
            elif kind == "dept":
                dept_carry = v
            else:
                prev = rows[-1]["printed"] if rows else 0
                fixed = INDEX_FIX.get((year, v, prev))
                rows.append({"printed": fixed or v, "dept": dept_carry, "committee": committee,
                             "index_page": n, "index_typo": v if fixed else None})
    for a, b in zip(rows, rows[1:]):
        if b["printed"] <= a["printed"]:
            raise SystemExit(f"{year}: 対象施設一覧のページ番号が順番どおりではありません（{a['printed']} → {b['printed']}）")
    return rows


def split_dept(dept):
    """「世田谷総合支所地域振興課」→（部, 課）"""
    if not dept:
        return None, None
    m = re.match(r"^(.+?(?:総合支所|部))(.+)$", dept)
    if m:
        return m.group(1), m.group(2)
    return dept, ""


class Facility:
    def __init__(self, year, row, page_nums, pages):
        self.year = year
        self.printed = row["printed"]
        self.dept = row["dept"]
        self.committee = row["committee"]
        # 施設の報告のうしろに、所管ごとの「苦情・事故一覧」が付いていることがある。施設の文章とは分ける
        self.group_pages = []
        for k, n in enumerate(page_nums[1:], 1):
            top = "".join(nfkc(l.joined) for l in pages[n]["lines"][:3])
            if re.search(r"苦情・事故(報告)?一覧", top):
                self.group_pages = page_nums[k:]
                page_nums = page_nums[:k]
                break
        self.page_nums = page_nums
        self.lines = []
        for n in page_nums:
            pg = pages[n]
            for l in pg["lines"]:
                if l.y >= pg["h"] - 45 and re.fullmatch(r"\d{1,3}", nfkc(l.joined)):
                    continue
                self.lines.append(l)
        self.title = nfkc(self.lines[0].joined) if self.lines else ""
        self._split()

    def _split(self):
        self.sections = {}
        self.order = []
        cur = "head"
        self.sections[cur] = []
        for l in self.lines:
            t = nfkc(l.joined)
            m = HEAD.match(t)
            key = None
            if m and len(t) <= 60 and l.x0 < 110:
                for k, rx in SECTION_KEYS:
                    if rx.search(t):
                        key = k
                        break
            if key:
                if key == "usage" and cur == "usage":
                    # 「2.業務実績」と「3.利用状況」に分かれている報告は、1つの章として扱う
                    self.sections[cur].append(l)
                    continue
                if key in self.sections:
                    # 同じ章の見出しが2回出るのは想定外。行として残す
                    self.sections[cur].append(l)
                    continue
                cur = key
                self.sections[cur] = [l]
                self.order.append(key)
            else:
                self.sections[cur].append(l)


def facilities(year):
    pages = layout.load(year)
    printed = printed_numbers(pages)
    by_printed = {}
    for n, p in sorted(printed.items()):
        if n >= 6:
            by_printed.setdefault(p, n)
    rows = index_rows(year, pages)
    out = []
    for i, row in enumerate(rows):
        start = row["printed"]
        end = rows[i + 1]["printed"] if i + 1 < len(rows) else 10 ** 6
        nums = sorted(n for n, p in printed.items() if n >= 6 and start <= p < end)
        if not nums:
            raise SystemExit(f"{year}: 紙面 {start} ページが見つかりません")
        out.append(Facility(year, row, nums, pages))
    return out, pages


if __name__ == "__main__":
    import sys
    for year in sys.argv[1:] or ["r7", "r6", "r5"]:
        facs, pages = facilities(year)
        print(f"== {year}: {len(facs)} 件")
        for f in facs:
            print(f"{f.printed:4d} p{f.page_nums[0]}-{f.page_nums[-1]} {' '.join(k[:2] for k in f.order):18s} [{f.dept}] {f.title[:30]}")
