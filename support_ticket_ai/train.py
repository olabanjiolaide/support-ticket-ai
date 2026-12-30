"""Compatibility entry point for support_ticket_ai.core.train."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.train", run_name="__main__")
else:
    import sys
    from .core import train as implementation
    sys.modules[__name__] = implementation
