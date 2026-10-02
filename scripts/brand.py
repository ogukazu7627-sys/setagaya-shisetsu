#!/usr/bin/env python3
"""OGP画像・favicon・ホーム画面用アイコンを作る。

    python3 scripts/brand.py

もとになる絵は、サイトのロゴ（家のマーク）と、トップの通りの絵（site/art.js）。
PNG は、手元の Google Chrome を画面なしで動かして撮る（Python は標準ライブラリだけ）。
OGP画像の文字は Web フォント（Zen Maru Gothic）を読み込むので、ネットにつながっている必要がある。

出すもの（すべて site/ の下。公開される）:
    favicon.svg  favicon.ico  apple-touch-icon.png  ogp.png
    icons/icon-192.png  icons/icon-512.png  icons/icon-maskable-512.png
"""
import os
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
BRAND = os.path.join(ROOT, "scripts", "brand")
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# サイトの色（site/styles.css の :root と同じ。ライトの色で固定する）
INK, YELLOW, RED, PAPER2, SKY, GROUND = "#1d1b19", "#f6c544", "#e8553e", "#fffdf8", "#cfe6f2", "#e4dcc9"


def mark(scale, cx=50.0, base=None, stroke=2.5):
    """家のマーク（index.html のロゴと同じ形）。100×100 の枠の中に置く。base は家の下端の y。"""
    # もとの形は 44×44 の枠で、家は x 2〜42、y 6〜37
    tx = cx - 22 * scale
    ty = (base - 37 * scale) if base is not None else 50 - 21.5 * scale
    s = f'stroke="{INK}" stroke-width="{stroke}" stroke-linejoin="round" stroke-linecap="round"'
    return (f'<g transform="translate({tx:.3f} {ty:.3f}) scale({scale})">'
            f'<path d="M5 20 22 7l17 13v17H5z" fill="{YELLOW}" {s}/>'
            f'<path d="M2 21 22 6l20 15" fill="none" {s}/>'
            f'<rect x="17" y="25" width="10" height="12" rx="1.5" fill="{PAPER2}" {s}/>'
            f'<circle cx="22" cy="17.5" r="3" fill="{RED}" {s}/></g>')


def icon_svg(kind):
    """kind: tile（角の丸い札。favicon と「any」のアイコン）/ full（ふちまで塗る。iPhone 用）/
    mask（ふちまで塗り、絵をまんなかの円の中におさめる。Android の切りぬき用）"""
    scale, base, rx = {"tile": (1.9, 80.0, 22), "full": (1.8, 79.0, 0), "mask": (1.42, 71.0, 0)}[kind]
    line = f'<path d="M0 {base}h100" stroke="{INK}" stroke-width="{2.5 * scale:.2f}"/>'
    body = (f'<rect width="100" height="100" fill="{SKY}"/>'
            f'<rect y="{base}" width="100" height="{100 - base}" fill="{GROUND}"/>{line}{mark(scale, base=base)}')
    if rx:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
                f'<clipPath id="c"><rect width="100" height="100" rx="{rx}"/></clipPath>'
                f'<g clip-path="url(#c)">{body}</g></svg>\n')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{body}</svg>\n'


def shot(url, out, w, h, transparent=False, wait=False):
    """Chrome を画面なしで動かして、url を w×h の PNG にする。
    Chrome は画像を書いたあとも終わらないことがあるので、ファイルができたのを見てから止める。"""
    if os.path.exists(out):
        os.remove(out)
    with tempfile.TemporaryDirectory() as profile:
        cmd = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               "--no-default-browser-check", "--disable-background-networking", "--disable-component-update",
               "--force-device-scale-factor=1", f"--user-data-dir={profile}", f"--window-size={w},{h}",
               "--allow-file-access-from-files", f"--screenshot={out}"]
        if transparent:
            cmd.append("--default-background-color=00000000")
        if wait:
            cmd.append("--virtual-time-budget=8000")     # Web フォントが届くまで待つ
        cmd.append(url)
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            size, same = -1, 0
            for _ in range(600):                          # 最長60秒
                if proc.poll() is not None:
                    break
                now = os.path.getsize(out) if os.path.exists(out) else -1
                same = same + 1 if now > 0 and now == size else 0
                size = now
                if same >= 5:                             # 0.5秒のあいだ大きさが変わらなければ書き終わり
                    break
                time.sleep(0.1)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
        if not os.path.exists(out) or os.path.getsize(out) == 0:
            sys.exit("Chrome で画像を作れませんでした: " + url)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def ico(pngs, out):
    """PNG をそのまま入れた ICO を作る。"""
    blobs = [open(p, "rb").read() for p in pngs]
    head = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = b""
    for p, b in zip(pngs, blobs):
        w, h = png_size(p)
        entries += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(b), offset)
        offset += len(b)
    with open(out, "wb") as f:
        f.write(head + entries + b"".join(blobs))


def main():
    if not os.path.exists(CHROME):
        sys.exit("Google Chrome が見つかりません。環境変数 CHROME に実行ファイルの場所を入れてください。")
    os.makedirs(os.path.join(SITE, "icons"), exist_ok=True)
    with open(os.path.join(SITE, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(icon_svg("tile"))
    with tempfile.TemporaryDirectory() as tmp:
        def render(kind, size, out, transparent):
            page = os.path.join(tmp, f"{kind}-{size}.html")
            with open(page, "w", encoding="utf-8") as f:
                f.write('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:transparent}'
                        f'svg{{display:block;width:{size}px;height:{size}px}}</style>' + icon_svg(kind))
            shot("file://" + page, out, size, size, transparent=transparent)
            assert png_size(out) == (size, size), (out, png_size(out))

        render("full", 180, os.path.join(SITE, "apple-touch-icon.png"), False)
        render("tile", 192, os.path.join(SITE, "icons", "icon-192.png"), True)
        render("tile", 512, os.path.join(SITE, "icons", "icon-512.png"), True)
        render("mask", 512, os.path.join(SITE, "icons", "icon-maskable-512.png"), False)
        small = []
        for size in (16, 32, 48):
            p = os.path.join(tmp, f"fav-{size}.png")
            render("tile", size, p, True)
            small.append(p)
        ico(small, os.path.join(SITE, "favicon.ico"))
    og = os.path.join(SITE, "ogp.png")
    shot("file://" + os.path.join(BRAND, "og.html"), og, 1200, 630, wait=True)
    assert png_size(og) == (1200, 630), png_size(og)
    for name in ("favicon.svg", "favicon.ico", "apple-touch-icon.png", "ogp.png",
                 "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png"):
        print(f"{os.path.getsize(os.path.join(SITE, name)):>8,}  site/{name}")


if __name__ == "__main__":
    main()
