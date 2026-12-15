"""vampwarrior_v10b_glb.py : minimal GLB read / patch / write (numpy only; runs in the venv and in Blender's python).
A Glb keeps the JSON and the binary chunk split into its bufferViews, so a patch can replace one accessor's data (same byte length,
in place) or one image (any length; the buffer is re-packed with 4-byte alignment). Everything not patched stays byte-identical.
Frames: glTF is y-up; Blender (x, y, z) = glTF (x, -z, y)."""
import json, struct, numpy as np

CT = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Glb:
    def __init__(self, path):
        b = open(path, "rb").read()
        assert b[:4] == b"glTF"
        n = struct.unpack("<I", b[12:16])[0]
        self.json = json.loads(b[20:20 + n])
        off = 20 + n
        bl = struct.unpack("<I", b[off:off + 4])[0]
        self.bin = bytearray(b[off + 8:off + 8 + bl])
        self.path = path

    # ---- accessors
    def acc(self, i):
        a = self.json["accessors"][i]; bv = self.json["bufferViews"][a["bufferView"]]
        dt = CT[a["componentType"]]; nc = NC[a["type"]]
        o = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride", 0)
        assert stride in (0, nc * np.dtype(dt).itemsize), "strided accessor not supported"
        arr = np.frombuffer(bytes(self.bin[o:o + a["count"] * nc * np.dtype(dt).itemsize]), dt).reshape(a["count"], nc) if nc > 1 else \
            np.frombuffer(bytes(self.bin[o:o + a["count"] * np.dtype(dt).itemsize]), dt)
        return arr.copy()

    def set_acc(self, i, arr):
        a = self.json["accessors"][i]; bv = self.json["bufferViews"][a["bufferView"]]
        dt = CT[a["componentType"]]; arr = np.ascontiguousarray(arr, dtype=dt)
        o = bv.get("byteOffset", 0) + a.get("byteOffset", 0); raw = arr.tobytes()
        assert len(raw) == a["count"] * NC[a["type"]] * np.dtype(dt).itemsize
        self.bin[o:o + len(raw)] = raw
        if "min" in a:
            a["min"] = [float(x) for x in arr.reshape(a["count"], -1).min(0)]; a["max"] = [float(x) for x in arr.reshape(a["count"], -1).max(0)]

    def mesh_index(self, name):
        for i, m in enumerate(self.json["meshes"]):
            if m.get("name") == name:
                return i
        raise KeyError(name)

    def prim(self, mesh, k=0):
        mi = mesh if isinstance(mesh, int) else self.mesh_index(mesh)
        return self.json["meshes"][mi]["primitives"][k]

    def node_matrix(self, mesh):
        """world matrix of the (single, root) node holding this mesh: only identity is supported (all our files)."""
        mi = mesh if isinstance(mesh, int) else self.mesh_index(mesh)
        for nd in self.json["nodes"]:
            if nd.get("mesh") == mi:
                assert not any(k in nd for k in ("matrix", "translation", "rotation", "scale")), "node transform not supported"
        return np.eye(4)

    # ---- images
    def image_index_of_material(self, mat, slot="baseColorTexture"):
        t = self.json["materials"][mat]["pbrMetallicRoughness"][slot]["index"]
        return self.json["textures"][t]["source"]

    def image_bytes(self, i):
        bv = self.json["bufferViews"][self.json["images"][i]["bufferView"]]
        o = bv.get("byteOffset", 0); return bytes(self.bin[o:o + bv["byteLength"]])

    def set_image_bytes(self, i, data, name=None):
        """replace image i's bytes (any length): the whole buffer is re-packed view by view."""
        target = self.json["images"][i]["bufferView"]
        views = self.json["bufferViews"]; blobs = []
        for k, bv in enumerate(views):
            o = bv.get("byteOffset", 0); blobs.append(data if k == target else bytes(self.bin[o:o + bv["byteLength"]]))
        out = bytearray()
        for k, (bv, bl) in enumerate(zip(views, blobs)):
            while len(out) % 4:
                out += b"\x00"
            bv["byteOffset"] = len(out); bv["byteLength"] = len(bl); out += bl
        while len(out) % 4:
            out += b"\x00"
        self.bin = out; self.json["buffers"][0]["byteLength"] = len(out)
        if name:
            self.json["images"][i]["name"] = name

    def save(self, path):
        js = json.dumps(self.json, separators=(",", ":")).encode()
        while len(js) % 4:
            js += b" "
        b = bytes(self.bin)
        while len(b) % 4:
            b += b"\x00"
        total = 12 + 8 + len(js) + 8 + len(b)
        with open(path, "wb") as f:
            f.write(b"glTF" + struct.pack("<II", 2, total))
            f.write(struct.pack("<I", len(js)) + b"JSON" + js)
            f.write(struct.pack("<I", len(b)) + b"BIN\x00" + b)


def to_blender(P):
    P = np.asarray(P, np.float64); return np.c_[P[:, 0], -P[:, 2], P[:, 1]]


def to_gltf(P):
    P = np.asarray(P, np.float64); return np.c_[P[:, 0], P[:, 2], -P[:, 1]]


def smooth_normals(P, T, weld_tol=1e-6):
    """Blender-style smooth vertex normals (face normals weighted by corner angle) on the position-welded mesh (what v10's join exported:
    bmesh remove_doubles + to_mesh, i.e. no custom normals). P (n, 3) float, T (m, 3) int -> (n, 3)."""
    P = np.asarray(P, np.float64); k = np.round(P / weld_tol).astype(np.int64); _, inv = np.unique(k, axis=0, return_inverse=True); inv = inv.ravel()
    nu = inv.max() + 1; Q = np.zeros((nu, 3)); Q[inv] = P; TT = inv[T]
    a, b, c = Q[TT[:, 0]], Q[TT[:, 1]], Q[TT[:, 2]]
    fn = np.cross(b - a, c - a); ln = np.linalg.norm(fn, axis=1); ok = ln > 1e-30; fn[ok] /= ln[ok, None]; fn[~ok] = 0
    def ang(p, q, r):
        u = q - p; v = r - p; nu_ = np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1)
        return np.arccos(np.clip((u * v).sum(1) / np.maximum(nu_, 1e-30), -1, 1))
    vn = np.zeros((nu, 3))
    for k_, (p, q, r) in enumerate(((a, b, c), (b, c, a), (c, a, b))):
        np.add.at(vn, TT[:, k_], fn * ang(p, q, r)[:, None])
    vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-30)[:, None]
    return vn[inv]
