import sys

if sys.platform == "win32":
    # Same as the app: physical pixels everywhere, set before any test creates a window.
    from cornercam.winutil import set_dpi_aware

    set_dpi_aware()
