"""Spectral index definitions, cloud masks and the LST calculation.

Everything here is plain numpy so it can be tested outside QGIS.
"""
import numpy as np

# kind: "index" (single band, colour ramp), "lst" (single band, deg C),
#       "rgb" (3 band composite), "stack" (all reflectance bands)
INDICES = [
    {"id": "NDVI", "kind": "index", "req": {"nir", "red"},
     "formula": "(NIR - Red) / (NIR + Red)", "ramp": "RdYlGn", "invert": False,
     "hu": "Normalizált vegetációs index", "en": "Normalized Difference Vegetation Index"},
    {"id": "EVI", "kind": "index", "req": {"nir", "red", "blue"},
     "formula": "2.5 * (NIR - Red) / (NIR + 6*Red - 7.5*Blue + 1)",
     "ramp": "RdYlGn", "invert": False,
     "hu": "Továbbfejlesztett vegetációs index", "en": "Enhanced Vegetation Index"},
    {"id": "SAVI", "kind": "index", "req": {"nir", "red"},
     "formula": "1.5 * (NIR - Red) / (NIR + Red + 0.5)", "ramp": "RdYlGn", "invert": False,
     "hu": "Talajhatással korrigált vegetációs index", "en": "Soil Adjusted Vegetation Index"},
    {"id": "NDRE", "kind": "index", "req": {"nir08", "rededge"},
     "formula": "(NIR narrow B8A - Red edge B05) / (B8A + B05)", "ramp": "RdYlGn", "invert": False,
     "hu": "Vörös él index (csak Sentinel-2)", "en": "Normalized Difference Red Edge (Sentinel-2 only)"},
    {"id": "NDWI", "kind": "index", "req": {"green", "nir"},
     "formula": "(Green - NIR) / (Green + NIR)", "ramp": "RdYlBu", "invert": False,
     "hu": "Vízindex (McFeeters)", "en": "Normalized Difference Water Index (McFeeters)"},
    {"id": "MNDWI", "kind": "index", "req": {"green", "swir1"},
     "formula": "(Green - SWIR1) / (Green + SWIR1)", "ramp": "RdYlBu", "invert": False,
     "hu": "Módosított vízindex (Xu)", "en": "Modified NDWI (Xu)"},
    {"id": "NDMI", "kind": "index", "req": {"nir", "swir1"},
     "formula": "(NIR - SWIR1) / (NIR + SWIR1)", "ramp": "RdYlBu", "invert": False,
     "hu": "Nedvességindex", "en": "Normalized Difference Moisture Index"},
    {"id": "NBR", "kind": "index", "req": {"nir", "swir2"},
     "formula": "(NIR - SWIR2) / (NIR + SWIR2)", "ramp": "RdYlGn", "invert": False,
     "hu": "Égési index", "en": "Normalized Burn Ratio"},
    {"id": "NDBI", "kind": "index", "req": {"swir1", "nir"},
     "formula": "(SWIR1 - NIR) / (SWIR1 + NIR)", "ramp": "RdYlBu", "invert": True,
     "hu": "Beépítettségi index", "en": "Normalized Difference Built-up Index"},
    {"id": "BSI", "kind": "index", "req": {"swir1", "red", "nir", "blue"},
     "formula": "((SWIR1 + Red) - (NIR + Blue)) / ((SWIR1 + Red) + (NIR + Blue))",
     "ramp": "RdYlBu", "invert": True,
     "hu": "Csupasz talaj index", "en": "Bare Soil Index"},
    {"id": "LST", "kind": "lst", "req": {"nir", "red"}, "thermal": True,
     "formula": "BT / (1 + (lambda*BT/14388) * ln(eps)) - 273.15",
     "ramp": "Spectral", "invert": True,
     "hu": "Felszínhőmérséklet, °C (Landsat, HLS L30)",
     "en": "Land surface temperature, °C (Landsat, HLS L30)"},
    {"id": "TCI", "kind": "rgb", "req": {"red", "green", "blue"},
     "formula": "Red, Green, Blue", "bands": ["red", "green", "blue"],
     "hu": "Valós színes kompozit", "en": "True colour composite"},
    {"id": "FCI", "kind": "rgb", "req": {"nir", "red", "green"},
     "formula": "NIR, Red, Green", "bands": ["nir", "red", "green"],
     "hu": "Hamisszínes infra kompozit", "en": "False colour (colour infrared) composite"},
]
INDEX_BY_ID = {d["id"]: d for d in INDICES}

STACK_ORDER = ["blue", "green", "red", "rededge", "nir", "nir08", "swir1", "swir2"]

BAND_LABELS = {
    "blue": ("Kék", "Blue"),
    "green": ("Zöld", "Green"),
    "red": ("Vörös", "Red"),
    "rededge": ("Vörös él", "Red edge"),
    "nir": ("Közeli infravörös", "Near infrared"),
    "nir08": ("Keskeny NIR", "Narrow NIR"),
    "swir1": ("SWIR 1,6 µm", "SWIR 1.6 µm"),
    "swir2": ("SWIR 2,2 µm", "SWIR 2.2 µm"),
    "bt": ("Fényességi hőmérséklet °C", "Brightness temperature °C"),
}


NORMALIZED = {"NDVI", "NDRE", "NDWI", "MNDWI", "NDMI", "NBR", "NDBI", "BSI"}


def _nd(a, b):
    return (a - b) / (a + b)


def compute_index(idx_id, b):
    """b: dict of logical band -> float32 reflectance arrays (NaN = no data)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        if idx_id == "NDVI":
            out = _nd(b["nir"], b["red"])
        elif idx_id == "EVI":
            out = 2.5 * (b["nir"] - b["red"]) / (
                b["nir"] + 6.0 * b["red"] - 7.5 * b["blue"] + 1.0)
        elif idx_id == "SAVI":
            out = 1.5 * (b["nir"] - b["red"]) / (b["nir"] + b["red"] + 0.5)
        elif idx_id == "NDRE":
            out = _nd(b["nir08"], b["rededge"])
        elif idx_id == "NDWI":
            out = _nd(b["green"], b["nir"])
        elif idx_id == "MNDWI":
            out = _nd(b["green"], b["swir1"])
        elif idx_id == "NDMI":
            out = _nd(b["nir"], b["swir1"])
        elif idx_id == "NBR":
            out = _nd(b["nir"], b["swir2"])
        elif idx_id == "NDBI":
            out = _nd(b["swir1"], b["nir"])
        elif idx_id == "BSI":
            s = b["swir1"] + b["red"]
            n = b["nir"] + b["blue"]
            out = (s - n) / (s + n)
        else:
            raise KeyError(idx_id)
    out = out.astype(np.float32)
    out[~np.isfinite(out)] = np.nan
    if idx_id in NORMALIZED:
        # values outside [-1, 1] only come from negative surface reflectance
        # (dark pixels after the BOA offset), they are not valid index values
        out[(out < -1.0) | (out > 1.0)] = np.nan
    return out


# ---------------------------------------------------------------------------
# Thermal
# ---------------------------------------------------------------------------

def radiance_to_bt(rad, k1, k2):
    """TOA spectral radiance (W m-2 sr-1 um-1) to brightness temperature (K)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        bt = k2 / np.log(k1 / rad + 1.0)
    bt = bt.astype(np.float32)
    bt[~np.isfinite(bt) | (rad <= 0)] = np.nan
    return bt


def ndvi_emissivity(ndvi, red):
    """Land surface emissivity with the NDVI threshold method
    (Sobrino et al. 2004, simplified)."""
    eps = np.full(ndvi.shape, np.nan, dtype=np.float32)
    water = ndvi < 0.0
    soil = (ndvi >= 0.0) & (ndvi < 0.2)
    mixed = (ndvi >= 0.2) & (ndvi <= 0.5)
    veg = ndvi > 0.5
    eps[water] = 0.991
    eps[soil] = 0.979 - 0.035 * red[soil]
    pv = ((ndvi[mixed] - 0.2) / 0.3) ** 2
    eps[mixed] = 0.004 * pv + 0.986
    eps[veg] = 0.99
    return eps


def lst_from_bt(bt_k, eps, wavelength_um):
    """Single channel LST (deg C) from brightness temperature and emissivity."""
    with np.errstate(divide="ignore", invalid="ignore"):
        lst = bt_k / (1.0 + (wavelength_um * bt_k / 14388.0) * np.log(eps))
    lst = (lst - 273.15).astype(np.float32)
    lst[~np.isfinite(lst)] = np.nan
    return lst


def lst_rte(rad, tau, l_up, l_down, eps, k1, k2):
    """LST (deg C) by inverting the radiative transfer equation."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ls = (rad - l_up - tau * (1.0 - eps) * l_down) / (tau * eps)
    ls = ls.astype(np.float32)
    ls[~np.isfinite(ls) | (ls <= 0)] = np.nan
    return radiance_to_bt(ls, k1, k2) - np.float32(273.15)


# ---------------------------------------------------------------------------
# Cloud masks: return True where the pixel must be discarded
# ---------------------------------------------------------------------------

def _bit(a, n):
    return ((a >> n) & 1).astype(bool)


def water_pixels(kind, qa):
    """True where the quality band flags water."""
    qa = qa.astype(np.int64)
    if kind == "scl":
        return qa == 6
    if kind == "landsat":
        return _bit(qa, 7)
    if kind == "fmask":
        return _bit(qa, 5)
    if kind == "modis":
        # land/water flag, bits 3-5: 1 = land, 2 = coastline or lake shore
        lw = (qa >> 3) & 7
        return ~np.isin(lw, [1, 2])
    return np.zeros(qa.shape, dtype=bool)


def bad_pixels(kind, qa, nodata=None, snow=False, clouds=True, water=False):
    """True where the pixel must be discarded. clouds=False keeps clouds
    (only no data, and water if asked, are removed)."""
    bad = _cloud_pixels(kind, qa, snow) if clouds else np.zeros(qa.shape, dtype=bool)
    if water:
        bad |= water_pixels(kind, qa)
    if kind == "fmask":
        bad |= qa == 255
    if nodata is not None:
        bad |= qa == nodata
    return bad


def _cloud_pixels(kind, qa, snow=False):
    qa = qa.astype(np.int64)
    if kind == "scl":
        bad = np.isin(qa, [0, 1, 3, 8, 9, 10])
        if snow:
            bad |= qa == 11
    elif kind == "landsat":
        bad = _bit(qa, 0) | _bit(qa, 1) | _bit(qa, 2) | _bit(qa, 3) | _bit(qa, 4)
        if snow:
            bad |= _bit(qa, 5)
    elif kind == "fmask":
        bad = (qa == 255) | _bit(qa, 0) | _bit(qa, 1) | _bit(qa, 2) | _bit(qa, 3)
        if snow:
            bad |= _bit(qa, 4)
    elif kind == "modis":
        state = qa & 3
        cirrus = (qa >> 8) & 3
        bad = (state == 1) | (state == 2) | _bit(qa, 2) | _bit(qa, 10) | (cirrus >= 2)
        if snow:
            bad |= _bit(qa, 12) | _bit(qa, 15)
    else:
        bad = np.zeros(qa.shape, dtype=bool)
    return bad
