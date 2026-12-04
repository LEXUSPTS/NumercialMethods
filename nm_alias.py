# nm_alias.py — алиасы методов графика: лечит AttributeError: no attribute '_geom'
import math


def _safe(f, x):
    try:
        y = f(x)
        if isinstance(y, complex):
            return math.nan
        y = float(y)
        return y if math.isfinite(y) else math.nan
    except Exception:
        return math.nan


def _geom(self, w, h):
    try:
        x0, x1 = float(self.view_x_min), float(self.view_x_max)
        y0, y1 = float(self.view_y_min), float(self.view_y_max)
    except Exception:
        x0, x1, y0, y1 = -10.0, 10.0, -10.0, 10.0
    if not all(math.isfinite(v) for v in (x0, x1, y0, y1)):
        x0, x1, y0, y1 = -10.0, 10.0, -10.0, 10.0
    if x1 - x0 <= 0:
        x1 = x0 + 1.0
    if y1 - y0 <= 0:
        y1 = y0 + 1.0
    sx = w / (x1 - x0)
    sy = h / (y1 - y0)
    return dict(w=w, h=h, x0=x0, x1=x1, y0=y0, y1=y1,
                px=lambda x: (x - x0) * sx,
                py=lambda y: h - (y - y0) * sy,
                mx=lambda p: x0 + p / sx,
                my=lambda p: y0 + (h - p) / sy)


def _series(self, f, G, n):
    segs, cur, prev = [], [], None
    ry = G["y1"] - G["y0"]
    for i in range(n + 1):
        x = G["x0"] + (G["x1"] - G["x0"]) * i / n
        y = _safe(f, x)
        if math.isnan(y) or (prev is not None and abs(y - prev) > ry * 12):
            if len(cur) > 1:
                segs.append(cur)
            cur = []
            prev = None if math.isnan(y) else y
            continue
        prev = y
        yc = max(G["y0"] - ry, min(G["y1"] + ry, y))
        cur.append((G["px"](x), G["py"](yc), x, y))
    if len(cur) > 1:
        segs.append(cur)
    return segs


def install(cls):
    # _geom: берём существующий, или алиасим старый _nm_geom, или ставим свой
    if not hasattr(cls, "_geom"):
        if hasattr(cls, "_nm_geom"):
            cls._geom = cls._nm_geom
        else:
            cls._geom = _geom
    # _series: то же самое
    if not hasattr(cls, "_series"):
        if hasattr(cls, "_nm_series"):
            cls._series = cls._nm_series
        else:
            cls._series = _series
    return cls