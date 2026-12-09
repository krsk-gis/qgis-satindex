def classFactory(iface):  # noqa: N802
    from .plugin import SatIndexPlugin
    return SatIndexPlugin(iface)
