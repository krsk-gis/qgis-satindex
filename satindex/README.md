# SatIndex

QGIS plugin for free satellite imagery and locally computed spectral indices.
Magyar leírás lent.

## English

SatIndex searches the Microsoft Planetary Computer STAC catalogue (no account or API key),
reads only your area of interest from the cloud optimised GeoTIFF bands with GDAL, and
computes the outputs on your own computer.

**Sensors.** Sentinel-2 L2A (10 m), Landsat 4–9 Collection 2 Level-2 (30 m),
HLS harmonized Landsat + Sentinel-2 (30 m), MODIS Terra/Aqua 8-day surface reflectance
(500 m and 250 m).

**Outputs.** NDVI, EVI, SAVI, NDRE, NDWI, MNDWI, NDMI, NBR, NDBI, BSI, land surface
temperature (°C), true and false colour composites, and any individual bands
(surface reflectance, brightness temperature) as one multiband file or one file per band.

**Workflow.**
1. Choose a sensor, a period and the maximum cloud cover.
2. Set the area (map canvas, layer extent or draw a rectangle) and press *Search*.
3. Tick the acquisitions in the table (*Best 5* picks the most complete, least cloudy ones).
4. Choose separate outputs per date or a median composite, the indices and bands,
   the CRS, the resolution and the output folder, then *Start computation*.

Cloud masking uses SCL (Sentinel-2), QA_PIXEL (Landsat), Fmask (HLS) or the MODIS state band.
Adjacent tiles of the same overpass are mosaicked automatically. Every run writes a
`satindex_*_info.txt` with the STAC item ids and formulas used, so the result is reproducible.

**LST methods (Landsat).**
*Radiative transfer equation* (default): TOA radiance corrected with the atmospheric
transmittance, upwelling and downwelling radiance of the Landsat L2 auxiliary bands, and an
NDVI threshold emissivity (Sobrino et al. 2004).
*Single channel*: brightness temperature and NDVI emissivity without atmospheric correction
(the only option for HLS, underestimates in summer).
*USGS product*: the ready made ST_B10 band, for comparison.

No extra Python packages are needed (GDAL and numpy ship with QGIS).

## Magyar

A SatIndex a Microsoft Planetary Computer STAC katalógusában keres (fiók és API kulcs nélkül),
a felhőoptimalizált GeoTIFF sávokból GDAL-lal csak a vizsgálati területet olvassa be, és a
mutatókat a saját gépeden számolja ki.

**Szenzorok.** Sentinel-2 L2A (10 m), Landsat 4–9 C2 L2 (30 m), HLS harmonizált
Landsat + Sentinel-2 (30 m), MODIS Terra/Aqua 8 napos felszíni reflektancia (500 m és 250 m).

**Kimenetek.** NDVI, EVI, SAVI, NDRE, NDWI, MNDWI, NDMI, NBR, NDBI, BSI, felszínhőmérséklet
(°C), valós és hamisszínes kompozit, valamint tetszőlegesen kiválasztott egyedi sávok
(felszíni reflektancia, fényességi hőmérséklet) egy többsávos fájlban vagy sávonként külön.

**Menete.**
1. Szenzor, időszak és maximális felhőborítottság kiválasztása.
2. Terület megadása (térképnézet, réteg kiterjedése vagy rajzolás), majd *Keresés*.
3. A táblázatban a felvételek kipipálása (a *Legjobb 5* a legteljesebb, legkevésbé felhős felvételeket jelöli ki).
4. Külön kimenet dátumonként vagy medián kompozit, mutatók, sávok, vetület, felbontás és
   mappa megadása, majd *Számítás indítása*.

A felhőmaszk forrása Sentinel-2 esetén az SCL, Landsatnál a QA_PIXEL, HLS-nél az Fmask, MODIS-nál
a state sáv. Egy áthaladás szomszédos csempéit a plugin automatikusan mozaikolja. Minden futás
ír egy `satindex_*_info.txt` naplót a felhasznált STAC azonosítókkal és képletekkel.

Telepítés: QGIS → Bővítmények → Bővítmények kezelése és telepítése → Telepítés ZIP-ből.
