"""Compatibility entry point for support_ticket_ai.core.prepare."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.prepare", run_name="__main__")
else:
    import sys
    from .core import prepare as implementation
    sys.modules[__name__] = implementation
