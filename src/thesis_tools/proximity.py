"""Deterministic data-aware palette allocation for y(x) curves.

Color distances use CIEDE2000 (Sharma, Wu & Dalal, 2005) and the minimum
over normal vision and full protan/deutan/tritan simulations (Machado,
Oliveira & Fernandes, 2009). Simulation matrices act on linear sRGB.
No scientific arrays are modified.
"""
import numpy as np

# Published severity-1.0 matrices:
# https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html
_CVD = (
    np.eye(3),
    np.array([[.152286, 1.052583, -.204868],
              [.114503, .786281, .099216],
              [-.003882, -.048116, 1.051998]]),
    np.array([[.367322, .860646, -.227968],
              [.280085, .672501, .047413],
              [-.011820, .042940, .968881]]),
    np.array([[1.255528, -.076749, -.178779],
              [-.078411, .930809, .147602],
              [.004733, .691367, .303900]]),
)
_XYZ = np.array([[.4124564, .3575761, .1804375],
                 [.2126729, .7151522, .0721750],
                 [.0193339, .1191920, .9503041]])


def _lab(linear):
    xyz = linear @ _XYZ.T / [.95047, 1., 1.08883]
    d = 6 / 29
    f = np.where(xyz > d**3, np.cbrt(xyz), xyz / (3*d*d) + 4/29)
    return np.stack((116*f[..., 1]-16, 500*(f[..., 0]-f[..., 1]),
                     200*(f[..., 1]-f[..., 2])), axis=-1)


def delta_e(lab1, lab2):
    """Broadcasting CIEDE2000, unit parametric factors."""
    l1, a1, b1 = np.moveaxis(np.asarray(lab1, dtype=float), -1, 0)
    l2, a2, b2 = np.moveaxis(np.asarray(lab2, dtype=float), -1, 0)
    c = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = .5 * (1 - np.sqrt(c**7 / (c**7 + 25**7)))
    a1, a2 = (1+g)*a1, (1+g)*a2
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1 = np.degrees(np.arctan2(b1, a1)) % 360
    h2 = np.degrees(np.arctan2(b2, a2)) % 360
    dh = h2 - h1
    zero = (c1*c2 == 0)
    dh = np.where(zero, 0, np.where(dh > 180, dh-360,
                                   np.where(dh < -180, dh+360, dh)))
    dl, dc = l2-l1, c2-c1
    dH = 2*np.sqrt(c1*c2)*np.sin(np.radians(dh/2))
    L, C = (l1+l2)/2, (c1+c2)/2
    hsum = h1+h2
    H = np.where(zero, hsum, np.where(np.abs(h1-h2) <= 180, hsum/2,
                 np.where(hsum < 360, (hsum+360)/2, (hsum-360)/2)))
    cos = lambda x: np.cos(np.radians(x))
    T = 1-.17*cos(H-30)+.24*cos(2*H)+.32*cos(3*H+6)-.20*cos(4*H-63)
    Sl = 1+.015*(L-50)**2/np.sqrt(20+(L-50)**2)
    Sc, Sh = 1+.045*C, 1+.015*C*T
    Rt = -2*np.sqrt(C**7/(C**7+25**7))*np.sin(np.radians(60*np.exp(-((H-275)/25)**2)))
    return np.sqrt(np.maximum(0, (dl/Sl)**2+(dc/Sc)**2+(dH/Sh)**2+Rt*(dc/Sc)*(dH/Sh)))


def color_distances(colors):
    """Worst-case perceptual separation over four vision models.

    Use opaque RGB swatches; artist opacity, thickness and background are
    not modeled. A simulated gamut is clipped to displayable linear sRGB.
    """
    rgb = np.asarray(colors, dtype=float)[:, :3]
    linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
    distances = []
    for matrix in _CVD:
        lab = _lab(np.clip(linear @ matrix.T, 0, 1))
        distances.append(delta_e(lab[:, None, :], lab[None, :, :]))
    result = np.min(distances, axis=0)
    np.fill_diagonal(result, 0)
    return result


def _curve(data, xscale, yscale):
    x, y = (np.asarray(data[k], dtype=float) for k in ("x", "y"))
    valid = np.ones(len(x), dtype=bool)
    if xscale == "log":
        valid &= x > 0
    if yscale == "log":
        valid &= y > 0
    x, y = x[valid], y[valid]
    if xscale == "log":
        x = np.log10(x)
    if yscale == "log":
        y = np.log10(y)
    # Represent repeated x values by their mean y for the proximity metric
    # only; preserve original order and all samples in the actual plot.
    ux, inverse, counts = np.unique(x, return_inverse=True, return_counts=True)
    return ux, np.bincount(inverse, weights=y)/counts


def _limits(curves, axis, scale, axes):
    values = [c[axis] for c in curves if len(c[0])]
    if not values:
        return None
    default = (min(v.min() for v in values), max(v.max() for v in values))
    key = "xlim" if axis == 0 else "ylim"
    raw = axes.get(key)
    if raw is None:
        return default
    bounds = []
    # Inverted limits are allowed. A None endpoint falls back to data.
    for i, value in enumerate(raw):
        if value is None:
            bounds.append(default[i])
        elif scale == "log":
            if value <= 0:
                return default
            bounds.append(np.log10(value))
        else:
            bounds.append(float(value))
    return tuple(sorted(bounds))


def proximity_weights(data, axes):
    """Average closeness over visible common X ranges, not sample counts."""
    n = len(data)
    weights = np.zeros((n, n))
    xs, ys = axes.get("xscale", "linear"), axes.get("yscale", "linear")
    if xs not in ("linear", "log") or ys not in ("linear", "log"):
        return weights
    curves = [_curve(d, xs, ys) for d in data]
    xlim, ylim = _limits(curves, 0, xs, axes), _limits(curves, 1, ys, axes)
    if xlim is None or ylim is None:
        return weights
    xrange, yrange = xlim[1]-xlim[0], ylim[1]-ylim[0]
    if xrange <= 0:
        return weights
    # 4% of visible vertical range defines the soft proximity scale.
    # Identical flat curves still count as close.
    scale = .04*yrange if yrange > 0 else 1.
    for i, (x1, y1) in enumerate(curves):
        if len(x1) < 2:
            continue
        for j in range(i):
            x2, y2 = curves[j]
            if len(x2) < 2:
                continue
            lo, hi = max(xlim[0], x1[0], x2[0]), min(xlim[1], x1[-1], x2[-1])
            if hi <= lo:
                continue
            grid = np.linspace(lo, hi, 256)
            a, b = np.interp(grid, x1, y1), np.interp(grid, x2, y2)
            visible = ((a >= ylim[0]) & (a <= ylim[1]) &
                       (b >= ylim[0]) & (b <= ylim[1]))
            closeness = 1/(1+((a-b)/scale)**2)
            weights[i, j] = weights[j, i] = (hi-lo)/xrange*np.mean(closeness*visible)
    return weights


def optimize_colors(data, colors, auto, fixed, baseline, axes):
    """Improve a weighted contrast objective by deterministic local search.

    All automatic curves use distinct colors if enough exist. Otherwise
    balanced reuse is enforced. Fixed colors are never changed. The search
    considers swaps and replacement with unused/underused palette colors.
    It is a bounded heuristic, not a proof of global optimality.
    """
    weights = proximity_weights(data, axes)
    if not auto or not np.any(weights[auto]):
        return None
    k = len(colors)
    all_colors = colors + list(fixed.values())
    distances = color_distances(all_colors)
    assignment = np.empty(len(data), dtype=int)
    for offset, i in enumerate(fixed):
        assignment[i] = k + offset
    start = [colors.index(c) for c in baseline]
    # Preserve the sequential assignment as the initial solution whenever
    # it already satisfies the balanced-use constraint.
    lower, extra = divmod(len(auto), k)
    upper = lower + bool(extra)
    counts = np.bincount(start, minlength=k)
    if counts.min() < lower or counts.max() > upper:
        start = [i % k for i in range(len(auto))]
    assignment[auto] = start
    counts = np.bincount(start, minlength=k)
    for _ in range(50):
        best, move = 1e-10, None
        for pos, i in enumerate(auto):
            old = assignment[i]
            for new in range(k):
                if new == old or counts[old] <= lower or counts[new] >= upper:
                    continue
                gain = float(weights[i] @ (distances[new, assignment] - distances[old, assignment]))
                if gain > best:
                    best, move = gain, (i, new, None)
            for j in auto[pos+1:]:
                other = assignment[j]
                if old == other:
                    continue
                diff = distances[other, assignment] - distances[old, assignment]
                gain = float((weights[i]-weights[j]) @ diff + 2*weights[i, j]*distances[old, other])
                if gain > best:
                    best, move = gain, (i, other, j)
        if move is None:
            break
        i, new, j = move
        old = assignment[i]
        assignment[i] = new
        if j is None:
            counts[old] -= 1
            counts[new] += 1
        else:
            assignment[j] = old
    return assignment[auto].tolist()
