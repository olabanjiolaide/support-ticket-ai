"""Compatibility entry point for support_ticket_ai.core.support_knowledge."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.support_knowledge", run_name="__main__")
else:
    import sys
    from .core import support_knowledge as implementation
    sys.modules[__name__] = implementation
