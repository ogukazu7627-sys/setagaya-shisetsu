// PDF の文字と、表の罫線を、位置つきで取り出す（macOS の PDFKit を使う。追加の道具は要らない）
// 使い方: pdfchars <入力.pdf> <出力.jsonl>
//   1行 = 1ページ。{"p":ページ番号, "w":幅, "h":高さ, "c":[[文字, 左, 上, 右, 下], ...],
//                   "hl":[[上下の位置, 左, 右], ...], "vl":[[左右の位置, 上, 下], ...]}
//   座標はページの左上が原点（下向きが正）、単位はポイント。
//   罫線（hl・vl）は、ページを4倍の大きさで描いた画像から、まわりより暗い細長い線を探したもの。
// ページを画像にする: pdfchars --png <入力.pdf> <ページ番号> <出力.png> [倍率]
import Foundation
import PDFKit
import AppKit

let args = CommandLine.arguments

func fail(_ s: String) -> Never {
    FileHandle.standardError.write((s + "\n").data(using: .utf8)!)
    exit(1)
}

if args.count >= 5, args[1] == "--png" {
    guard let doc = PDFDocument(url: URL(fileURLWithPath: args[2])),
          let n = Int(args[3]), let page = doc.page(at: n - 1) else { fail("cannot open") }
    let scale = args.count >= 6 ? (Double(args[5]) ?? 2.0) : 2.0
    let box = page.bounds(for: .mediaBox)
    let size = NSSize(width: box.width * scale, height: box.height * scale)
    let img = page.thumbnail(of: size, for: .mediaBox)
    guard let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
          let png = rep.representation(using: .png, properties: [:]) else { fail("cannot render") }
    try! png.write(to: URL(fileURLWithPath: args[4]))
    exit(0)
}

// ページを描いて、罫線（長くて細い暗い線）を探す
func rules(_ page: PDFPage) -> ([[Double]], [[Double]]) {
    let box = page.bounds(for: .mediaBox)
    // 4倍で描く。細い線（0.5ポイントほど）でも、まっ黒な画素の列が1本はできる。
    // 2倍だと線が2画素にまたがって薄くなり、見出し行の灰色の網かけ（濃さ127）と区別できない
    let scale: CGFloat = 4
    let w = Int((box.width * scale).rounded()), h = Int((box.height * scale).rounded())
    guard w > 0, h > 0, let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                                            space: CGColorSpaceCreateDeviceGray(),
                                            bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return ([], []) }
    ctx.setFillColor(gray: 1, alpha: 1)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    ctx.scaleBy(x: scale, y: scale)
    ctx.translateBy(x: -box.minX, y: -box.minY)
    page.draw(with: .mediaBox, to: ctx)
    guard let raw = ctx.data else { return ([], []) }
    let px = raw.bindMemory(to: UInt8.self, capacity: w * h)
    // 罫線は「まわりより暗い、細い線」として探す。報告によって線の濃さがちがい（黒〜薄い灰色）、
    // 見出し行には灰色の網かけがあるので、濃さそのものでは決めない。
    // 横線の画素 = 2ポイント上と2ポイント下の、どちらよりも 35 以上暗い。縦線も同じ（左右とくらべる）。
    let d = 8, contrast = 35
    let minH = 60, minV = 50, maxThick = 16
    @inline(__always) func v(_ x: Int, _ y: Int) -> Int {
        if x < 0 || y < 0 || x >= w || y >= h { return 255 }
        return Int(px[y * w + x])
    }
    @inline(__always) func isH(_ x: Int, _ y: Int) -> Bool {
        let c = Int(px[y * w + x])
        return c <= 215 && v(x, y - d) - c >= contrast && v(x, y + d) - c >= contrast
    }
    @inline(__always) func isV(_ x: Int, _ y: Int) -> Bool {
        let c = Int(px[y * w + x])
        return c <= 215 && v(x - d, y) - c >= contrast && v(x + d, y) - c >= contrast
    }
    func pt(_ v: Int) -> Double { (Double(v) / Double(scale) * 10).rounded() / 10 }

    // 横の線。となりあう行の、ほぼ同じ範囲の線は1本にまとめる
    struct Run { var a: Int; var b: Int; var first: Int; var last: Int }
    var open: [Run] = [], done: [Run] = []
    for y in 0..<h {
        var runs: [(Int, Int)] = []
        var x = 0
        while x < w {
            if isH(x, y) {
                let s0 = x
                while x < w && isH(x, y) { x += 1 }
                if x - s0 >= minH { runs.append((s0, x - 1)) }
            } else { x += 1 }
        }
        var next: [Run] = []
        var used = [Bool](repeating: false, count: runs.count)
        for var r in open {
            var hit = false
            for (i, q) in runs.enumerated() where !used[i] {
                let ov = min(r.b, q.1) - max(r.a, q.0)
                if ov >= 0 && Double(ov) >= 0.7 * Double(min(r.b - r.a, q.1 - q.0)) {
                    r.a = min(r.a, q.0); r.b = max(r.b, q.1); r.last = y
                    used[i] = true; hit = true
                    break
                }
            }
            if hit { next.append(r) } else { done.append(r) }
        }
        for (i, q) in runs.enumerated() where !used[i] { next.append(Run(a: q.0, b: q.1, first: y, last: y)) }
        open = next
    }
    done.append(contentsOf: open)
    var hl: [[Double]] = []
    for r in done where r.last - r.first + 1 <= maxThick {
        hl.append([pt((r.first + r.last + 1) / 2), pt(r.a), pt(r.b + 1)])
    }

    // 縦の線
    open = []; done = []
    for x in 0..<w {
        var runs: [(Int, Int)] = []
        var y = 0
        while y < h {
            if isV(x, y) {
                let s0 = y
                while y < h && isV(x, y) { y += 1 }
                if y - s0 >= minV { runs.append((s0, y - 1)) }
            } else { y += 1 }
        }
        var next: [Run] = []
        var used = [Bool](repeating: false, count: runs.count)
        for var r in open {
            var hit = false
            for (i, q) in runs.enumerated() where !used[i] {
                let ov = min(r.b, q.1) - max(r.a, q.0)
                if ov >= 0 && Double(ov) >= 0.7 * Double(min(r.b - r.a, q.1 - q.0)) {
                    r.a = min(r.a, q.0); r.b = max(r.b, q.1); r.last = x
                    used[i] = true; hit = true
                    break
                }
            }
            if hit { next.append(r) } else { done.append(r) }
        }
        for (i, q) in runs.enumerated() where !used[i] { next.append(Run(a: q.0, b: q.1, first: x, last: x)) }
        open = next
    }
    done.append(contentsOf: open)
    var vl: [[Double]] = []
    for r in done where r.last - r.first + 1 <= maxThick {
        vl.append([pt((r.first + r.last + 1) / 2), pt(r.a), pt(r.b + 1)])
    }
    return (hl, vl)
}

guard args.count >= 3, let doc = PDFDocument(url: URL(fileURLWithPath: args[1])) else {
    fail("usage: pdfchars <pdf> <out.jsonl>  |  pdfchars --png <pdf> <page> <out.png> [scale]")
}
FileManager.default.createFile(atPath: args[2], contents: nil)
let fh = FileHandle(forWritingAtPath: args[2])!
func r1(_ v: CGFloat) -> Double { (Double(v) * 10).rounded() / 10 }

for i in 0..<doc.pageCount {
    guard let page = doc.page(at: i) else { continue }
    let box = page.bounds(for: .mediaBox)
    let text = page.string ?? ""
    var chars: [[Any]] = []
    // 文字の位置は「その1文字を選択したときの枠」で取る。行のなかで上下がそろうので、行を組み立てやすい。
    // characterBounds(at:) は、改行の数だけ番号がずれる（改行を数えない）ので、選択が取れないときだけ
    // 改行の数を引いた番号で使う。
    let ns = text as NSString
    var k = 0
    var newlines = 0
    while k < ns.length {
        let range = ns.rangeOfComposedCharacterSequence(at: k)
        let ch = ns.substring(with: range)
        if ch == "\n" || ch == "\r" {
            newlines += 1
        } else {
            var b = page.selection(for: range)?.bounds(for: page) ?? .zero
            if b.width <= 0 && b.height <= 0 {
                b = page.characterBounds(at: k - newlines)
            }
            if b.width > 0 || b.height > 0 {
                chars.append([ch, r1(b.minX - box.minX), r1(box.maxY - b.maxY),
                              r1(b.maxX - box.minX), r1(box.maxY - b.minY)])
            }
        }
        k = range.location + range.length
    }
    let (hl, vl) = rules(page)
    let obj: [String: Any] = ["p": i + 1, "w": r1(box.width), "h": r1(box.height), "c": chars, "hl": hl, "vl": vl]
    let data = try! JSONSerialization.data(withJSONObject: obj, options: [])
    fh.write(data)
    fh.write("\n".data(using: .utf8)!)
}
fh.closeFile()
print("pages=\(doc.pageCount)")
