"""Pre-binned histogram adapters and Matplotlib templates."""
import numpy as np


def centers_to_edges(centers, explicit=None):
    centers = np.asarray(centers, dtype=float)
    if centers.ndim != 1 or not len(centers) or not np.isfinite(centers).all() or np.any(np.diff(centers) <= 0):
        raise ValueError("Bin centers must be finite and strictly increasing")
    if explicit is not None:
        edges = np.asarray(explicit, dtype=float)
        if edges.shape != (len(centers) + 1,) or not np.isfinite(edges).all() or np.any(np.diff(edges) <= 0) or not np.allclose((edges[:-1] + edges[1:]) / 2, centers):
            raise ValueError("Explicit bin edges do not match centers")
        return edges
    steps = np.diff(centers)
    if not len(steps) or not np.allclose(steps, steps[0], rtol=1e-7, atol=0):
        raise ValueError("Single-bin or nonuniform ASCII histograms require explicit edges")
    return np.r_[centers - steps[0] / 2, centers[-1] + steps[0] / 2]


def load_ascii_histogram(path, source, kind):
    table = np.loadtxt(path, delimiter=source.get("delimiter"), skiprows=source.get("skiprows", 0), ndmin=2)
    if not np.isfinite(table).all():
        raise ValueError("ASCII histogram contains nonfinite values")
    if kind == "histogram_1d":
        if table.shape[1] != 2:
            raise ValueError("1D ASCII histogram requires two columns: x, count")
        table = table[np.argsort(table[:, 0])]
        return {"edges": centers_to_edges(table[:, 0], source.get("edges")), "values": table[:, 1]}
    if kind == "histogram_2d":
        if table.shape[1] != 3:
            raise ValueError("2D ASCII histogram requires three columns: x, y, count")
        x, xi = np.unique(table[:, 0], return_inverse=True)
        y, yi = np.unique(table[:, 1], return_inverse=True)
        indices = xi * len(y) + yi
        if len(np.unique(indices)) != len(indices) or len(indices) != len(x) * len(y):
            raise ValueError("2D ASCII histogram requires a complete grid without duplicate bins")
        values = np.empty((len(x), len(y)))
        values[xi, yi] = table[:, 2]
        return {"xedges": centers_to_edges(x, source.get("xedges")),
                "yedges": centers_to_edges(y, source.get("yedges")), "values": values}
    raise ValueError("ASCII bin tables require a histogram plot type")


def load_root_histogram(obj):
    classname = obj.classname
    if classname in {"TH2" + suffix for suffix in "CSIFD"}:
        values, xedges, yedges = obj.to_numpy(flow=False)
        return {"values": values, "xedges": xedges, "yedges": yedges}
    if classname in {"TH1" + suffix for suffix in "CSIFD"}:
        values, edges = obj.to_numpy(flow=False)
        data = {"values": values, "edges": edges}
        # ROOT stores moments of the original fills, not just bin centers.
        sumw = float(obj.member("fTsumw"))
        sumwx = float(obj.member("fTsumwx"))
        sumwx2 = float(obj.member("fTsumwx2"))
        entries = float(obj.member("fEntries"))
        if sumw != 0 and np.isfinite([sumw, sumwx, sumwx2, entries]).all():
            mean = sumwx / sumw
            sigma = np.sqrt(abs(sumwx2 / sumw - mean**2))
            if np.isfinite([mean, sigma]).all():
                data.update({"root_entries": entries, "root_mean": mean,
                             "root_sigma": float(sigma)})
        return data
    raise ValueError(f"Expected ROOT TH1 or TH2, got {classname}")


def draw_histogram_1d(ax, data, options):
    options = dict(options)
    if "edges" not in data:
        return ax.hist(data["x"], weights=data.get("weights"), **options)
    histtype = options.pop("histtype", "step")
    if any(key in options for key in ("bins", "range", "density")):
        raise ValueError("Pre-binned histogram cannot be rebinned or normalized implicitly")
    if histtype not in ("step", "stepfilled"):
        raise ValueError("Pre-binned histogram supports step and stepfilled")
    options.setdefault("fill", histtype == "stepfilled")
    return ax.stairs(data["values"], data["edges"], **options)


def draw_histogram_2d(ax, data, options):
    options = dict(options)
    options.pop("label", None)
    if "xedges" not in data:
        return ax.hist2d(data["x"], data["y"], weights=data.get("weights"), **options)[3]
    if any(key in options for key in ("bins", "range", "density", "cmin", "cmax")):
        raise ValueError("Pre-binned 2D histogram does not accept raw-event binning parameters")
    options.setdefault("shading", "flat")
    return ax.pcolormesh(data["xedges"], data["yedges"], data["values"].T, **options)
