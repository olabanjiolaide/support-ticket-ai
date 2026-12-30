"""Compatibility entry point for support_ticket_ai.core.staged_proposals."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.staged_proposals", run_name="__main__")
else:
    import sys
    from .core import staged_proposals as implementation
    sys.modules[__name__] = implementation
