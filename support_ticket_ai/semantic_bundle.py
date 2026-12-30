"""Compatibility entry point for support_ticket_ai.core.semantic_bundle."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.semantic_bundle", run_name="__main__")
else:
    import sys
    from .core import semantic_bundle as implementation
    sys.modules[__name__] = implementation
