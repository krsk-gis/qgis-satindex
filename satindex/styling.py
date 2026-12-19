"""Colour ramps for the output layers."""
from qgis.core import (QgsColorRampShader, QgsGradientColorRamp, QgsRasterShader,
                       QgsSingleBandPseudoColorRenderer, QgsStyle)
from qgis.PyQt.QtGui import QColor

from .indices import INDEX_BY_ID

FALLBACK = {
    "RdYlGn": ["#d7191c", "#fdae61", "#ffffbf", "#a6d96a", "#1a9641"],
    "RdYlBu": ["#d7191c", "#fdae61", "#ffffbf", "#abd9e9", "#2c7bb6"],
    "Spectral": ["#d7191c", "#fdae61", "#ffffbf", "#abdda4", "#2b83ba"],
}


def _ramp(name, invert):
    ramp = QgsStyle.defaultStyle().colorRamp(name)
    if ramp is None:
        cols = FALLBACK.get(name, FALLBACK["RdYlGn"])
        ramp = QgsGradientColorRamp(QColor(cols[0]), QColor(cols[-1]))
        stops = []
        from qgis.core import QgsGradientStop
        for i, c in enumerate(cols[1:-1], start=1):
            stops.append(QgsGradientStop(i / (len(cols) - 1), QColor(c)))
        ramp.setStops(stops)
    if invert and hasattr(ramp, "invert"):
        ramp.invert()
    return ramp


def _enum(names):
    """First attribute that exists, e.g. 'Qgis.RasterRangeLimit.CumulativeCut'."""
    import qgis.core as qc
    for name in names:
        obj = qc
        try:
            for part in name.split("."):
                obj = getattr(obj, part)
            return obj
        except AttributeError:
            continue
    return None


def _set_origin(renderer, mode):
    """Record how the min/max were set, so the layer properties show the right
    option (and re-applying it gives the same values, computed exactly)."""
    from qgis.core import QgsRasterMinMaxOrigin
    if not hasattr(renderer, "setMinMaxOrigin"):
        return
    limit = {
        "percentile": ["Qgis.RasterRangeLimit.CumulativeCut", "QgsRasterMinMaxOrigin.CumulativeCut"],
        "minmax": ["Qgis.RasterRangeLimit.MinimumMaximum", "QgsRasterMinMaxOrigin.MinMax"],
        "shared": ["Qgis.RasterRangeLimit.NotSet", "QgsRasterMinMaxOrigin.None_"],
    }.get(mode)
    if limit is None:
        return
    origin = QgsRasterMinMaxOrigin()
    lim = _enum(limit)
    if lim is not None:
        origin.setLimits(lim)
    origin.setCumulativeCutLower(0.02)
    origin.setCumulativeCutUpper(0.98)
    acc = _enum(["Qgis.RasterRangeAccuracy.Exact", "QgsRasterMinMaxOrigin.Exact"])
    if acc is not None:
        origin.setStatAccuracy(acc)
    ext = _enum(["Qgis.RasterRangeExtent.WholeRaster", "QgsRasterMinMaxOrigin.WholeRaster"])
    if ext is not None:
        origin.setExtent(ext)
    renderer.setMinMaxOrigin(origin)


def apply_gray(layer, lo, hi, mode="percentile"):
    """Stretch a single band grey layer between lo and hi."""
    from qgis.core import QgsContrastEnhancement
    if lo is None or hi is None or hi <= lo:
        return
    r = layer.renderer()
    if not hasattr(r, "setContrastEnhancement"):
        return
    ce = QgsContrastEnhancement(layer.dataProvider().dataType(1))
    try:
        alg = QgsContrastEnhancement.StretchToMinimumMaximum
    except AttributeError:
        alg = QgsContrastEnhancement.ContrastEnhancementAlgorithm.StretchToMinimumMaximum
    ce.setContrastEnhancementAlgorithm(alg)
    ce.setMinimumValue(lo)
    ce.setMaximumValue(hi)
    r.setContrastEnhancement(ce)
    _set_origin(r, mode)
    layer.triggerRepaint()


def apply_style(layer, output, lo=None, hi=None, mode="percentile"):
    """Colour ramp between lo and hi (default: the 2nd and 98th percentile)."""
    d = INDEX_BY_ID.get(output["id"]) or output
    if d.get("kind") not in ("index", "lst") or "ramp" not in d:
        return
    if lo is None or hi is None:
        lo, hi = output.get("p2"), output.get("p98")
    if lo is None or hi is None or hi <= lo:
        return
    ramp = _ramp(d["ramp"], d["invert"])
    n = 10
    items = []
    for i in range(n + 1):
        f = i / n
        v = lo + (hi - lo) * f
        items.append(QgsColorRampShader.ColorRampItem(v, ramp.color(f), f"{v:.2f}"))
    shader = QgsColorRampShader(lo, hi)
    shader.setSourceColorRamp(ramp.clone())
    shader.setColorRampItemList(items)
    try:
        shader.setClip(False)
    except AttributeError:
        pass
    rs = QgsRasterShader()
    rs.setRasterShaderFunction(shader)
    renderer = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, rs)
    renderer.setClassificationMin(lo)
    renderer.setClassificationMax(hi)
    _set_origin(renderer, mode)
    layer.setRenderer(renderer)
    layer.triggerRepaint()
