"""QGIS plugin entry point."""
import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction


class SatIndexPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None

    def initGui(self):  # noqa: N802
        here = os.path.dirname(__file__)
        icon = QIcon(os.path.join(here, "icon.svg"))
        if icon.isNull():
            icon = QIcon(os.path.join(here, "icon.png"))
        self.action = QAction(icon, "SatIndex", self.iface.mainWindow())
        self.action.setToolTip("SatIndex – Sentinel-2, Landsat, HLS, MODIS")
        self.action.triggered.connect(self.show)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToRasterMenu("SatIndex", self.action)

    def unload(self):
        if self.action:
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginRasterMenu("SatIndex", self.action)
        if self.dialog:
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None

    def show(self):
        if self.dialog is None:
            from .dialog import SatIndexDialog
            self.dialog = SatIndexDialog(self.iface)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
