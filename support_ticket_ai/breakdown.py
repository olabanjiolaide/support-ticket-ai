"""Compatibility entry point for support_ticket_ai.core.breakdown."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.breakdown", run_name="__main__")
else:
    import sys
    from .core import breakdown as implementation
    sys.modules[__name__] = implementation
