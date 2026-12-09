"""HTTP helpers and Planetary Computer SAS signing.

Uses QGIS' network stack (proxy and SSL settings of QGIS) when available,
and falls back to urllib so that the module also works outside QGIS.
"""
import json
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
PC_SAS = "https://planetarycomputer.microsoft.com/api/sas/v1/token"
USER_AGENT = "SatIndex-QGIS-plugin/1.0"


def _qgis_request(url, body, timeout):
    from qgis.core import QgsApplication, QgsBlockingNetworkRequest
    if QgsApplication.instance() is None:
        raise ImportError("no running QGIS application")
    from qgis.PyQt.QtCore import QByteArray, QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest

    req = QNetworkRequest(QUrl(url))
    hdr = getattr(QNetworkRequest, "ContentTypeHeader", None)
    if hdr is None:
        hdr = QNetworkRequest.KnownHeaders.ContentTypeHeader
    req.setHeader(hdr, "application/json")
    req.setRawHeader(b"User-Agent", USER_AGENT.encode())
    try:
        req.setTransferTimeout(int(timeout * 1000))
    except Exception:
        pass
    blocking = QgsBlockingNetworkRequest()
    if body is None:
        blocking.get(req, True)
    else:
        blocking.post(req, QByteArray(json.dumps(body).encode("utf-8")), True)
    msg = blocking.errorMessage()
    if msg:
        raise IOError(msg)
    return bytes(blocking.reply().content())


def _urllib_request(url, body, timeout):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_json(url, body=None, timeout=60, retries=2):
    """GET (body is None) or POST JSON, return the decoded JSON."""
    last = None
    for attempt in range(retries + 1):
        for fn in (_qgis_request, _urllib_request):
            try:
                raw = fn(url, body, timeout)
                return json.loads(raw.decode("utf-8"))
            except ImportError:
                continue
            except Exception as exc:  # noqa: BLE001
                last = exc
                continue
        time.sleep(1.5 * (attempt + 1))
    raise IOError(f"{url}: {last}")


class PcSigner:
    """Appends Planetary Computer SAS tokens to Azure blob URLs.

    Tokens are requested per storage account and container and cached until
    shortly before they expire.
    """

    def __init__(self):
        self._cache = {}
        self._lock = threading.Lock()

    def _token(self, account, container):
        key = (account, container)
        with self._lock:
            tok = self._cache.get(key)
            if tok and tok[1] - time.time() > 300:
                return tok[0]
        data = http_json(f"{PC_SAS}/{account}/{container}")
        token = data["token"]
        expiry = time.time() + 1800
        exp = data.get("msft:expiry")
        if exp:
            try:
                expiry = (
                    datetime.strptime(exp[:19], "%Y-%m-%dT%H:%M:%S")
                    .replace(tzinfo=timezone.utc)
                    .timestamp()
                )
            except ValueError:
                pass
        with self._lock:
            self._cache[key] = (token, expiry)
        return token

    def sign(self, href):
        parts = urllib.parse.urlsplit(href)
        host = parts.netloc
        if not host.endswith(".blob.core.windows.net"):
            return href
        if "sig=" in (parts.query or ""):
            return href
        account = host.split(".")[0]
        container = parts.path.lstrip("/").split("/")[0]
        token = self._token(account, container)
        sep = "&" if parts.query else "?"
        return href + sep + token
