"""Hungarian / English user interface strings."""

STRINGS = {
    "title": ("SatIndex – műholdas mutatók", "SatIndex – satellite indices"),
    "source": ("Adatforrás", "Data source"),
    "sensor": ("Szenzor", "Sensor"),
    "sensor_s2": ("Sentinel-2 L2A (10 m, 2015–)", "Sentinel-2 L2A (10 m, 2015–)"),
    "sensor_landsat": ("Landsat 4–9 C2 L2 (30 m, 1982–)", "Landsat 4–9 C2 L2 (30 m, 1982–)"),
    "sensor_hls": ("HLS Landsat + Sentinel-2 harmonizált (30 m, 2013–)",
                   "HLS harmonized Landsat + Sentinel-2 (30 m, 2013–)"),
    "sensor_modis500": ("MODIS Terra/Aqua 8 napos (500 m, 2000–)",
                        "MODIS Terra/Aqua 8-day (500 m, 2000–)"),
    "sensor_modis250": ("MODIS Terra/Aqua 8 napos (250 m, csak vörös és NIR)",
                        "MODIS Terra/Aqua 8-day (250 m, red and NIR only)"),
    "area": ("Vizsgálati terület", "Area of interest"),
    "clip": ("Kivágás poligonnal", "Clip to polygon"),
    "clip_layer": ("Poligonréteg", "Polygon layer"),
    "clip_selected": ("Csak a kijelölt elemek", "Selected features only"),
    "clip_count": ("{n} elem", "{n} features"),
    "clip_no_layer": ("Nincs poligonréteg a projektben", "No polygon layer in the project"),
    "err_no_clip": ("A vágóréteg nem tartalmaz (kijelölt) poligont. Jelölj ki legalább egy elemet, vagy kapcsold ki a „Csak a kijelölt elemek” opciót.",
                    "The clip layer has no (selected) polygon. Select at least one feature or untick “Selected features only”."),
    "date_from": ("Kezdete", "From"),
    "date_to": ("Vége", "To"),
    "max_cloud": ("Max. felhőborítottság", "Max. cloud cover"),
    "search": ("Keresés", "Search"),
    "searching": ("Keresés folyamatban…", "Searching…"),
    "results": ("Talált felvételek", "Acquisitions found"),
    "col_date": ("Dátum", "Date"),
    "col_platform": ("Műhold", "Satellite"),
    "col_cloud": ("Felhő %", "Cloud %"),
    "col_cov": ("Lefedettség %", "Coverage %"),
    "col_tiles": ("Csempék", "Tiles"),
    "select_all": ("Mind", "All"),
    "select_none": ("Egyik sem", "None"),
    "select_best": ("Legjobb 5", "Best 5"),
    "calc": ("Számítás", "Computation"),
    "mode_each": ("Külön kimenet minden kiválasztott dátumra", "Separate output for each selected date"),
    "mode_median": ("Medián kompozit a kiválasztott dátumokból", "Median composite of the selected dates"),
    "mask": ("Felhő és árnyék maszkolása", "Mask clouds and shadows"),
    "snow": ("Hó és jég maszkolása", "Mask snow and ice"),
    "water": ("Vízfelületek maszkolása", "Mask water"),
    "water_tip": ("A szenzor saját minőségi sávja alapján (Sentinel-2 SCL, Landsat QA_PIXEL, HLS Fmask, "
                  "MODIS földfelszín/víz jelző). A vízpixelek nodata értéket kapnak.",
                  "From the sensor's own quality band (Sentinel-2 SCL, Landsat QA_PIXEL, HLS Fmask, "
                  "MODIS land/water flag). Water pixels become no data."),
    "scale": ("Színskála", "Colour scale"),
    "scale_percentile": ("Rétegenként, 2–98% percentilis levágással", "Per layer, 2–98% percentile cut"),
    "scale_shared": ("Közös skála az azonos mutatójú rétegeknek", "Shared scale for layers of the same index"),
    "scale_minmax": ("Rétegenként egyedi, teljes min–max", "Per layer, full min–max"),
    "scale_tip": ("Közös skálával a dátumok és kompozitok színei közvetlenül összehasonlíthatók. "
                  "A közös tartomány a rétegek legkisebb 2%-os és legnagyobb 98%-os percentilise.",
                  "With a shared scale the colours of different dates are directly comparable. "
                  "The shared range is the lowest 2nd and the highest 98th percentile of the layers."),
    "indices": ("Mutatók és kompozitok", "Indices and composites"),
    "bands": ("Sávok egyesével", "Individual bands"),
    "bands_separate": ("Minden sáv külön fájlba (különben egy többsávos fájl)",
                       "Each band in its own file (otherwise one multiband file)"),
    "lst_method": ("LST módszer", "LST method"),
    "lst_rte": ("Radiatív transzfer egyenlet + NDVI-emisszivitás", "Radiative transfer equation + NDVI emissivity"),
    "lst_mono": ("Egycsatornás, légköri korrekció nélkül", "Single channel, no atmospheric correction"),
    "lst_usgs": ("USGS felszínhőmérséklet termék (ST_B10)", "USGS surface temperature product (ST_B10)"),
    "lst_tip": (
        "Radiatív transzfer: a Landsat L2 légköri segédsávjaival (áteresztés, fel- és lefelé irányuló sugárzás) "
        "korrigált, saját NDVI-alapú emisszivitással számolt LST.\n"
        "Egycsatornás: csak fényességi hőmérséklet és emisszivitás, nyáron több fokkal alulbecsül. HLS-nél ez az egyetlen lehetőség.\n"
        "USGS termék: a kész Landsat ST sáv, összehasonlításhoz.",
        "Radiative transfer: LST corrected with the Landsat L2 atmospheric auxiliary bands (transmittance, up and "
        "downwelling radiance) and our own NDVI based emissivity.\n"
        "Single channel: brightness temperature and emissivity only, underestimates by several degrees in summer. "
        "The only option for HLS.\nUSGS product: the ready made Landsat ST band, for comparison."),
    "output": ("Kimenet", "Output"),
    "crs": ("Vetület", "CRS"),
    "res": ("Felbontás", "Resolution"),
    "native": ("Natív", "Native"),
    "folder": ("Mappa", "Folder"),
    "load": ("Eredmények betöltése a projektbe", "Load results into the project"),
    "run": ("Számítás indítása", "Start computation"),
    "cancel": ("Megszakítás", "Cancel"),
    "close": ("Bezárás", "Close"),
    "log": ("Napló", "Log"),
    "px_estimate": ("Kimenet: {w} × {h} pixel", "Output: {w} × {h} pixels"),
    "px_too_big": ("Túl nagy, válassz durvább felbontást vagy kisebb területet",
                   "Too large, use a coarser resolution or a smaller area"),
    "unavailable": ("Ennél a szenzornál nem elérhető", "Not available for this sensor"),
    "err_no_extent": ("Adj meg vizsgálati területet.", "Set an area of interest."),
    "err_dates": ("A kezdő dátum későbbi, mint a záró dátum.", "The start date is after the end date."),
    "err_no_sel": ("Jelölj ki legalább egy felvételt a táblázatban.", "Select at least one acquisition in the table."),
    "err_no_idx": ("Jelölj ki legalább egy mutatót vagy sávot.", "Select at least one index or band."),
    "err_no_folder": ("Adj meg kimeneti mappát.", "Choose an output folder."),
    "found": ("{n} felvétel ({items} STAC elem).", "{n} acquisitions ({items} STAC items)."),
    "none_found": ("Nincs találat. Próbálj hosszabb időszakot vagy nagyobb felhőlimitet.",
                   "Nothing found. Try a longer period or a higher cloud limit."),
    "done": ("Kész, {n} réteg készült.", "Done, {n} layers created."),
    "cancelled": ("Megszakítva.", "Cancelled."),
    "error": ("Hiba", "Error"),
    "cloud_note": ("A felhő % a teljes csempére vonatkozik, nem csak a területre.",
                   "Cloud % refers to the whole tile, not only to the area."),
    "group_prefix": ("SatIndex", "SatIndex"),
    "geo_res": ("fok", "degrees"),
    "m_res": ("m", "m"),
}


class Tr:
    def __init__(self, lang="hu"):
        self.lang = lang

    def __call__(self, key, **kw):
        hu, en = STRINGS[key]
        s = hu if self.lang == "hu" else en
        return s.format(**kw) if kw else s
