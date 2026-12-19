"""Reading cloud optimised GeoTIFF windows with GDAL and computing outputs.

No QGIS imports here: the engine runs inside a QgsTask worker thread and can
also be tested outside QGIS.
"""
import math
import os
import re
import time
import warnings
from datetime import datetime

import numpy as np
from osgeo import gdal, ogr, osr

from . import catalog
from .indices import (INDEX_BY_ID, STACK_ORDER, bad_pixels, compute_index,
                      lst_from_bt, lst_rte, ndvi_emissivity,
                      radiance_to_bt)
from .net import PcSigner

MAX_PIXELS = 80_000_000          # per output band
MAX_STACK_BYTES = 3_000_000_000  # memory budget of a median stack

GDAL_OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_MULTIPLEX": "YES",
    "GDAL_HTTP_VERSION": "2",
    "GDAL_HTTP_MAX_RETRY": "5",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "GDAL_HTTP_TIMEOUT": "120",
    "VSI_CACHE": "TRUE",
    "VSI_CACHE_SIZE": "100000000",
}


class Cancelled(Exception):
    pass


class Grid:
    def __init__(self, bounds, crs_wkt, res):
        xmin, ymin, xmax, ymax = bounds
        self.res = float(res)
        self.xmin = math.floor(xmin / res) * res
        self.ymin = math.floor(ymin / res) * res
        self.xmax = math.ceil(xmax / res) * res
        self.ymax = math.ceil(ymax / res) * res
        self.width = max(1, int(round((self.xmax - self.xmin) / res)))
        self.height = max(1, int(round((self.ymax - self.ymin) / res)))
        self.crs_wkt = crs_wkt

    @property
    def pixels(self):
        return self.width * self.height

    @property
    def bounds(self):
        return (self.xmin, self.ymin, self.xmax, self.ymax)

    @property
    def geotransform(self):
        return (self.xmin, self.res, 0.0, self.ymax, 0.0, -self.res)


def _set_gdal_options():
    setter = getattr(gdal, "SetThreadLocalConfigOption", None)
    if setter is None:
        return
    for k, v in GDAL_OPTIONS.items():
        setter(k, v)


def _asset_meta(asset):
    rb = (asset.get("raster:bands") or [{}])[0]
    return rb.get("scale"), rb.get("offset"), rb.get("nodata"), rb.get("spatial_resolution")


def _s2_offset(item):
    """Sentinel-2 L2A since processing baseline 04.00 (25 Jan 2022) stores
    reflectance with a +1000 DN offset (BOA_ADD_OFFSET = -1000)."""
    p = item["properties"]
    try:
        return -0.1 if float(p.get("s2:processing_baseline")) >= 4.0 else 0.0
    except (TypeError, ValueError):
        date = (p.get("datetime") or "")[:10]
        return -0.1 if date >= "2022-01-25" else 0.0


class Engine:
    """job keys: sensor, groups, mode ('each'|'median'), indices, mask, snow,
    lst_method ('ndvi'|'usgs'), crs_wkt, bounds, res, out_dir, lang."""

    def __init__(self, job, log=None, progress=None, is_canceled=None):
        self.job = job
        self.log = log or (lambda m: None)
        self.progress = progress or (lambda p: None)
        self.is_canceled = is_canceled or (lambda: False)
        self.signer = PcSigner()
        self.grid = Grid(job["bounds"], job["crs_wkt"], job["res"])
        self._mask_cache = {}
        self._steps_done = 0
        self._steps_total = 1
        self.hu = job.get("lang", "hu") == "hu"
        self.inside = None

    # -- messages ---------------------------------------------------------
    def _t(self, hu, en):
        return hu if self.hu else en

    def _check(self):
        if self.is_canceled():
            raise Cancelled()

    def _step(self):
        self._steps_done += 1
        self.progress(min(99.0, 100.0 * self._steps_done / max(1, self._steps_total)))

    # -- low level reading -------------------------------------------------
    def _warp(self, href, resample, src_nodata, out_type, dst_nodata):
        self._check()
        url = "/vsicurl/" + self.signer.sign(href)
        g = self.grid

        def cb(_pct, _msg, _data):
            return 0 if self.is_canceled() else 1

        kwargs = dict(
            format="MEM",
            outputBounds=g.bounds,
            width=g.width,
            height=g.height,
            dstSRS=g.crs_wkt,
            resampleAlg=resample,
            outputType=out_type,
            dstNodata=dst_nodata,
            multithread=True,
            warpOptions=["NUM_THREADS=ALL_CPUS"],
            callback=cb,
        )
        if src_nodata is not None:
            kwargs["srcNodata"] = src_nodata
        last_err = None
        for attempt in range(3):
            try:
                gdal.ErrorReset()
                ds = gdal.Warp("", url, options=gdal.WarpOptions(**kwargs))
                if ds is not None:
                    arr = ds.GetRasterBand(1).ReadAsArray()
                    ds = None
                    return arr
                last_err = gdal.GetLastErrorMsg()
            except RuntimeError as exc:
                last_err = str(exc)
            self._check()
            # an expired token or a transient HTTP error: re-sign and retry
            self.signer = PcSigner() if attempt == 1 else self.signer
            url = "/vsicurl/" + self.signer.sign(href)
            time.sleep(2 * (attempt + 1))
        raise IOError(f"{href.split('?')[0]}: {last_err}")

    def _resample_for(self, native_res):
        if native_res and self.grid.res > 1.5 * native_res and not self._geographic():
            return "average"
        return "bilinear"

    def _geographic(self):
        return self.grid.crs_wkt.strip().upper().startswith(("GEOGCS", "GEOGCRS"))

    def _item_mask(self, item):
        clouds = self.job.get("mask", True)
        water = self.job.get("water", False)
        if not clouds and not water:
            return None
        key = item["id"]
        if key in self._mask_cache:
            return self._mask_cache[key]
        prof = catalog.PROFILES[item["collection"]]
        mdef = prof["mask"]
        asset = item["assets"].get(mdef["asset"])
        if asset is None:
            self._mask_cache[key] = None
            return None
        dst_nd = mdef["nodata"] if mdef["nodata"] is not None else -1
        qa = self._warp(asset["href"], "near", mdef["nodata"], gdal.GDT_Int32, dst_nd)
        bad = bad_pixels(mdef["kind"], qa, mdef["nodata"], self.job.get("snow", False),
                         clouds=clouds, water=water)
        bad |= qa == dst_nd
        self._mask_cache[key] = bad
        self._step()
        return bad

    def _item_band(self, item, logical):
        """Return float32 array of the logical band for one STAC item, scaled
        to physical units, NaN where no data or masked. None if unavailable."""
        prof = catalog.PROFILES[item["collection"]]
        if logical in prof["bands"]:
            key = prof["bands"][logical]
            asset = item["assets"].get(key)
            if asset is None:
                return None
            scale, offset, nodata, nres = _asset_meta(asset)
            scale = prof["scale"] if scale is None else scale
            if offset is None:
                offset = _s2_offset(item) if item["collection"] == "sentinel-2-l2a" else prof["offset"]
            nodata = prof["nodata"] if nodata is None else nodata
        elif logical in prof["thermal"]:
            tdef = prof["thermal"][logical]
            keys = tdef["asset"] if isinstance(tdef["asset"], list) else [tdef["asset"]]
            asset = next((item["assets"][k] for k in keys if k in item["assets"]), None)
            if asset is None:
                return None
            _s, _o, nodata, nres = _asset_meta(asset)
            scale, offset = tdef["scale"], tdef["offset"]
            nodata = tdef["nodata"] if nodata is None else nodata
        else:
            return None
        nres = nres or prof["res"]
        bad = self._item_mask(item)
        arr = self._warp(asset["href"], self._resample_for(nres), nodata,
                         gdal.GDT_Float32, float("nan"))
        arr = arr.astype(np.float32) * np.float32(scale) + np.float32(offset or 0.0)
        if bad is not None:
            arr[bad] = np.nan
        self._step()
        return arr

    def _group_band(self, group, logical, cache=None):
        if cache is not None and logical in cache:
            return cache[logical]
        acc = None
        items = sorted(group["items"],
                       key=lambda i: i["properties"].get("eo:cloud_cover") or 0)
        for it in items:
            arr = self._item_band(it, logical)
            if arr is None:
                continue
            if acc is None:
                acc = arr
            else:
                hole = np.isnan(acc)
                acc[hole] = arr[hole]
        if cache is not None:
            cache[logical] = acc
        return acc

    def _group_lst(self, group, cache=None):
        """LST in deg C for one acquisition.

        rte  : radiative transfer equation with the USGS atmospheric
               parameters (transmittance, up and downwelling radiance) and
               NDVI threshold emissivity (Landsat C2 L2)
        mono : brightness temperature + NDVI emissivity, no atmospheric
               correction (also the only option for HLS L30)
        usgs : Landsat C2 L2 surface temperature product
        """
        method = self.job.get("lst_method", "rte")
        prof = catalog.PROFILES[group["collection"]]
        thermal = prof["thermal"]
        if method == "usgs" and "st" in thermal:
            st = self._group_band(group, "st", cache)
            return None if st is None else (st - 273.15).astype(np.float32)
        if "rad" not in thermal and "bt" not in thermal:
            return None
        red = self._group_band(group, "red", cache)
        nir = self._group_band(group, "nir", cache)
        if red is None or nir is None:
            return None
        ndvi = compute_index("NDVI", {"nir": nir, "red": red})
        eps = ndvi_emissivity(ndvi, red)
        k1, k2, lam = catalog.LANDSAT_THERMAL.get(
            group["platform"], catalog.LANDSAT_THERMAL["landsat-8"])
        if "rad" in thermal:
            rad = self._group_band(group, "rad", cache)
            if rad is None:
                return None
            if method == "rte":
                tau = self._group_band(group, "atran", cache)
                lu = self._group_band(group, "urad", cache)
                ld = self._group_band(group, "drad", cache)
                if tau is not None and lu is not None and ld is not None:
                    return lst_rte(rad, tau, lu, ld, eps, k1, k2)
            bt = radiance_to_bt(rad, k1, k2)
        else:
            bt = self._group_band(group, "bt", cache)
            if bt is None:
                return None
        return lst_from_bt(bt, eps, lam)

    # -- planning ---------------------------------------------------------
    def _plan(self):
        sel = [INDEX_BY_ID[i] for i in self.job.get("indices", [])]
        common, thermal = catalog.sensor_bands(self.job["sensor"])
        out_bands = [b for b in STACK_ORDER if b in self.job.get("bands", []) and b in common]
        want_bt = "bt" in self.job.get("bands", []) and catalog.sensor_has_bt(self.job["sensor"])
        bands = set(out_bands)
        for d in sel:
            bands |= d["req"]
        bands &= common
        want_lst = any(d["kind"] == "lst" for d in sel) and bool(thermal)
        self.out_bands, self.want_bt = out_bands, want_bt
        return sel, sorted(bands, key=lambda b: STACK_ORDER.index(b)), want_lst

    def _group_bt(self, group, cache=None):
        """Brightness temperature in deg C (no emissivity, no atmosphere)."""
        prof = catalog.PROFILES[group["collection"]]
        if "rad" in prof["thermal"]:
            rad = self._group_band(group, "rad", cache)
            if rad is None:
                return None
            k1, k2, _lam = catalog.LANDSAT_THERMAL.get(
                group["platform"], catalog.LANDSAT_THERMAL["landsat-8"])
            return radiance_to_bt(rad, k1, k2) - np.float32(273.15)
        if "bt" in prof["thermal"]:
            bt = self._group_band(group, "bt", cache)
            return None if bt is None else bt - np.float32(273.15)
        return None

    # -- output -------------------------------------------------------------
    def _unique(self, path):
        base, ext = os.path.splitext(path)
        n = 1
        while os.path.exists(path):
            path = f"{base}_{n}{ext}"
            n += 1
        return path

    def _write(self, name, arrays, descriptions, meta):
        g = self.grid
        path = self._unique(os.path.join(self.job["out_dir"], name + ".tif"))
        drv = gdal.GetDriverByName("GTiff")
        ds = drv.Create(path, g.width, g.height, len(arrays), gdal.GDT_Float32,
                        ["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES", "BIGTIFF=IF_SAFER"])
        ds.SetGeoTransform(g.geotransform)
        ds.SetProjection(g.crs_wkt)
        ds.SetMetadata({k: str(v) for k, v in meta.items()})
        for i, (arr, desc) in enumerate(zip(arrays, descriptions), start=1):
            band = ds.GetRasterBand(i)
            band.SetNoDataValue(-9999.0)
            band.SetDescription(desc)
            out = np.where(np.isfinite(arr), arr, -9999.0).astype(np.float32)
            band.WriteArray(out)
        ds.FlushCache()
        ds = None
        return path

    def _clip_mask(self):
        """Boolean array, True for pixels whose centre is inside the clip polygon."""
        wkt = self.job.get("clip_wkt")
        if not wkt:
            return None
        g = self.grid
        srs = osr.SpatialReference()
        srs.ImportFromWkt(g.crs_wkt)
        if hasattr(osr, "OAMS_TRADITIONAL_GIS_ORDER"):
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        vdrv = ogr.GetDriverByName("Memory") or ogr.GetDriverByName("MEM")
        vds = vdrv.CreateDataSource("clip")
        lyr = vds.CreateLayer("clip", srs, ogr.wkbUnknown)
        feat = ogr.Feature(lyr.GetLayerDefn())
        geom = ogr.CreateGeometryFromWkt(wkt)
        if geom is None:
            raise ValueError("invalid clip geometry")
        feat.SetGeometry(geom)
        lyr.CreateFeature(feat)
        rds = gdal.GetDriverByName("MEM").Create("", g.width, g.height, 1, gdal.GDT_Byte)
        rds.SetGeoTransform(g.geotransform)
        rds.SetProjection(g.crs_wkt)
        gdal.RasterizeLayer(rds, [1], lyr, burn_values=[1])
        mask = rds.GetRasterBand(1).ReadAsArray().astype(bool)
        rds, vds = None, None
        if not mask.any():
            raise ValueError(self._t("A vágópoligon kisebb egy pixelnél, válassz finomabb felbontást.",
                                     "The clip polygon is smaller than one pixel, use a finer resolution."))
        return mask

    @staticmethod
    def _percentiles(arr):
        v = arr[np.isfinite(arr)]
        if v.size == 0:
            return None, None
        if v.size > 2_000_000:
            v = v[:: v.size // 2_000_000 + 1]
        p2, p98 = np.percentile(v, [2, 98])
        return float(p2), float(p98)

    def _emit(self, outputs, prefix, d, arrays, descriptions, meta):
        if any(a is None for a in arrays):
            self.log(self._t(f"  {d['id']}: hiányzó sáv, kihagyva",
                             f"  {d['id']}: missing band, skipped"))
            return
        if self.inside is not None:
            arrays = [np.where(self.inside, a, np.nan).astype(np.float32) for a in arrays]
            valid = np.isfinite(arrays[0])[self.inside].mean() * 100.0
        else:
            valid = np.isfinite(arrays[0]).mean() * 100.0
        if valid == 0:
            self.log(self._t(f"  {d['id']}: nincs érvényes pixel (felhő vagy lefedetlen terület)",
                             f"  {d['id']}: no valid pixels (clouds or no coverage)"))
            return
        meta = dict(meta, index=d["id"], formula=d["formula"], valid_percent=f"{valid:.1f}")
        path = self._write(f"{prefix}_{d['id']}", arrays, descriptions, meta)
        p2, p98 = self._percentiles(arrays[0]) if len(arrays) == 1 else (None, None)
        vmin = vmax = None
        if len(arrays) == 1:
            fin = arrays[0][np.isfinite(arrays[0])]
            if fin.size:
                vmin, vmax = float(fin.min()), float(fin.max())
        out = {"path": path, "id": d["id"], "kind": d["kind"],
               "p2": p2, "p98": p98, "min": vmin, "max": vmax, "valid": valid,
               "name": os.path.splitext(os.path.basename(path))[0]}
        if "ramp" in d:
            out["ramp"], out["invert"] = d["ramp"], d.get("invert", False)
        outputs.append(out)
        self.log(f"  {d['id']} → {os.path.basename(path)} ({valid:.0f}% "
                 + self._t("érvényes)", "valid)"))

    def _band_name(self, b):
        keys = [k for k in catalog.band_assets(self.job["sensor"], b) if k.lower() != b]
        return f"{b} ({'/'.join(keys)})" if keys else b

    def _outputs_for(self, outputs, prefix, sel, bands, lst, meta, bt=None):
        for d in sel:
            self._check()
            if d["kind"] == "index":
                if all(bands.get(b) is not None for b in d["req"]):
                    arr = compute_index(d["id"], bands)
                else:
                    arr = None
                self._emit(outputs, prefix, d, [arr], [d["id"]], meta)
            elif d["kind"] == "lst":
                if lst is None:
                    self.log(self._t("  LST: ehhez a felvételhez nincs termális sáv",
                                     "  LST: no thermal band for this acquisition"))
                    continue
                self._emit(outputs, prefix, d, [lst], ["LST_C"], meta)
            elif d["kind"] == "rgb":
                arrs = [bands.get(b) for b in d["bands"]]
                self._emit(outputs, prefix, d, arrs, d["bands"], meta)
        # individually selected bands
        chosen = list(self.out_bands)
        arrs = [bands.get(b) for b in chosen]
        names = [self._band_name(b) for b in chosen]
        if self.want_bt:
            if bt is None:
                self.log(self._t("  BT: ehhez a felvételhez nincs termális sáv",
                                 "  BT: no thermal band for this acquisition"))
            else:
                chosen.append("bt")
                arrs.append(bt)
                names.append(self._band_name("bt"))
        if not chosen:
            return
        formula = "reflectance = scale * DN + offset; BT [deg C] = K2 / ln(K1 / L + 1) - 273.15"
        if self.job.get("bands_separate") or len(chosen) == 1:
            for b, a, n in zip(chosen, arrs, names):
                keys = catalog.band_assets(self.job["sensor"], b)
                code = keys[0] if (len(keys) == 1 and re.match(r"^B\d", keys[0])) else b.upper()
                d = {"id": code, "kind": "band", "formula": formula}
                if b == "bt":
                    d.update(kind="lst", ramp="Spectral", invert=True)
                self._emit(outputs, prefix, d, [a], [n], meta)
        else:
            d = {"id": "BANDS", "kind": "stack", "formula": formula}
            self._emit(outputs, prefix, d, arrs, names, meta)

    # -- main -------------------------------------------------------------
    def run(self):
        _set_gdal_options()
        job = self.job
        g = self.grid
        if g.pixels > MAX_PIXELS:
            raise ValueError(self._t(
                f"A kimenet túl nagy ({g.width} × {g.height} pixel). Válassz kisebb területet vagy durvább felbontást.",
                f"Output too large ({g.width} × {g.height} pixels). Use a smaller area or a coarser resolution."))
        os.makedirs(job["out_dir"], exist_ok=True)
        self.inside = self._clip_mask()
        if self.inside is not None:
            self.log(self._t(
                f"Kivágás: {job.get('clip_name')} ({job.get('clip_count')} elem, {int(self.inside.sum())} pixel)",
                f"Clip: {job.get('clip_name')} ({job.get('clip_count')} features, {int(self.inside.sum())} pixels)"))
        sel, band_list, want_lst = self._plan()
        groups = job["groups"]
        n_items = sum(len(gr["items"]) for gr in groups)
        n_reads = (len(band_list) + (1 if job.get("mask", True) else 0)
                   + (6 if want_lst else 0) + (1 if self.want_bt else 0))
        self._steps_total = max(1, n_items * n_reads)
        self.log(self._t(f"Rács: {g.width} × {g.height} pixel, {g.res:g} egység/pixel",
                         f"Grid: {g.width} × {g.height} pixels, {g.res:g} units/pixel"))
        outputs = []
        sensor_short = catalog.PROFILES[catalog.SENSORS[job["sensor"]]["collections"][0]]["short"]
        base_meta = {
            "software": "SatIndex QGIS plugin",
            "source": "Microsoft Planetary Computer STAC",
            "created": datetime.now().isoformat(timespec="seconds"),
            "cloud_mask": job.get("mask", True),
            "water_mask": job.get("water", False),
        }
        if job["mode"] == "each":
            for gr in groups:
                self._check()
                label = f"{gr['date']} {catalog.platform_short(gr['platform'])}"
                self.log(self._t(f"Feldolgozás: {label}", f"Processing: {label}"))
                cache = {}
                bands = {b: self._group_band(gr, b, cache) for b in band_list}
                lst = self._group_lst(gr, cache) if want_lst else None
                bt = self._group_bt(gr, cache) if self.want_bt else None
                prefix = f"{sensor_short}_{gr['date'].replace('-', '')}_{catalog.platform_short(gr['platform'])}"
                meta = dict(base_meta, date=gr["date"], platform=gr["platform"],
                            items=",".join(i["id"] for i in gr["items"]))
                self._outputs_for(outputs, prefix, sel, bands, lst, meta, bt)
                cache.clear()
        else:
            need = len(groups) * g.pixels * 4
            if need > MAX_STACK_BYTES:
                raise ValueError(self._t(
                    f"A medián kompozithoz kb. {need / 1e9:.1f} GB memória kellene. Válassz kevesebb dátumot, kisebb területet vagy durvább felbontást.",
                    f"The median composite would need about {need / 1e9:.1f} GB of memory. Select fewer dates, a smaller area or a coarser resolution."))
            dates = sorted(gr["date"] for gr in groups)
            self.log(self._t(f"Medián kompozit {len(groups)} felvételből ({dates[0]} – {dates[-1]})",
                             f"Median composite of {len(groups)} acquisitions ({dates[0]} – {dates[-1]})"))
            bands = {}
            for b in band_list:
                self._check()
                self.log(self._t(f"  sáv: {b}", f"  band: {b}"))
                stack = [self._group_band(gr, b) for gr in groups]
                stack = [s for s in stack if s is not None]
                bands[b] = self._median(stack)
            lst = None
            if want_lst:
                self.log(self._t("  felszínhőmérséklet felvételenként", "  land surface temperature per acquisition"))
                stack = [self._group_lst(gr) for gr in groups]
                stack = [s for s in stack if s is not None]
                lst = self._median(stack) if stack else None
            bt = None
            if self.want_bt:
                stack = [self._group_bt(gr) for gr in groups]
                stack = [s for s in stack if s is not None]
                bt = self._median(stack) if stack else None
            prefix = f"{sensor_short}_median_{dates[0].replace('-', '')}_{dates[-1].replace('-', '')}_n{len(groups)}"
            meta = dict(base_meta, composite="median", dates=",".join(dates),
                        items=",".join(i["id"] for gr in groups for i in gr["items"]))
            self._outputs_for(outputs, prefix, sel, bands, lst, meta, bt)
        self._write_info(outputs, sel)
        self.progress(100.0)
        return outputs

    @staticmethod
    def _median(stack):
        if not stack:
            return None
        if len(stack) == 1:
            return stack[0]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            return np.nanmedian(np.stack(stack), axis=0).astype(np.float32)

    def _write_info(self, outputs, sel):
        if self.out_bands or self.want_bt:
            sel = sel + [{"id": "BANDS", "kind": "stack", "formula":
                          ", ".join(self._band_name(b) for b in self.out_bands
                                    + (["bt"] if self.want_bt else []))}]
        if not outputs:
            return
        job = self.job
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(job["out_dir"], f"satindex_{stamp}_info.txt")
        L = []
        L.append("SatIndex – " + self._t("futtatási napló", "run log"))
        L.append(self._t("Forrás", "Source") + " = Microsoft Planetary Computer STAC")
        L.append(self._t("Szenzor", "Sensor") + f" = {job['sensor']} "
                 f"({', '.join(catalog.SENSORS[job['sensor']]['collections'])})")
        L.append(self._t("Mód", "Mode") + f" = {job['mode']}")
        L.append(self._t("Felhőmaszk", "Cloud mask") + f" = {job.get('mask', True)}, "
                 + self._t("hó", "snow") + f" = {job.get('snow', False)}")
        L.append(self._t("Vízmaszk", "Water mask") + f" = {job.get('water', False)}")
        L.append(self._t("Felbontás", "Resolution") + f" = {self.grid.res:g}")
        L.append(self._t("Kiterjedés", "Extent") + f" = {self.grid.bounds}")
        if job.get("clip_wkt"):
            L.append(self._t("Kivágás", "Clip") + f" = {job.get('clip_name')} "
                     f"({job.get('clip_count')} " + self._t("elem", "features") + ")")
        L.append("")
        L.append(self._t("Felvételek (STAC item azonosítók)", "Acquisitions (STAC item ids)") + ":")
        for gr in job["groups"]:
            L.append(f"  {gr['date']} {gr['platform']}: " + ", ".join(i["id"] for i in gr["items"]))
        L.append("")
        L.append(self._t("Képletek", "Formulas") + ":")
        for d in sel:
            L.append(f"  {d['id']}: {d['formula']}")
        if any(d["kind"] == "lst" for d in sel):
            m = job.get("lst_method", "rte")
            if m == "usgs":
                L.append(self._t(
                    "  LST: a Landsat Collection 2 Level-2 felszínhőmérséklet sávja (USGS), °C-ra átváltva",
                    "  LST: Landsat Collection 2 Level-2 surface temperature band (USGS), converted to °C"))
            elif m == "rte":
                L.append(self._t(
                    "  LST: radiatív transzfer egyenlet, L_s = (L_TOA - L_up - tau*(1-eps)*L_down) / (tau*eps), "
                    "Ts = K2 / ln(K1/L_s + 1). A légköri paraméterek (tau, L_up, L_down) a Landsat C2 L2 "
                    "segédsávjaiból, az emisszivitás NDVI-küszöb módszerrel (Sobrino et al. 2004). "
                    "HLS esetén egycsatornás módszer légköri korrekció nélkül.",
                    "  LST: radiative transfer equation, L_s = (L_TOA - L_up - tau*(1-eps)*L_down) / (tau*eps), "
                    "Ts = K2 / ln(K1/L_s + 1). Atmospheric parameters (tau, L_up, L_down) from the Landsat C2 L2 "
                    "auxiliary bands, emissivity with the NDVI threshold method (Sobrino et al. 2004). "
                    "For HLS the single channel method without atmospheric correction is used."))
            else:
                L.append(self._t(
                    "  LST: fényességi hőmérséklet + NDVI-emisszivitás, egycsatornás képlet, légköri korrekció nélkül "
                    "(nyáron jellemzően több fokkal alulbecsül)",
                    "  LST: brightness temperature + NDVI emissivity, single channel formula, no atmospheric "
                    "correction (typically underestimates by several degrees in summer)"))
        L.append("")
        L.append(self._t("Kimenetek", "Outputs") + ":")
        for o in outputs:
            L.append(f"  {os.path.basename(o['path'])}  ({o['valid']:.0f}% "
                     + self._t("érvényes", "valid") + ")")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(L) + "\n")
