"""Background tasks (QgsTask) for searching and computing."""
import traceback

from qgis.core import Qgis, QgsMessageLog, QgsTask
from qgis.PyQt.QtCore import pyqtSignal

from . import catalog
from .engine import Cancelled, Engine

TAG = "SatIndex"
_INFO = getattr(Qgis, "Info", None) or Qgis.MessageLevel.Info
_CRIT = getattr(Qgis, "Critical", None) or Qgis.MessageLevel.Critical


class SearchTask(QgsTask):
    done = pyqtSignal(object, object)  # groups, error message

    def __init__(self, sensor, bbox, start, end, max_cloud):
        super().__init__("SatIndex search")
        self.args = (sensor, bbox, start, end, max_cloud)
        self.groups = None
        self.n_items = 0
        self.error = None

    def run(self):
        sensor, bbox, start, end, max_cloud = self.args
        try:
            items = catalog.search(sensor, bbox, start, end, max_cloud,
                                   feedback=lambda n: self.setProgress(min(90, n / 10)))
            self.n_items = len(items)
            if self.isCanceled():
                return False
            self.groups = catalog.group_items(items, bbox)
            return True
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc)
            QgsMessageLog.logMessage(traceback.format_exc(), TAG, _CRIT)
            return False

    def finished(self, result):
        self.done.emit(self.groups if result else None, self.error)


class ComputeTask(QgsTask):
    message = pyqtSignal(str)
    done = pyqtSignal(object, object, bool)  # outputs, error, cancelled

    def __init__(self, job):
        super().__init__("SatIndex")
        self.job = job
        self.outputs = None
        self.error = None
        self.was_cancelled = False

    def _log(self, msg):
        QgsMessageLog.logMessage(msg, TAG, _INFO)
        self.message.emit(msg)

    def run(self):
        try:
            eng = Engine(self.job, log=self._log, progress=self.setProgress,
                         is_canceled=self.isCanceled)
            self.outputs = eng.run()
            return True
        except Cancelled:
            self.was_cancelled = True
            return False
        except Exception as exc:  # noqa: BLE001
            if self.isCanceled():
                self.was_cancelled = True
                return False
            self.error = str(exc)
            QgsMessageLog.logMessage(traceback.format_exc(), TAG, _CRIT)
            return False

    def finished(self, result):
        self.done.emit(self.outputs if result else None, self.error, self.was_cancelled)
