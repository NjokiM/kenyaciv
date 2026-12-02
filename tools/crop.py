#!/usr/bin/env python3
"""Crop a PNG (stdlib only) so a screenshot region can be inspected on its own.

usage: python3 tools/crop.py IN.png OUT.png X Y W H
"""
import struct
import sys
import zlib


def load(path):
    raw = open(path, "rb").read()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    i, idat, w, h, ct = 8, b"", 0, 0, 2
    while i < len(raw):
        (ln,) = struct.unpack(">I", raw[i:i + 4])
        typ = raw[i + 4:i + 8]
        data = raw[i + 8:i + 8 + ln]
        i += 12 + ln
        if typ == b"IHDR":
            w, h, _bd, ct, _c, _f, _il = struct.unpack(">IIBBBBB", data)
        elif typ == b"IDAT":
            idat += data
        elif typ == b"IEND":
            break
    assert ct in (2, 6), f"only truecolour PNGs, got colour type {ct}"
    bpp = 3 if ct == 2 else 4
    d = zlib.decompress(idat)
    stride = w * bpp
    out, prev, pos = bytearray(), bytearray(stride), 0
    for _y in range(h):
        f = d[pos]
        pos += 1
        line = bytearray(d[pos:pos + stride])
        pos += stride
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        out += line
        prev = line
    return w, h, bpp, stride, out


def save(path, w, h, bpp, rows):
    ct = 2 if bpp == 3 else 6
    raw = b"".join(b"\x00" + bytes(r) for r in rows)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ct, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    open(path, "wb").write(png)


def main():
    src, dst, x, y, w, h = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:7])
    W, H, bpp, stride, px = load(src)
    x, y = max(0, x), max(0, y)
    w, h = min(w, W - x), min(h, H - y)
    rows = []
    for yy in range(y, y + h):
        o = yy * stride + x * bpp
        rows.append(px[o:o + w * bpp])
    save(dst, w, h, bpp, rows)
    print(f"{dst} {w}x{h}")


if __name__ == "__main__":
    main()
