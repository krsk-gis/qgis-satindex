"""Sensor profiles, STAC search and grouping of items into acquisitions."""
import json
import re

from .net import PC_STAC, http_json

# ---------------------------------------------------------------------------
# Collection profiles
# Logical band names: blue, green, red, rededge, nir, nir08, swir1, swir2
# Thermal logical bands: rad (TOA radiance), atran/urad/drad (atmosphere),
#   bt (brightness temperature, K), st (USGS surface temperature, K)
# ---------------------------------------------------------------------------

LANDSAT_THERMAL = {
    # platform: (K1, K2, effective wavelength in micrometres)
    "landsat-4": (671.62, 1284.30, 11.457),
    "landsat-5": (607.76, 1260.56, 11.457),
    "landsat-7": (666.09, 1282.71, 11.269),
    "landsat-8": (774.8853, 1321.0789, 10.895),
    "landsat-9": (799.0284, 1329.2405, 10.895),
}

PROFILES = {
    "sentinel-2-l2a": {
        "short": "S2",
        "res": 10,
        "scale": 0.0001,
        "offset": 0.0,
        "nodata": 0,
        "bands": {
            "blue": "B02", "green": "B03", "red": "B04", "rededge": "B05",
            "nir": "B08", "nir08": "B8A", "swir1": "B11", "swir2": "B12",
        },
        "mask": {"asset": "SCL", "kind": "scl", "nodata": 0},
        "thermal": {},
    },
    "landsat-c2-l2": {
        "short": "LS",
        "res": 30,
        "scale": 2.75e-05,
        "offset": -0.2,
        "nodata": 0,
        "bands": {
            "blue": "blue", "green": "green", "red": "red", "nir": "nir08",
            "swir1": "swir16", "swir2": "swir22",
        },
        "mask": {"asset": "qa_pixel", "kind": "landsat", "nodata": 1},
        "thermal": {
            "rad": {"asset": "trad", "scale": 0.001, "offset": 0.0, "nodata": -9999},
            "atran": {"asset": "atran", "scale": 0.0001, "offset": 0.0, "nodata": -9999},
            "urad": {"asset": "urad", "scale": 0.001, "offset": 0.0, "nodata": -9999},
            "drad": {"asset": "drad", "scale": 0.001, "offset": 0.0, "nodata": -9999},
            "st": {"asset": ["lwir11", "lwir"], "scale": 0.00341802,
                   "offset": 149.0, "nodata": 0},
        },
    },
    "hls2-l30": {
        "short": "HLS",
        "res": 30,
        "scale": 0.0001,
        "offset": 0.0,
        "nodata": -9999,
        "bands": {
            "blue": "B02", "green": "B03", "red": "B04", "nir": "B05",
            "swir1": "B06", "swir2": "B07",
        },
        "mask": {"asset": "Fmask", "kind": "fmask", "nodata": 255},
        "thermal": {
            "bt": {"asset": "B10", "scale": 0.01, "offset": 273.15, "nodata": -9999},
        },
    },
    "hls2-s30": {
        "short": "HLS",
        "res": 30,
        "scale": 0.0001,
        "offset": 0.0,
        "nodata": -9999,
        "bands": {
            "blue": "B02", "green": "B03", "red": "B04", "rededge": "B05",
            "nir": "B8A", "nir08": "B8A", "swir1": "B11", "swir2": "B12",
        },
        "mask": {"asset": "Fmask", "kind": "fmask", "nodata": 255},
        "thermal": {},
    },
    "modis-09A1-061": {
        "short": "MOD09A1",
        "res": 500,
        "scale": 0.0001,
        "offset": 0.0,
        "nodata": -28672,
        "bands": {
            "red": "sur_refl_b01", "nir": "sur_refl_b02", "blue": "sur_refl_b03",
            "green": "sur_refl_b04", "swir1": "sur_refl_b06",
            "swir2": "sur_refl_b07",
        },
        "mask": {"asset": "sur_refl_state_500m", "kind": "modis", "nodata": None},
        "thermal": {},
    },
    "modis-09Q1-061": {
        "short": "MOD09Q1",
        "res": 250,
        "scale": 0.0001,
        "offset": 0.0,
        "nodata": -28672,
        "bands": {"red": "sur_refl_b01", "nir": "sur_refl_b02"},
        "mask": {"asset": "sur_refl_state_250m", "kind": "modis", "nodata": None},
        "thermal": {},
    },
}

# Sensors offered in the user interface (order matters)
SENSORS = {
    "s2": {"collections": ["sentinel-2-l2a"], "start_year": 2015},
    "landsat": {"collections": ["landsat-c2-l2"], "start_year": 1982},
    "hls": {"collections": ["hls2-l30", "hls2-s30"], "start_year": 2013},
    "modis500": {"collections": ["modis-09A1-061"], "start_year": 2000, "cloud_filter": False},
    "modis250": {"collections": ["modis-09Q1-061"], "start_year": 2000, "cloud_filter": False},
}


def sensor_native_res(sensor):
    return max(PROFILES[c]["res"] for c in SENSORS[sensor]["collections"])


def sensor_bands(sensor):
    """Logical bands available in every collection of the sensor, plus
    thermal bands available in at least one collection."""
    cols = SENSORS[sensor]["collections"]
    common = set(PROFILES[cols[0]]["bands"])
    for c in cols[1:]:
        common &= set(PROFILES[c]["bands"])
    thermal = set()
    for c in cols:
        thermal |= set(PROFILES[c]["thermal"])
    return common, thermal


def band_assets(sensor, logical):
    """Asset keys behind a logical band, e.g. ['B05', 'B8A'] for HLS NIR."""
    keys = []
    for c in SENSORS[sensor]["collections"]:
        prof = PROFILES[c]
        if logical in prof["bands"]:
            k = prof["bands"][logical]
        elif logical == "bt" and "rad" in prof["thermal"]:
            k = "ST_TRAD"
        elif logical == "bt" and "bt" in prof["thermal"]:
            k = prof["thermal"]["bt"]["asset"]
        else:
            continue
        if k not in keys:
            keys.append(k)
    return keys


def sensor_has_bt(sensor):
    _common, thermal = sensor_bands(sensor)
    return "rad" in thermal or "bt" in thermal


PLATFORM_SHORT = {
    "sentinel-2a": "S2A", "sentinel-2b": "S2B", "sentinel-2c": "S2C",
    "sentinel-2d": "S2D",
    "landsat-4": "L4", "landsat-5": "L5", "landsat-7": "L7", "landsat-8": "L8",
    "landsat-9": "L9", "terra": "Terra", "aqua": "Aqua",
}


def platform_short(p):
    return PLATFORM_SHORT.get((p or "").lower(), (p or "?").upper())


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def search(sensor, bbox, start, end, max_cloud, max_items=2000, feedback=None):
    """Search the Planetary Computer STAC API.

    bbox: (lon_min, lat_min, lon_max, lat_max), start/end: 'YYYY-MM-DD'.
    Returns a list of STAC item dicts.
    """
    body = {
        "collections": SENSORS[sensor]["collections"],
        "bbox": [round(v, 6) for v in bbox],
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": 250,
    }
    if (max_cloud is not None and max_cloud < 100
            and SENSORS[sensor].get("cloud_filter", True)):
        body["query"] = {"eo:cloud_cover": {"lte": max_cloud}}
    url = f"{PC_STAC}/search"
    items = []
    seen_pages = 0
    while True:
        page = http_json(url, body, timeout=90)
        items.extend(page.get("features", []))
        seen_pages += 1
        if feedback:
            feedback(len(items))
        nxt = [lnk for lnk in page.get("links", []) if lnk.get("rel") == "next"]
        if not nxt or len(items) >= max_items:
            break
        lnk = nxt[0]
        url = lnk["href"]
        if lnk.get("method", "GET").upper() == "POST":
            body = lnk.get("body", body)
        else:
            body = None
    return items[:max_items]


def _item_date(item):
    p = item["properties"]
    d = p.get("datetime") or p.get("start_datetime") or ""
    return d[:10]


def _tile_key(item):
    p = item["properties"]
    col = item.get("collection", "")
    if col == "sentinel-2-l2a":
        return p.get("s2:mgrs_tile") or item["id"].split("_")[5]
    if col == "landsat-c2-l2":
        return f"{p.get('landsat:wrs_path')}{p.get('landsat:wrs_row')}"
    if col.startswith("hls2"):
        return item["id"].split(".")[2]
    m = re.search(r"h\d\dv\d\d", item["id"])
    return m.group(0) if m else item["id"]


def _geom_from_json(ogr, geojson):
    """OGR geometry from a GeoJSON dict, or None if it cannot be parsed."""
    try:
        return ogr.CreateGeometryFromJson(json.dumps(geojson))
    except (RuntimeError, TypeError, ValueError):
        return None


def _coverage(aoi_bbox, geoms):
    """Share of the AOI rectangle (lon/lat) covered by the item footprints."""
    try:
        from osgeo import ogr
    except ImportError:
        return None
    x0, y0, x1, y1 = aoi_bbox
    ring = f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))"
    aoi = ogr.CreateGeometryFromWkt(ring)
    area = aoi.GetArea()
    if area <= 0:
        return None
    union = None
    for g in geoms:
        if not g:
            continue
        geom = _geom_from_json(ogr, g)
        if geom is None:
            continue
        if not geom.IsValid():
            geom = geom.Buffer(0)
        union = geom if union is None else union.Union(geom)
    if union is None:
        return None
    inter = union.Intersection(aoi)
    if inter is None:
        return 0.0
    return min(100.0, 100.0 * inter.GetArea() / area)


def group_items(items, aoi_bbox):
    """Group items of the same collection, platform and day (adjacent tiles
    of one overpass) into acquisitions. Duplicated tiles keep the newest
    processing."""
    groups = {}
    for it in items:
        p = it["properties"]
        key = (it.get("collection"), (p.get("platform") or "").lower(), _item_date(it))
        g = groups.setdefault(key, {})
        tile = _tile_key(it)
        old = g.get(tile)
        if old is None or it["id"] > old["id"]:
            g[tile] = it
    result = []
    for (col, plat, date), tiles in groups.items():
        its = sorted(tiles.values(), key=lambda i: i["id"])
        clouds = [i["properties"].get("eo:cloud_cover") for i in its]
        clouds = [c for c in clouds if c is not None]
        result.append({
            "collection": col,
            "platform": plat,
            "date": date,
            "items": its,
            "tiles": sorted(tiles.keys()),
            "cloud": sum(clouds) / len(clouds) if clouds else None,
            "coverage": _coverage(aoi_bbox, [i.get("geometry") for i in its]),
        })
    result.sort(key=lambda g: (g["date"], g["platform"]), reverse=True)
    return result
