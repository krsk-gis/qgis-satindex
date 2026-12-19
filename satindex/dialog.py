"""Main dialog of the SatIndex plugin."""
import os
from datetime import datetime

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem,
                       QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry,
                       QgsMapLayerProxyModel, QgsProject, QgsRasterLayer, QgsRectangle)
from qgis.gui import (QgsExtentGroupBox, QgsFileWidget, QgsMapLayerComboBox,
                      QgsProjectionSelectionWidget)
from qgis.PyQt.QtCore import QDate, QSettings, Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox,
                                 QDateEdit, QDialog, QDoubleSpinBox, QFormLayout,
                                 QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                                 QLabel, QMessageBox, QPlainTextEdit, QProgressBar,
                                 QPushButton, QRadioButton, QSpinBox, QTableWidget,
                                 QTableWidgetItem, QVBoxLayout, QWidget)

from . import catalog
from .engine import MAX_PIXELS
from .i18n import Tr
from .indices import BAND_LABELS, INDICES, STACK_ORDER
from .styling import apply_gray, apply_style
from .tasks import ComputeTask, SearchTask

SETTINGS = "SatIndex/"
SENSOR_KEYS = list(catalog.SENSORS.keys())


def _enum(owner, name, scoped):
    val = getattr(owner, name, None)
    if val is not None:
        return val
    obj = owner
    for part in scoped.split("."):
        obj = getattr(obj, part)
    return obj


USER_ROLE = _enum(Qt, "UserRole", "ItemDataRole.UserRole")
DISPLAY_ROLE = _enum(Qt, "DisplayRole", "ItemDataRole.DisplayRole")
CHECKED = _enum(Qt, "Checked", "CheckState.Checked")
UNCHECKED = _enum(Qt, "Unchecked", "CheckState.Unchecked")
ITEM_CHECKABLE = _enum(Qt, "ItemIsUserCheckable", "ItemFlag.ItemIsUserCheckable")
ITEM_ENABLED = _enum(Qt, "ItemIsEnabled", "ItemFlag.ItemIsEnabled")
ITEM_SELECTABLE = _enum(Qt, "ItemIsSelectable", "ItemFlag.ItemIsSelectable")
ALIGN_RIGHT = _enum(Qt, "AlignRight", "AlignmentFlag.AlignRight")
ALIGN_VCENTER = _enum(Qt, "AlignVCenter", "AlignmentFlag.AlignVCenter")
SORT_DESC = _enum(Qt, "DescendingOrder", "SortOrder.DescendingOrder")


def qgis_language():
    """'hu' when the QGIS user interface is Hungarian, otherwise 'en'."""
    try:
        loc = QgsApplication.locale() or ""
    except Exception:  # noqa: BLE001
        loc = ""
    if not loc:
        s = QSettings()
        loc = str(s.value("locale/userLocale", "") or "")
    return "hu" if loc.lower().startswith("hu") else "en"


class NumItem(QTableWidgetItem):
    """Table item that sorts numerically and shows a dash for missing values."""

    def __init__(self, value, fmt="{:.0f}"):
        super().__init__("–" if value is None else fmt.format(value))
        self.value = -1.0 if value is None else float(value)
        self.setTextAlignment(ALIGN_RIGHT | ALIGN_VCENTER)

    def __lt__(self, other):
        if isinstance(other, NumItem):
            return self.value < other.value
        return super().__lt__(other)


class SatIndexDialog(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.tr_ = Tr(qgis_language())
        self.groups = []
        self.search_task = None
        self.compute_task = None
        self._build()
        self._restore()
        self._sensor_changed()
        self.retranslate()
        self._clip_layer_changed(self.cmb_clip.currentLayer())
        self.resize(1080, 860)
        self.setWindowIcon(QIcon(os.path.join(os.path.dirname(__file__), "icon.svg")))

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = QVBoxLayout(self)

        cols = QHBoxLayout()
        root.addLayout(cols, 1)
        left = QVBoxLayout()
        right = QVBoxLayout()
        lw, rw = QWidget(), QWidget()
        lw.setLayout(left)
        rw.setLayout(right)
        cols.addWidget(lw, 11)
        cols.addWidget(rw, 10)

        # --- source
        self.grp_source = QGroupBox()
        f = QFormLayout(self.grp_source)
        self.cmb_sensor = QComboBox()
        for k in SENSOR_KEYS:
            self.cmb_sensor.addItem(k, k)
        self.cmb_sensor.currentIndexChanged.connect(self._sensor_changed)
        self.lbl_sensor = QLabel()
        f.addRow(self.lbl_sensor, self.cmb_sensor)
        drow = QHBoxLayout()
        self.date_from = QDateEdit()
        self.date_to = QDateEdit()
        for de in (self.date_from, self.date_to):
            de.setCalendarPopup(True)
            de.setDisplayFormat("yyyy-MM-dd")
        self.lbl_from, self.lbl_to = QLabel(), QLabel()
        drow.addWidget(self.lbl_from)
        drow.addWidget(self.date_from)
        drow.addSpacing(12)
        drow.addWidget(self.lbl_to)
        drow.addWidget(self.date_to)
        drow.addStretch(1)
        self.lbl_dates = QLabel()
        f.addRow(drow)
        self.spn_cloud = QSpinBox()
        self.spn_cloud.setRange(0, 100)
        self.spn_cloud.setSuffix(" %")
        self.lbl_cloud = QLabel()
        f.addRow(self.lbl_cloud, self.spn_cloud)
        left.addWidget(self.grp_source)

        # --- area
        self.extent_box = QgsExtentGroupBox()
        self.extent_box.setCheckable(False)
        crs = self.canvas.mapSettings().destinationCrs()
        self.extent_box.setOriginalExtent(self.canvas.extent(), crs)
        self.extent_box.setCurrentExtent(self.canvas.extent(), crs)
        self.extent_box.setOutputCrs(crs)
        self.extent_box.setMapCanvas(self.canvas)
        self.extent_box.extentChanged.connect(self._update_estimate)
        left.addWidget(self.extent_box)

        # --- clip polygon
        self.grp_clip = QGroupBox()
        self.grp_clip.setCheckable(True)
        self.grp_clip.setChecked(False)
        clf = QFormLayout(self.grp_clip)
        self.cmb_clip = QgsMapLayerComboBox()
        try:
            poly_filter = QgsMapLayerProxyModel.PolygonLayer
        except AttributeError:
            from qgis.core import Qgis
            poly_filter = Qgis.LayerFilter.PolygonLayer
        self.cmb_clip.setFilters(poly_filter)
        self.lbl_clip_layer = QLabel()
        clf.addRow(self.lbl_clip_layer, self.cmb_clip)
        crow = QHBoxLayout()
        self.chk_clip_sel = QCheckBox()
        self.chk_clip_sel.setChecked(True)
        self.lbl_clip_info = QLabel()
        self.lbl_clip_info.setStyleSheet("color: gray;")
        crow.addWidget(self.chk_clip_sel)
        crow.addStretch(1)
        crow.addWidget(self.lbl_clip_info)
        clf.addRow(crow)
        self._clip_layer = None
        self.grp_clip.toggled.connect(self._clip_changed)
        self.cmb_clip.layerChanged.connect(self._clip_layer_changed)
        self.chk_clip_sel.toggled.connect(self._clip_changed)
        left.addWidget(self.grp_clip)

        srow = QHBoxLayout()
        self.btn_search = QPushButton()
        self.btn_search.clicked.connect(self._search)
        self.lbl_status = QLabel()
        self.lbl_status.setWordWrap(True)
        srow.addWidget(self.btn_search)
        srow.addWidget(self.lbl_status, 1)
        left.addLayout(srow)

        # --- results
        self.grp_results = QGroupBox()
        rl = QVBoxLayout(self.grp_results)
        self.table = QTableWidget(0, 5)
        self.table.setSelectionBehavior(_enum(QAbstractItemView, "SelectRows", "SelectionBehavior.SelectRows"))
        self.table.setEditTriggers(_enum(QAbstractItemView, "NoEditTriggers", "EditTrigger.NoEditTriggers"))
        self.table.verticalHeader().setVisible(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(_enum(QHeaderView, "ResizeToContents", "ResizeMode.ResizeToContents"))
        hh.setStretchLastSection(True)
        self.table.cellDoubleClicked.connect(self._toggle_row)
        rl.addWidget(self.table, 1)
        brow = QHBoxLayout()
        self.btn_all, self.btn_none, self.btn_best = QPushButton(), QPushButton(), QPushButton()
        self.btn_all.clicked.connect(lambda: self._check_all(True))
        self.btn_none.clicked.connect(lambda: self._check_all(False))
        self.btn_best.clicked.connect(self._check_best)
        for b in (self.btn_all, self.btn_none, self.btn_best):
            brow.addWidget(b)
        brow.addStretch(1)
        rl.addLayout(brow)
        self.lbl_cloud_note = QLabel()
        self.lbl_cloud_note.setWordWrap(True)
        self.lbl_cloud_note.setStyleSheet("color: gray;")
        rl.addWidget(self.lbl_cloud_note)
        left.addWidget(self.grp_results, 1)

        # --- computation
        self.grp_calc = QGroupBox()
        cl = QVBoxLayout(self.grp_calc)
        self.rb_each, self.rb_median = QRadioButton(), QRadioButton()
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.rb_each)
        self.mode_group.addButton(self.rb_median)
        self.rb_each.setChecked(True)
        cl.addWidget(self.rb_each)
        cl.addWidget(self.rb_median)
        mrow = QHBoxLayout()
        self.chk_mask, self.chk_snow, self.chk_water = QCheckBox(), QCheckBox(), QCheckBox()
        self.chk_mask.setChecked(True)
        mrow.addWidget(self.chk_mask)
        mrow.addWidget(self.chk_snow)
        mrow.addWidget(self.chk_water)
        mrow.addStretch(1)
        cl.addLayout(mrow)
        self.grp_idx = QGroupBox()
        gl = QGridLayout(self.grp_idx)
        self.idx_checks = {}
        for i, d in enumerate(INDICES):
            cb = QCheckBox(d["id"])
            cb.toggled.connect(self._indices_changed)
            self.idx_checks[d["id"]] = cb
            gl.addWidget(cb, i // 3, i % 3)
        cl.addWidget(self.grp_idx)
        self.grp_bands = QGroupBox()
        bl = QGridLayout(self.grp_bands)
        self.band_checks = {}
        for i, b in enumerate(STACK_ORDER + ["bt"]):
            cb = QCheckBox(b)
            self.band_checks[b] = cb
            bl.addWidget(cb, i // 3, i % 3)
        self.chk_separate = QCheckBox()
        bl.addWidget(self.chk_separate, (len(STACK_ORDER) + 1) // 3 + 1, 0, 1, 3)
        cl.addWidget(self.grp_bands)
        lrow = QHBoxLayout()
        self.lbl_lst = QLabel()
        self.cmb_lst = QComboBox()
        lrow.addWidget(self.lbl_lst)
        lrow.addWidget(self.cmb_lst, 1)
        self.lst_row = QWidget()
        self.lst_row.setLayout(lrow)
        lrow.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.lst_row)
        right.addWidget(self.grp_calc)

        # --- output
        self.grp_out = QGroupBox()
        of = QFormLayout(self.grp_out)
        self.crs_widget = QgsProjectionSelectionWidget()
        pcrs = QgsProject.instance().crs()
        self.crs_widget.setCrs(pcrs if pcrs.isValid() else crs)
        self.crs_widget.crsChanged.connect(self._crs_changed)
        self.lbl_crs = QLabel()
        of.addRow(self.lbl_crs, self.crs_widget)
        rrow = QHBoxLayout()
        self.spn_res = QDoubleSpinBox()
        self.spn_res.setRange(0.000001, 100000)
        self.spn_res.valueChanged.connect(self._update_estimate)
        self.lbl_res_unit = QLabel()
        self.btn_native = QPushButton()
        self.btn_native.clicked.connect(self._set_native_res)
        rrow.addWidget(self.spn_res, 1)
        rrow.addWidget(self.lbl_res_unit)
        rrow.addWidget(self.btn_native)
        self.lbl_res = QLabel()
        of.addRow(self.lbl_res, rrow)
        self.lbl_estimate = QLabel()
        of.addRow("", self.lbl_estimate)
        self.file_widget = QgsFileWidget()
        self.file_widget.setStorageMode(_enum(QgsFileWidget, "GetDirectory", "StorageMode.GetDirectory"))
        self.lbl_folder = QLabel()
        of.addRow(self.lbl_folder, self.file_widget)
        self.lbl_scale = QLabel()
        self.cmb_scale = QComboBox()
        for k in ("percentile", "shared", "minmax"):
            self.cmb_scale.addItem(k, k)
        of.addRow(self.lbl_scale, self.cmb_scale)
        self.chk_load = QCheckBox()
        self.chk_load.setChecked(True)
        self.chk_load.toggled.connect(lambda on: self.cmb_scale.setEnabled(on))
        of.addRow("", self.chk_load)
        right.addWidget(self.grp_out)

        self.grp_log = QGroupBox()
        ll = QVBoxLayout(self.grp_log)
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumBlockCount(2000)
        ll.addWidget(self.txt_log)
        right.addWidget(self.grp_log, 1)

        # --- bottom
        bottom = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.btn_run = QPushButton()
        self.btn_run.clicked.connect(self._run)
        self.btn_cancel = QPushButton()
        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_cancel.setEnabled(False)
        self.btn_close = QPushButton()
        self.btn_close.clicked.connect(self.close)
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.btn_run)
        bottom.addWidget(self.btn_cancel)
        bottom.addWidget(self.btn_close)
        root.addLayout(bottom)

    def retranslate(self):
        t = self.tr_
        self.setWindowTitle(t("title"))
        self.grp_source.setTitle(t("source"))
        self.lbl_sensor.setText(t("sensor"))
        for i, k in enumerate(SENSOR_KEYS):
            self.cmb_sensor.setItemText(i, t("sensor_" + k))
        self.lbl_from.setText(t("date_from"))
        self.lbl_to.setText(t("date_to"))
        self.lbl_cloud.setText(t("max_cloud"))
        self.extent_box.setTitleBase(t("area"))
        self.grp_clip.setTitle(t("clip"))
        self.lbl_clip_layer.setText(t("clip_layer"))
        self.chk_clip_sel.setText(t("clip_selected"))
        self._clip_info()
        self.btn_search.setText(t("search"))
        self.grp_results.setTitle(t("results"))
        self.table.setHorizontalHeaderLabels([t("col_date"), t("col_platform"), t("col_cloud"),
                                              t("col_cov"), t("col_tiles")])
        self.btn_all.setText(t("select_all"))
        self.btn_none.setText(t("select_none"))
        self.btn_best.setText(t("select_best"))
        self.lbl_cloud_note.setText(t("cloud_note"))
        self.grp_calc.setTitle(t("calc"))
        self.rb_each.setText(t("mode_each"))
        self.rb_median.setText(t("mode_median"))
        self.chk_mask.setText(t("mask"))
        self.chk_snow.setText(t("snow"))
        self.chk_water.setText(t("water"))
        self.chk_water.setToolTip(t("water_tip"))
        self.lbl_scale.setText(t("scale"))
        for i in range(self.cmb_scale.count()):
            self.cmb_scale.setItemText(i, t("scale_" + self.cmb_scale.itemData(i)))
        self.cmb_scale.setToolTip(t("scale_tip"))
        self.grp_idx.setTitle(t("indices"))
        lang = t.lang
        self.grp_bands.setTitle(t("bands"))
        self.chk_separate.setText(t("bands_separate"))
        sensor = self._sensor()
        for b, cb in self.band_checks.items():
            keys = [k for k in catalog.band_assets(sensor, b) if k.lower() != b]
            label = BAND_LABELS[b][0 if lang == "hu" else 1]
            cb.setText(f"{label} ({'/'.join(keys)})" if keys else label)
            cb.setToolTip("" if cb.isEnabled() else t("unavailable"))
        for d in INDICES:
            cb = self.idx_checks[d["id"]]
            tip = f"<b>{d['id']}</b> – {d[lang]}<br><code>{d['formula']}</code>"
            if not cb.isEnabled():
                tip += f"<br><i>{t('unavailable')}</i>"
            cb.setToolTip(tip)
        self.lbl_lst.setText(t("lst_method"))
        self.cmb_lst.setToolTip(t("lst_tip"))
        for i in range(self.cmb_lst.count()):
            self.cmb_lst.setItemText(i, t("lst_" + self.cmb_lst.itemData(i)))
        self.grp_out.setTitle(t("output"))
        self.lbl_crs.setText(t("crs"))
        self.lbl_res.setText(t("res"))
        self.btn_native.setText(t("native"))
        self.lbl_folder.setText(t("folder"))
        self.chk_load.setText(t("load"))
        self.grp_log.setTitle(t("log"))
        self.btn_run.setText(t("run"))
        self.btn_cancel.setText(t("cancel"))
        self.btn_close.setText(t("close"))
        self._update_res_unit()
        self._update_estimate()

    # ------------------------------------------------------------ settings
    def _restore(self):
        s = QSettings()
        sensor = s.value(SETTINGS + "sensor", "s2")
        if sensor in SENSOR_KEYS:
            self.cmb_sensor.setCurrentIndex(SENSOR_KEYS.index(sensor))
        today = QDate.currentDate()
        d0 = QDate.fromString(str(s.value(SETTINGS + "date_from", "")), "yyyy-MM-dd")
        d1 = QDate.fromString(str(s.value(SETTINGS + "date_to", "")), "yyyy-MM-dd")
        self.date_from.setDate(d0 if d0.isValid() else today.addDays(-90))
        self.date_to.setDate(d1 if d1.isValid() else today)
        self.spn_cloud.setValue(int(s.value(SETTINGS + "cloud", 20)))
        sel = str(s.value(SETTINGS + "indices", "NDVI")).split(",")
        for k, cb in self.idx_checks.items():
            cb.setChecked(k in sel)
        bsel = str(s.value(SETTINGS + "bands", "")).split(",")
        for k, cb in self.band_checks.items():
            cb.setChecked(k in bsel)
        self.chk_separate.setChecked(str(s.value(SETTINGS + "bands_separate", "false")).lower() == "true")
        self.chk_mask.setChecked(str(s.value(SETTINGS + "mask", "true")).lower() == "true")
        self.chk_snow.setChecked(str(s.value(SETTINGS + "snow", "false")).lower() == "true")
        self.chk_water.setChecked(str(s.value(SETTINGS + "water", "false")).lower() == "true")
        idx = self.cmb_scale.findData(s.value(SETTINGS + "scale", "percentile"))
        self.cmb_scale.setCurrentIndex(max(0, idx))
        self.rb_median.setChecked(s.value(SETTINGS + "mode", "each") == "median")
        folder = s.value(SETTINGS + "folder", "") or os.path.join(os.path.expanduser("~"), "SatIndex")
        self.file_widget.setFilePath(folder)

    def _save(self):
        s = QSettings()
        s.setValue(SETTINGS + "sensor", self._sensor())
        s.setValue(SETTINGS + "date_from", self.date_from.date().toString("yyyy-MM-dd"))
        s.setValue(SETTINGS + "date_to", self.date_to.date().toString("yyyy-MM-dd"))
        s.setValue(SETTINGS + "cloud", self.spn_cloud.value())
        s.setValue(SETTINGS + "indices", ",".join(k for k, cb in self.idx_checks.items() if cb.isChecked()))
        s.setValue(SETTINGS + "bands", ",".join(k for k, cb in self.band_checks.items() if cb.isChecked()))
        s.setValue(SETTINGS + "bands_separate", "true" if self.chk_separate.isChecked() else "false")
        s.setValue(SETTINGS + "mask", "true" if self.chk_mask.isChecked() else "false")
        s.setValue(SETTINGS + "snow", "true" if self.chk_snow.isChecked() else "false")
        s.setValue(SETTINGS + "water", "true" if self.chk_water.isChecked() else "false")
        s.setValue(SETTINGS + "scale", self.cmb_scale.currentData())
        s.setValue(SETTINGS + "mode", "median" if self.rb_median.isChecked() else "each")
        s.setValue(SETTINGS + "folder", self.file_widget.filePath())

    # ------------------------------------------------------------- helpers
    def _sensor(self):
        return self.cmb_sensor.currentData()

    def _log(self, msg):
        self.txt_log.appendPlainText(msg)

    def _sensor_changed(self):
        sensor = self._sensor()
        common, thermal = catalog.sensor_bands(sensor)
        for d in INDICES:
            cb = self.idx_checks[d["id"]]
            if d.get("thermal"):
                ok = bool(thermal) and d["req"] <= common
            else:
                ok = d["req"] <= common
            cb.setEnabled(ok)
        for b, cb in self.band_checks.items():
            cb.setEnabled(catalog.sensor_has_bt(sensor) if b == "bt" else b in common)
        self.spn_cloud.setEnabled(catalog.SENSORS[sensor].get("cloud_filter", True))
        self.cmb_lst.clear()
        methods = ["rte", "mono", "usgs"] if "rad" in thermal else ["mono"]
        for m in methods:
            self.cmb_lst.addItem(self.tr_("lst_" + m), m)
        self.cmb_lst.setEnabled(len(methods) > 1)
        self._set_native_res()
        self.table.setRowCount(0)
        self.groups = []
        self.lbl_status.setText("")
        self._indices_changed()
        if hasattr(self, "grp_log"):
            self.retranslate()

    def _indices_changed(self):
        lst = self.idx_checks["LST"]
        self.lst_row.setVisible(lst.isEnabled() and lst.isChecked())

    def _out_crs(self):
        return self.crs_widget.crs()

    def _crs_changed(self):
        self._set_native_res()

    def _update_res_unit(self):
        geo = self._out_crs().isGeographic()
        self.lbl_res_unit.setText(self.tr_("geo_res") if geo else self.tr_("m_res"))
        self.spn_res.setDecimals(6 if geo else 1)

    def _set_native_res(self):
        res = catalog.sensor_native_res(self._sensor())
        if self._out_crs().isGeographic():
            self._update_res_unit()
            self.spn_res.setValue(res / 111320.0)
        else:
            self._update_res_unit()
            self.spn_res.setValue(res)
        self._update_estimate()

    # ---------------------------------------------------------------- clip
    def _clip_active(self):
        return self.grp_clip.isChecked() and self.cmb_clip.currentLayer() is not None

    def _clip_features(self, with_geometry=True):
        layer = self.cmb_clip.currentLayer()
        if layer is None:
            return []
        if self.chk_clip_sel.isChecked():
            return layer.selectedFeatures()
        req = QgsFeatureRequest()
        if not with_geometry:
            req.setNoAttributes()
        return list(layer.getFeatures(req))

    def _clip_count(self):
        layer = self.cmb_clip.currentLayer()
        if layer is None:
            return 0
        return layer.selectedFeatureCount() if self.chk_clip_sel.isChecked() else layer.featureCount()

    def _clip_bbox(self, dst_crs):
        """Bounding box of the clip features in dst_crs (None if none)."""
        layer = self.cmb_clip.currentLayer()
        if layer is None or self._clip_count() == 0:
            return None
        if self.chk_clip_sel.isChecked():
            rect = layer.boundingBoxOfSelected()
        else:
            rect = layer.extent()
        if rect is None or rect.isEmpty():
            return None
        if layer.crs() == dst_crs:
            return QgsRectangle(rect)
        ct = QgsCoordinateTransform(layer.crs(), dst_crs, QgsProject.instance())
        return ct.transformBoundingBox(rect)

    def _clip_geometry(self, dst_crs):
        """Dissolved clip geometry in dst_crs and the number of features."""
        layer = self.cmb_clip.currentLayer()
        feats = self._clip_features()
        ct = None
        if layer.crs() != dst_crs:
            ct = QgsCoordinateTransform(layer.crs(), dst_crs, QgsProject.instance())
        geoms = []
        for f in feats:
            g = QgsGeometry(f.geometry())
            if g.isNull() or g.isEmpty():
                continue
            if ct is not None:
                g.transform(ct)
            if not g.isGeosValid():
                g = g.makeValid()
            geoms.append(g)
        if not geoms:
            return None, 0
        union = QgsGeometry.unaryUnion(geoms) if len(geoms) > 1 else geoms[0]
        if union is None or union.isNull() or union.isEmpty():
            return None, 0
        return union, len(geoms)

    def _clip_layer_changed(self, layer):
        if self._clip_layer is not None:
            try:
                self._clip_layer.selectionChanged.disconnect(self._clip_changed)
            except (TypeError, RuntimeError):
                pass
        self._clip_layer = layer
        if layer is not None:
            layer.selectionChanged.connect(self._clip_changed)
        self._clip_changed()

    def _clip_info(self):
        if not hasattr(self, "lbl_clip_info"):
            return
        layer = self.cmb_clip.currentLayer()
        if layer is None:
            self.lbl_clip_info.setText(self.tr_("clip_no_layer"))
        else:
            self.lbl_clip_info.setText(self.tr_("clip_count", n=self._clip_count()))

    def _clip_changed(self, *_):
        if not hasattr(self, "lbl_estimate"):
            return
        self._clip_info()
        active = self._clip_active()
        self.extent_box.setEnabled(not active)
        if active:
            rect = self._clip_bbox(self.extent_box.outputCrs())
            if rect is not None:
                self.extent_box.setOutputExtentFromUser(rect, self.extent_box.outputCrs())
        self._update_estimate()

    def _extent_in(self, dst_crs):
        if self._clip_active():
            return self._clip_bbox(dst_crs)
        rect = self.extent_box.outputExtent()
        src = self.extent_box.outputCrs()
        if rect is None or rect.isEmpty() or not src.isValid():
            return None
        if src == dst_crs:
            return rect
        ct = QgsCoordinateTransform(src, dst_crs, QgsProject.instance())
        return ct.transformBoundingBox(rect)

    def _update_estimate(self, *_):
        if not hasattr(self, "lbl_estimate"):
            return
        try:
            rect = self._extent_in(self._out_crs())
        except Exception:  # noqa: BLE001
            rect = None
        res = self.spn_res.value()
        if rect is None or res <= 0:
            self.lbl_estimate.setText("")
            return
        w = int(rect.width() / res) + 1
        h = int(rect.height() / res) + 1
        txt = self.tr_("px_estimate", w=f"{w:,}".replace(",", " "), h=f"{h:,}".replace(",", " "))
        if w * h > MAX_PIXELS:
            txt += " – " + self.tr_("px_too_big")
            self.lbl_estimate.setStyleSheet("color: #c0392b;")
        else:
            self.lbl_estimate.setStyleSheet("color: gray;")
        self.lbl_estimate.setText(txt)

    def _error(self, msg):
        QMessageBox.warning(self, self.tr_("error"), msg)

    # -------------------------------------------------------------- search
    def _search(self):
        t = self.tr_
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        rect = self._extent_in(wgs)
        if rect is None:
            return self._error(t("err_no_extent"))
        d0 = self.date_from.date().toString("yyyy-MM-dd")
        d1 = self.date_to.date().toString("yyyy-MM-dd")
        if d0 > d1:
            return self._error(t("err_dates"))
        bbox = (rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum())
        self._save()
        self.btn_search.setEnabled(False)
        self.lbl_status.setText(t("searching"))
        self.table.setRowCount(0)
        self.search_task = SearchTask(self._sensor(), bbox, d0, d1, self.spn_cloud.value())
        self.search_task.done.connect(self._search_done)
        QgsApplication.taskManager().addTask(self.search_task)

    def _search_done(self, groups, error):
        t = self.tr_
        self.btn_search.setEnabled(True)
        n_items = self.search_task.n_items if self.search_task else 0
        self.search_task = None
        if error:
            self.lbl_status.setText("")
            return self._error(error)
        self.groups = groups or []
        if not self.groups:
            self.lbl_status.setText(t("none_found"))
            return
        self.lbl_status.setText(t("found", n=len(self.groups), items=n_items))
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.groups))
        for r, g in enumerate(self.groups):
            it = QTableWidgetItem(g["date"])
            it.setFlags(ITEM_CHECKABLE | ITEM_ENABLED | ITEM_SELECTABLE)
            it.setCheckState(UNCHECKED)
            it.setData(USER_ROLE, r)
            self.table.setItem(r, 0, it)
            plat = QTableWidgetItem(catalog.platform_short(g["platform"]))
            self.table.setItem(r, 1, plat)
            self.table.setItem(r, 2, NumItem(g["cloud"], "{:.1f}"))
            self.table.setItem(r, 3, NumItem(g["coverage"]))
            tiles = QTableWidgetItem(", ".join(g["tiles"]))
            self.table.setItem(r, 4, tiles)
        self.table.setSortingEnabled(True)
        self.table.sortItems(0, SORT_DESC)

    def _toggle_row(self, row, _col):
        it = self.table.item(row, 0)
        it.setCheckState(UNCHECKED if it.checkState() == CHECKED else CHECKED)

    def _check_all(self, state):
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(CHECKED if state else UNCHECKED)

    def _check_best(self):
        ranked = sorted(range(len(self.groups)),
                        key=lambda i: (-(self.groups[i]["coverage"] or 0) // 5,
                                       self.groups[i]["cloud"] if self.groups[i]["cloud"] is not None else 100))
        best = set(ranked[:5])
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            it.setCheckState(CHECKED if it.data(USER_ROLE) in best else UNCHECKED)

    def _selected_groups(self):
        out = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it.checkState() == CHECKED:
                out.append(self.groups[it.data(USER_ROLE)])
        if not out:
            rows = {i.row() for i in self.table.selectedItems()}
            out = [self.groups[self.table.item(r, 0).data(USER_ROLE)] for r in sorted(rows)]
        return out

    # ------------------------------------------------------------- compute
    def _run(self):
        t = self.tr_
        groups = self._selected_groups()
        if not groups:
            return self._error(t("err_no_sel"))
        indices = [k for k, cb in self.idx_checks.items() if cb.isChecked() and cb.isEnabled()]
        bands = [k for k, cb in self.band_checks.items() if cb.isChecked() and cb.isEnabled()]
        if not indices and not bands:
            return self._error(t("err_no_idx"))
        out_dir = self.file_widget.filePath().strip()
        if not out_dir:
            return self._error(t("err_no_folder"))
        dst = self._out_crs()
        clip_geom, clip_n = None, 0
        if self._clip_active():
            clip_geom, clip_n = self._clip_geometry(dst)
            if clip_geom is None:
                return self._error(t("err_no_clip"))
            rect = clip_geom.boundingBox()
        else:
            rect = self._extent_in(dst)
        if rect is None:
            return self._error(t("err_no_extent"))
        self._save()
        job = {
            "sensor": self._sensor(),
            "groups": groups,
            "mode": "median" if self.rb_median.isChecked() else "each",
            "indices": indices,
            "bands": bands,
            "bands_separate": self.chk_separate.isChecked(),
            "mask": self.chk_mask.isChecked(),
            "snow": self.chk_snow.isChecked(),
            "water": self.chk_water.isChecked(),
            "lst_method": self.cmb_lst.currentData() or "mono",
            "crs_wkt": dst.toWkt(),
            "bounds": (rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()),
            "res": self.spn_res.value(),
            "out_dir": out_dir,
            "lang": self.tr_.lang,
            "clip_wkt": clip_geom.asWkt() if clip_geom is not None else None,
            "clip_name": self.cmb_clip.currentLayer().name() if clip_geom is not None else None,
            "clip_count": clip_n,
        }
        self._crs_authid = dst.authid()
        self.progress.setValue(0)
        self.btn_run.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self._log("—" * 30)
        self.compute_task = ComputeTask(job)
        self.compute_task.message.connect(self._log)
        self.compute_task.progressChanged.connect(lambda p: self.progress.setValue(int(p)))
        self.compute_task.done.connect(self._compute_done)
        QgsApplication.taskManager().addTask(self.compute_task)

    def _cancel(self):
        if self.compute_task is not None:
            self.compute_task.cancel()

    def _compute_done(self, outputs, error, cancelled):
        t = self.tr_
        task = self.compute_task
        self.compute_task = None
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        if cancelled:
            self._log(t("cancelled"))
            self.progress.setValue(0)
            return
        if error:
            self._log(f"{t('error')}: {error}")
            return self._error(error)
        outputs = outputs or []
        self.progress.setValue(100)
        self._log(t("done", n=len(outputs)))
        if outputs and self.chk_load.isChecked():
            self._load(outputs, task.job)

    def _load(self, outputs, job):
        project = QgsProject.instance()
        root = project.layerTreeRoot()
        name = f"{self.tr_('group_prefix')} {catalog.PROFILES[catalog.SENSORS[job['sensor']]['collections'][0]]['short']} " \
               f"{datetime.now().strftime('%H:%M')}"
        group = root.insertGroup(0, name)
        ranges = self._style_ranges(outputs, self.cmb_scale.currentData())
        for o in outputs:
            layer = QgsRasterLayer(o["path"], o["name"], "gdal")
            if not layer.isValid():
                self._log(f"! {o['path']}")
                continue
            lo, hi = ranges.get(id(o), (None, None))
            if o["kind"] in ("index", "lst"):
                apply_style(layer, o, lo, hi)
            elif o["kind"] == "band" and lo is not None:
                apply_gray(layer, lo, hi)
            elif o["kind"] == "stack":
                self._style_stack(layer)
            project.addMapLayer(layer, False)
            node = group.addLayer(layer)
            if node is not None and o["kind"] == "stack":
                node.setItemVisibilityChecked(False)

    @staticmethod
    def _style_ranges(outputs, mode):
        """Colour scale limits per output.

        percentile : each layer from its own 2nd and 98th percentile
        shared     : layers of the same index or band share one scale,
                     from the lowest 2nd and highest 98th percentile
        minmax     : each layer from its own full minimum and maximum
        """
        ranges = {}
        if mode == "minmax":
            for o in outputs:
                ranges[id(o)] = (o.get("min"), o.get("max"))
        elif mode == "shared":
            by_id = {}
            for o in outputs:
                if o.get("p2") is not None:
                    by_id.setdefault(o["id"], []).append(o)
            for group in by_id.values():
                lo = min(o["p2"] for o in group)
                hi = max(o["p98"] for o in group)
                for o in group:
                    ranges[id(o)] = (lo, hi)
        else:
            for o in outputs:
                if o["kind"] != "band":
                    ranges[id(o)] = (o.get("p2"), o.get("p98"))
        return ranges

    @staticmethod
    def _style_stack(layer):
        prov = layer.dataProvider()
        descs = [layer.bandName(i) for i in range(1, prov.bandCount() + 1)]
        order = {}
        for i, d in enumerate(descs, start=1):
            for key in ("red", "green", "blue"):
                if d == key or d.startswith(key + " (") or f": {key} (" in d or d.endswith(f": {key}"):
                    order[key] = i
        r = layer.renderer()
        if len(order) == 3 and hasattr(r, "setRedBand"):
            r.setRedBand(order["red"])
            r.setGreenBand(order["green"])
            r.setBlueBand(order["blue"])
            layer.setDefaultContrastEnhancement()

    def showEvent(self, event):  # noqa: N802
        lang = qgis_language()
        if lang != self.tr_.lang:
            self.tr_.lang = lang
            self.retranslate()
        super().showEvent(event)

    def closeEvent(self, event):  # noqa: N802
        self._save()
        super().closeEvent(event)
