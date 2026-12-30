"""Compatibility entry point for support_ticket_ai.core.data."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.data", run_name="__main__")
else:
    import sys
    from .core import data as implementation
    sys.modules[__name__] = implementation
