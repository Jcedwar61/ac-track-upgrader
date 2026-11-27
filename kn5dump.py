"""Read an Assetto Corsa .kn5 model and dump its materials and meshes.

Usage: python kn5dump.py <file.kn5> [--json out.json]

Reads textures (names and sizes only), materials (shader, blend mode,
properties, texture slots) and the node tree (mesh name, material,
vertex count, bounding radius). Texture bytes are skipped, not loaded.
"""
import json
import struct
import sys


class Reader:
    def __init__(self, f):
        self.f = f

    def read(self, n):
        b = self.f.read(n)
        if len(b) != n:
            raise EOFError("unexpected end of file")
        return b

    def i32(self):
        return struct.unpack("<i", self.read(4))[0]

    def u8(self):
        return self.read(1)[0]

    def f32(self):
        return struct.unpack("<f", self.read(4))[0]

    def fs(self, n):
        return struct.unpack("<%df" % n, self.read(4 * n))

    def s(self):
        n = self.i32()
        return self.read(n).decode("utf-8", "replace")

    def skip(self, n):
        self.f.seek(n, 1)


def parse(path):
    with open(path, "rb") as f:
        r = Reader(f)
        if r.read(6) != b"sc6969":
            raise ValueError("not a kn5 file: %s" % path)
        version = r.i32()
        if version > 5:
            r.i32()

        textures = []
        for _ in range(r.i32()):
            r.i32()  # active
            name = r.s()
            size = r.i32()
            offset = f.tell()
            head = r.read(min(size, 128))
            r.skip(size - len(head))
            w = h = None
            alpha = None
            if head[:4] == b"DDS " and len(head) >= 88:
                h, w = struct.unpack("<II", head[12:20])
                pf_flags = struct.unpack("<I", head[80:84])[0]
                fourcc = head[84:88]
                alpha = fourcc in (b"DXT3", b"DXT5") or bool(pf_flags & 0x1)
            elif head[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", head[16:24])
            textures.append({"name": name, "bytes": size, "w": w, "h": h, "alpha": alpha,
                             "offset": offset, "file": path})

        materials = []
        for _ in range(r.i32()):
            m = {"name": r.s(), "shader": r.s()}
            m["blend"] = r.u8()
            m["alphaTested"] = bool(r.u8()) if version > 4 else False
            m["depthMode"] = r.i32() if version > 4 else 0
            props = {}
            for _ in range(r.i32()):
                pname = r.s()
                props[pname] = round(r.f32(), 4)
                r.skip(36)
            m["props"] = props
            samplers = {}
            for _ in range(r.i32()):
                sname = r.s()
                r.i32()  # slot
                samplers[sname] = r.s()
            m["textures"] = samplers
            materials.append(m)

        meshes = []

        def node():
            cls = r.i32()
            name = r.s()
            children = r.i32()
            r.u8()  # active
            if cls == 1:
                r.skip(64)
            elif cls == 2:
                cast, visible, transparent = r.u8(), r.u8(), r.u8()
                vcount = r.i32()
                r.skip(vcount * 44)
                icount = r.i32()
                r.skip(icount * 2)
                mat = r.i32()
                r.i32()  # layer
                r.fs(2)  # lod in/out
                center = r.fs(3)
                radius = r.f32()
                r.u8()  # renderable
                meshes.append({
                    "name": name, "material": mat, "verts": vcount,
                    "tris": icount // 3, "radius": round(radius, 1),
                    "center": [round(c, 1) for c in center],
                    "castShadows": bool(cast), "transparent": bool(transparent),
                })
            elif cls == 3:
                cast, visible, transparent = r.u8(), r.u8(), r.u8()
                for _ in range(r.i32()):
                    r.s()
                    r.skip(64)
                vcount = r.i32()
                r.skip(vcount * 76)
                icount = r.i32()
                r.skip(icount * 2)
                mat = r.i32()
                r.i32()
                r.fs(2)
                meshes.append({"name": name, "material": mat, "verts": vcount,
                               "tris": icount // 3, "radius": 0, "center": [0, 0, 0],
                               "castShadows": bool(cast), "transparent": bool(transparent)})
            else:
                raise ValueError("unknown node class %d in %s" % (cls, path))
            for _ in range(children):
                node()

        try:
            node()
        except EOFError:
            pass

    for m in meshes:
        idx = m["material"]
        m["material"] = materials[idx]["name"] if 0 <= idx < len(materials) else None
    return {"file": path, "version": version, "textures": textures,
            "materials": materials, "meshes": meshes}


def read_texture(tex):
    """Raw bytes of a texture entry returned by parse()."""
    with open(tex["file"], "rb") as f:
        f.seek(tex["offset"])
        return f.read(tex["bytes"])


def _rgb565(c):
    return ((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31


def sample_rgba(data, max_blocks=2500):
    """Decode a sample of pixels (r, g, b, a) from the top mip of a DXT5 or
    32-bit uncompressed DDS. Returns [] for formats it can't read."""
    if data[:4] != b"DDS " or len(data) < 128:
        return []
    h, w = struct.unpack("<II", data[12:20])
    flags, fourcc, bits = struct.unpack("<I4sI", data[80:92])
    px = []
    if fourcc == b"DXT5":
        bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
        total = bw * bh
        step = max(1, total // max_blocks)
        for bi in range(0, total, step):
            o = 128 + bi * 16
            blk = data[o:o + 16]
            if len(blk) < 16:
                break
            a0, a1 = blk[0], blk[1]
            if a0 > a1:
                pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
            else:
                pal = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
            aidx = int.from_bytes(blk[2:8], "little")
            c0, c1 = struct.unpack("<HH", blk[8:12])
            p0, p1 = _rgb565(c0), _rgb565(c1)
            cols = [p0, p1, tuple((2 * x + y) // 3 for x, y in zip(p0, p1)),
                    tuple((x + 2 * y) // 3 for x, y in zip(p0, p1))]
            cidx = struct.unpack("<I", blk[12:16])[0]
            for i in range(16):
                r_, g_, b_ = cols[(cidx >> (2 * i)) & 3]
                px.append((r_, g_, b_, pal[(aidx >> (3 * i)) & 7]))
    elif fourcc == b"\0\0\0\0" and bits == 32 and (flags & 0x1):
        rm, gm, bm, am = struct.unpack("<IIII", data[92:108])
        n = w * h
        step = max(1, n // (max_blocks * 16))

        def ch(v, m):
            if not m:
                return 0
            sh = (m & -m).bit_length() - 1
            return ((v & m) >> sh) * 255 // (m >> sh)
        for i in range(0, n, step):
            o = 128 + i * 4
            if o + 4 > len(data):
                break
            v = struct.unpack("<I", data[o:o + 4])[0]
            px.append((ch(v, rm), ch(v, gm), ch(v, bm), ch(v, am)))
    return px


if __name__ == "__main__":
    data = parse(sys.argv[1])
    if "--json" in sys.argv:
        with open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8") as out:
            json.dump(data, out, indent=1)
    else:
        for m in data["materials"]:
            print("%-40s %-32s blend=%d at=%d %s" % (
                m["name"], m["shader"], m["blend"], m["alphaTested"],
                ",".join("%s=%s" % kv for kv in m["textures"].items())))
        print("%d textures, %d materials, %d meshes" % (
            len(data["textures"]), len(data["materials"]), len(data["meshes"])))
