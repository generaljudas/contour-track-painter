"""Gates Pass R7. Weather-only response on the existing dry material."""

import struct

import numpy as np

# Physical positions, authored UVs and weather-independent parameters stay fixed.
# A response ladder approximates a continuous mask without a different dry shader.
STEPS = 24
LEVELS = [("DesertAsphalt", 0.72, 1.12, 0.94)] + [
    (f"DesertRain{i:02}", 0.72 - 0.60 * i / STEPS, 1.12 + 0.88 * i / STEPS, 0.94 + 0.36 * i / STEPS)
    for i in range(1, STEPS + 1)
]
PARAMS = ("WetSimple_Porosity", "WetSimple_WetnessAffectsRoughness", "WetSimple_AffectsSpecular")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def tune(raw, level):
    """Build one in-memory response from an unmodified R7 template after engine setup."""
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.build.rename import rename_package
    from stagegen.build.zen_write import rewrite_package

    if not 0 <= level < len(LEVELS):
        raise ValueError("Invalid weather level")
    label, *values = LEVELS[level]
    pk = (
        Package(raw)
        if level == 0
        else Package(rename_package(raw, lambda s: s.replace("MI_DesertAsphalt", "MI_" + label)))
    )
    buf = bytearray(pk.export_bytes(pk.exports[0]))
    r = Reader(buf)
    _require(
        r.header_full() == ([10, 13, 20, 21, 23, 29, 30, 36, 39], []),
        "Unexpected material template or readback",
    )
    r.raw(5)
    count_at = r.p
    _require(r.u32() == 12, "Unexpected material template or readback")
    slots = {}
    for _ in range(12):
        begin = r.p
        fields, zero = r.header_full()
        _require(
            0 in fields and sorted(fields + zero) == [0, 1, 2] and r.header() == [0, 1, 2],
            "Unexpected material template or readback",
        )
        name = pk.names[r.u32()]
        _require(
            r.raw(9) == struct.pack("<IBi", 0, 2, -1), "Unexpected material template or readback"
        )
        slots[name] = (begin, r.p)
        if 1 in fields:
            r.raw(4)
        if 2 in fields:
            r.raw(16)
    end = r.p
    for key, value in zip(PARAMS[:2], values[:2], strict=True):
        at = slots[key][1]
        _require(
            struct.unpack_from("<f", buf, at) == (0.5,), "Unexpected material template or readback"
        )
        struct.pack_into("<f", buf, at, value)
    _require(PARAMS[2] not in pk.names, "Unexpected material template or readback")
    # A runtime scalar override is matched by name. Use no editor expression GUID.
    start, at = slots[PARAMS[1]]
    _require(at - start == 17, "Unexpected material template or readback")
    extra = (
        buf[start : start + 4]
        + struct.pack("<IIBif", len(pk.names), 0, 2, -1, values[2])
        + bytes(16)
    )
    struct.pack_into("<I", buf, count_at, 13)
    buf[end:end] = extra
    result = rewrite_package(pk, {0: bytes(buf)}, names=pk.names + [PARAMS[2]])
    out = Package(result)
    _require(out.export_bytes(out.exports[0]) == buf, "Unexpected material template or readback")
    _require(
        out.imported_package_names() == pk.imported_package_names(),
        "Unexpected material template or readback",
    )
    return result


def spill_depth(z):
    """Return retained depth in metres for an elevation grid with open borders."""
    z = np.asarray(z, dtype=float)
    if z.ndim != 2 or min(z.shape) < 2 or not np.isfinite(z).all():
        raise ValueError("Expected a finite elevation grid")
    # Local road shape in metres. Estimate water depth to the lowest spill path
    # using a priority flood along both edges and both open ends.
    import heapq

    n, w = z.shape
    h = z.ravel()
    rim = np.zeros_like(z, bool)
    rim[[0, -1], :] = True
    rim[:, [0, -1]] = True
    seen = rim.ravel().copy()
    queue = [(h[i], int(i)) for i in np.flatnonzero(seen)]
    heapq.heapify(queue)
    depth = np.zeros_like(h)
    while queue:
        height, i = heapq.heappop(queue)
        for j in (i - w, i + w, i - 1, i + 1):
            if j < 0 or j >= h.size or seen[j]:
                continue
            seen[j] = True
            depth[j] = max(0.0, height - h[j])
            heapq.heappush(queue, (max(height, h[j]), j))
    _require(seen.all(), "Invalid contour geometry")
    depth = depth.reshape(n, w)
    return depth


def sites(rows, s, x, plates, holes):
    """Select sites on R7 profiles. Columns 1..19 span the lane. Heights are cm.
    s and x are station and transverse distances in metres. Plates identify
    8 m strips on 32 m sheets. Holes give station, left offset, depth and radius.
    """
    from scipy.ndimage import gaussian_filter1d

    s = np.asarray(s)
    if rows.shape != (len(s), 21) or x.shape != rows.shape or not np.all(np.diff(s) > 0):
        raise ValueError("Expected increasing stations with 21 columns per profile")
    z = rows["position"][:, 1:-1, 2] / 100
    depth = spill_depth(z)
    rng = np.random.default_rng(71236)
    result = [[] for _ in range(6)]
    used = []

    def add(t, u, width, length, kind, d):
        b = int(t // 32)
        sheet = plates[b] // 4
        used.append(t)
        result[sheet].append(
            dict(
                block=b,
                station=float(t),
                type=kind,
                depth_mm=float(d * 1000),
                left_m=float(u),
                u=float(4 + 8 * (plates[b] % 4) + u),
                v=float(t % 32),
                width=width,
                length=length,
                phase=rng.uniform(0, 6.28),
                skew=rng.uniform(-0.14, 0.14),
            )
        )

    for t, u, d, r in holes:
        add(t, u, 0.39, r * 0.98, "damage", d)
    # Rank by spill depth, spread the additional sites along the drive.
    allowed = (
        (abs(x[:, 1:-1]) < 1.55)
        & (abs(s[:, None] % 32 - 16) < 13.5)
        & (s[:, None] > 43)
        & (s[:, None] < s[-1] - 45)
    )
    for i in np.argsort(np.where(allowed, depth, -1).ravel())[::-1]:
        a, k = divmod(int(i), 19)
        t = s[a]
        d = depth[a, k]
        if not allowed[a, k] or d < 0.0001:
            break
        if len(result[plates[int(t // 32)] // 4]) >= 11 or any(abs(t - y) < 58 for y in used):
            continue
        add(t, -x[a, k + 1], rng.uniform(0.37, 0.67), rng.uniform(0.66, 1.34), "spill", d)
    # Where there is no closed basin, model shallow film on local surface sags.
    sag = gaussian_filter1d(z, 5, axis=0) - z
    for i in np.argsort(np.where(allowed, sag, -1).ravel())[::-1]:
        a, k = divmod(int(i), 19)
        t = s[a]
        d = sag[a, k]
        if not allowed[a, k] or d < 0.0001:
            break
        if len(result[plates[int(t // 32)] // 4]) >= 10 or any(abs(t - y) < 52 for y in used):
            continue
        add(t, -x[a, k + 1], rng.uniform(0.34, 0.55), rng.uniform(0.61, 1.04), "sag", d)
        if min(map(len, result)) >= 10:
            break
    return result


def coverage(child, base):
    # Barycentric proof of coplanarity, winding and contained corners.
    a, b, c = base.transpose(1, 0, 2)
    u = b - a
    v = c - a
    n = np.cross(u, v)
    inv = n / np.sum(n * n, axis=1)[:, None]
    d = child - a[:, None]
    y = np.einsum("ijk,ik->ij", d, np.cross(v, inv))
    z = np.einsum("ijk,ik->ij", d, np.cross(inv, u))
    weights = np.stack((1 - y - z, y, z), axis=2)
    rel = (y[:, 1] - y[:, 0]) * (z[:, 2] - z[:, 0]) - (y[:, 2] - y[:, 0]) * (z[:, 1] - z[:, 0])
    _require(weights.min() > -1e-7 and rel.min() > 0, "Invalid contour geometry")
    _require(
        np.max(abs(np.einsum("ijk,ikl->ijl", weights, base) - child)) < 1e-6,
        "Invalid contour geometry",
    )
    return rel, weights


def extend(vv, keys):
    if not keys:
        return vv
    a, b, t = np.array(keys).T
    a = a.astype(int)
    b = b.astype(int)
    out = vv[a].copy()
    for k in ("position", "normal", "tangent", "uv"):
        out[k] += (vv[k][b] - vv[k][a]) * t[:, None]
    return np.concatenate((vv, out))


def refine(vv, tri, block, pools):
    """Return render vertices and (faces, original face IDs) for each response.
    Use the R7 21-column sheet layout with UV0 divided by 32. Block IDs
    distinguish repeated sheets. This operation never changes the contact mesh.
    """
    tri = np.asarray(tri, dtype=np.int64)
    block = np.asarray(block)
    if tri.shape != (len(block), 3) or tri.size and (tri.min() < 0 or tri.max() >= len(vv)):
        raise ValueError("Expected one block per indexed triangle")
    uv = vv["uv"][:, :2] * 32
    chosen = np.zeros(len(tri), bool)
    for p in pools:
        i = np.flatnonzero(block == p["block"])
        dist = np.abs(uv[tri[i]] - [p["u"], p["v"]]).min(axis=1)
        chosen[i] |= (dist[:, 0] < 1.7) & (dist[:, 1] < 2.16)
    # Keep unbroken original joins along the shoulders, terrain and texture borders.
    cols = tri % 21
    chosen &= (cols.min(axis=1) > 0) & (cols.max(axis=1) < 20)
    chosen &= ((cols == 1) | (cols == 19)).sum(axis=1) < 2
    chosen &= ((uv[tri, 1] < 1e-6) | (uv[tri, 1] > 32 - 1e-6)).sum(axis=1) < 2
    # Midpoint refinement. Split the neighbours along matching edges as well.
    original = np.arange(len(tri))
    if not chosen.any():
        return vv, [(tri, original)] + [(tri[:0], original[:0]) for _ in range(STEPS)]
    for _ in range(2):
        edges = tri[chosen][:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        edges.sort(axis=1)
        edgeid = np.unique(edges[:, 0] * len(vv) + edges[:, 1])
        mid = {}
        pending = []
        for k in edgeid:
            a, b = divmod(int(k), len(vv))
            mid[(a, b)] = len(vv) + len(pending)
            pending.append((a, b, 0.5))
        hit = np.zeros(len(vv), bool)
        hit[edges] = True
        near = hit[tri].sum(axis=1) >= 2
        output = []
        ids = []
        for parent in np.flatnonzero(near):
            a, b, c = map(int, tri[parent])
            m = [mid.get((min(i, j), max(i, j))) for i, j in ((a, b), (b, c), (c, a))]
            n = sum(k is not None for k in m)
            if n == 3:
                ab, bc, ca = m
                group = [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
            elif n:
                while m[0] is None or m[-1] is not None:
                    a, b, c = b, c, a
                    m = m[1:] + m[:1]
                ab, bc, _ = m
                group = (
                    [(a, ab, c), (ab, b, c)] if n == 1 else [(a, ab, c), (ab, bc, c), (ab, b, bc)]
                )
            else:
                group = [(a, b, c)]
            output.extend(group)
            ids.extend([parent] * len(group))
        vv = extend(vv, pending)
        tri = np.vstack([tri[~near], output])
        pick = np.r_[np.flatnonzero(~near), ids]
        original = original[pick]
        chosen = chosen[pick]
        block = block[pick]
    uv = vv["uv"][:, :2] * 32
    g = np.full(len(vv), -10.0)
    for p in pools:
        ids = np.unique(tri[chosen & (block == p["block"])])
        u, y = (uv[ids] - [p["u"], p["v"]]).T
        f = p["phase"]
        x = (u + p["skew"] * y) / p["width"]
        y = y / p["length"]
        # Continuous distorted level sets. Keep an interior and a soft draining lip.
        r = np.hypot(
            x + 0.084 * np.sin(4 * y + f) + 0.04 * np.sin(8 * y - f),
            y + 0.085 * np.cos(3 * x - f) + 0.038 * np.sin(7 * x + f),
        )
        raw = (1.09 - r) / 0.56
        g[ids] = np.maximum(g[ids], raw)
    # Avoid coincident threshold/vertex splits. Both sides share the same intersection.
    g = np.clip(g * STEPS, -STEPS, 2 * STEPS)
    half = np.floor(g) + 0.5
    g = np.where(abs(g - half) < 0.04, half + np.where(g >= half, 0.04, -0.04), g)
    level = np.clip(np.floor(g + 0.5), 0, STEPS).astype(int)
    if level[tri[~chosen]].any():
        raise ValueError("Wet contour extends outside the refined patch")
    lo = level[tri].min(axis=1)
    hi = level[tri].max(axis=1)
    cuts = {}
    pending = []
    cells = [[] for j in range(STEPS + 1)]
    parents = [[] for j in cells]

    def intersect(a, b, k):
        if a > b:
            a, b = b, a
        key = a, b, k
        if key not in cuts:
            t = (k + 0.5 - g[a]) / (g[b] - g[a])
            _require(0 < t < 1, "Invalid contour geometry")
            cuts[key] = len(vv) + len(pending)
            pending.append((a, b, t))
        return cuts[key]

    for i in np.flatnonzero(lo != hi):
        a, b, c = map(int, tri[i])
        for j in range(lo[i], hi[i] + 1):
            poly = []
            for m, n in ((a, b), (b, c), (c, a)):
                start, end = level[m], level[n]
                if start == j:
                    poly.append(m)
                for k in (j - 1, j) if start < end else (j, j - 1):
                    if start <= k < end or end <= k < start:
                        poly.append(intersect(m, n, k))
            _require(3 <= len(poly) <= 5, "Invalid contour geometry")
            for k in range(2, len(poly)):
                cells[j].append((poly[0], poly[k - 1], poly[k]))
                parents[j].append(original[i])
    vv = extend(vv, pending)
    bands = []
    for j in range(STEPS + 1):
        inside = (lo == j) & (hi == j)
        extra = np.asarray(cells[j], dtype=tri.dtype).reshape(-1, 3)
        source = np.asarray(parents[j], dtype=original.dtype)
        bands.append((np.vstack((tri[inside], extra)), np.concatenate((original[inside], source))))
    return vv, bands
