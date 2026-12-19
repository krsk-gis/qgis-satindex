<p align="center"><img src="docs/logo.png" width="120" alt="SatIndex"></p>

# SatIndex for QGIS

Search free satellite imagery and compute spectral indices on your own computer.
[Magyar leírás lent.](#magyarul)

SatIndex searches the [Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/) STAC catalogue
(no account or API key), reads only the area of interest from the cloud optimised GeoTIFF bands with GDAL,
and computes the outputs locally. Nothing ready made is downloaded except the raw bands.

![SatIndex dialog](docs/screenshot_en.png)

## Data

| Sensor | Collection | Resolution | From |
|---|---|---|---|
| Sentinel-2 L2A | `sentinel-2-l2a` | 10 m | 2015 |
| Landsat 4–9 Collection 2 Level-2 | `landsat-c2-l2` | 30 m | 1982 |
| HLS harmonized Landsat + Sentinel-2 | `hls2-l30`, `hls2-s30` | 30 m | 2013 |
| MODIS Terra/Aqua 8-day surface reflectance | `modis-09A1-061`, `modis-09Q1-061` | 500 m, 250 m | 2000 |

## Outputs

* Indices: NDVI, EVI, SAVI, NDRE, NDWI, MNDWI, NDMI, NBR, NDBI, BSI
* Land surface temperature in °C (Landsat, HLS L30)
* True colour and colour infrared composites
* Individually selected bands (surface reflectance, brightness temperature), as one multiband file or one file per band
* One output per acquisition date, or a median composite of the selected dates
* Any CRS and resolution, Float32 GeoTIFF, styled layers loaded into the project
* Clipping to a polygon layer, to all features or only to the selected ones (e.g. one settlement selected on a municipality layer)
* A `satindex_*_info.txt` log with the STAC item ids and formulas of every run

Cloud masking, and optional water masking, use SCL (Sentinel-2), QA_PIXEL (Landsat), Fmask (HLS) or the MODIS state band.
The colour scale of the loaded layers can be set per layer (2–98% percentile cut or full min–max) or shared by all layers of the same index, so that dates are directly comparable.
Adjacent tiles of one overpass are mosaicked automatically.

### Land surface temperature

* **Radiative transfer equation** (default for Landsat). TOA radiance corrected with the atmospheric
  transmittance, upwelling and downwelling radiance of the Landsat L2 auxiliary bands, emissivity from the
  NDVI threshold method (Sobrino et al. 2004).
* **Single channel.** Brightness temperature and NDVI emissivity without atmospheric correction.
  The only option for HLS, underestimates by several degrees in summer.
* **USGS product.** The ready made Landsat ST_B10 band, for comparison.

## Installation

Download the ZIP of the latest [release](https://github.com/krsk-gis/qgis-satindex/releases) and use
*Plugins → Manage and Install Plugins → Install from ZIP*. QGIS 3.22 or newer, Qt5 or Qt6.
No extra Python packages are needed.

## Usage

1. Choose a sensor, a period and the maximum cloud cover.
2. Set the area of interest (map canvas, layer extent or draw a rectangle), or tick **Clip to polygon** and pick a polygon layer (all or only selected features), then press **Search**.
3. Tick acquisitions in the table. **Best 5** picks the most complete and least cloudy ones.
4. Choose indices and bands, single dates or median composite, CRS, resolution and output folder,
   then **Start computation**.

The interface language follows QGIS (Hungarian or English).

## Magyarul

A SatIndex a Microsoft Planetary Computer STAC katalógusában keres (fiók és API kulcs nélkül), a felhőoptimalizált
GeoTIFF sávokból GDAL-lal csak a vizsgálati területet olvassa be, és a mutatókat a saját gépeden számolja ki.

![SatIndex ablak](docs/screenshot_hu.png)

* Sentinel-2, Landsat 4–9, HLS és MODIS felvételek keresése terület, időszak és felhőborítottság szerint
* NDVI, EVI, SAVI, NDRE, NDWI, MNDWI, NDMI, NBR, NDBI, BSI és felszínhőmérséklet helyi számítása
* Valós és hamisszínes kompozit, egyesével kiválasztható sávok
* Külön kimenet dátumonként vagy medián kompozit, felhő-, árnyék- és igény szerint vízmaszkolás
* Színskála rétegenként (percentilis levágással vagy teljes min–max) vagy közösen az azonos mutatójú rétegeknek
* Tetszőleges vetület (pl. EOV) és felbontás, a futás adatait rögzítő naplófájl
* Kivágás poligonréteggel, az összes vagy csak a kijelölt elemekkel (pl. egy településhatár-rétegen kijelölt település)

Telepítés a legfrissebb [kiadás](https://github.com/krsk-gis/qgis-satindex/releases) ZIP-jéből a
*Bővítmények → Bővítmények kezelése és telepítése → Telepítés ZIP-ből* menüponttal.
A felület nyelve a QGIS nyelvét követi.

## License

GNU General Public License v2.0 or later. Imagery: Copernicus Sentinel data (ESA), Landsat and HLS (USGS, NASA),
MODIS (NASA), served by Microsoft Planetary Computer under the respective data licenses.

Author: Olivér Kriska, Department of Human Geography, University of Szeged
