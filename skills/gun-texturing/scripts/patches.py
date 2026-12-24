"""Connected patches of a mask and a PNG writer, with numpy alone, so nothing has to be installed next to Blender."""
import struct
import zlib

import numpy as np


def patches(mask):
    """4-connected patches: (count including background, label image, rows of x, y, width, height, area)."""
    H, W = mask.shape
    m = np.zeros((H, W+2), np.int8); m[:, 1:-1] = mask
    d = np.diff(m, axis=1); r0, c0 = np.nonzero(d == 1); r1, c1 = np.nonzero(d == -1)      # runs [c0, c1) per row
    n = len(r0); root = np.arange(n)

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]; i = root[i]
        return i
    start = np.searchsorted(r0, np.arange(H+1))
    for r in range(1, H):
        a, b = start[r-1], start[r]; ea, eb = start[r], start[r+1]
        while a < ea and b < eb:
            if c0[a] < c1[b] and c0[b] < c1[a]:
                x, y = find(a), find(b); root[max(x, y)] = min(x, y)
            if c1[a] < c1[b]:
                a += 1
            else:
                b += 1
    top = np.array([find(i) for i in range(n)], int); _, lab = np.unique(top, return_inverse=True); lab = lab+1
    k = int(lab.max()) if n else 0
    img = np.zeros((H, W+1), np.int64); np.add.at(img, (r0, c0), lab); np.add.at(img, (r1, c1), -lab)
    st = np.zeros((k+1, 5), int)
    if n:
        lo, hi, x0, x1, area = np.full(k+1, H), np.zeros(k+1, int), np.full(k+1, W), np.zeros(k+1, int), np.zeros(k+1, int)
        np.minimum.at(lo, lab, r0); np.maximum.at(hi, lab, r0+1); np.minimum.at(x0, lab, c0); np.maximum.at(x1, lab, c1); np.add.at(area, lab, c1-c0)
        st[1:] = np.stack([x0, lo, x1-x0, hi-lo, area], 1)[1:]
    return k+1, np.cumsum(img, 1)[:, :W], st


def write_png(path, rgb):
    """8 bit RGB or RGBA, first row on top."""
    a = np.ascontiguousarray(rgb, np.uint8); h, w, c = a.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), a.reshape(h, -1)], 1).tobytes()
    chunk = lambda t, b: struct.pack('>I', len(b))+t+b+struct.pack('>I', zlib.crc32(t+b))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {3: 2, 4: 6}[c], 0, 0, 0))+chunk(b'IDAT', zlib.compress(raw, 6))+chunk(b'IEND', b''))
