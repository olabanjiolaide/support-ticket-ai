"""Compatibility entry point for support_ticket_ai.core.knowledge_check."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.knowledge_check", run_name="__main__")
else:
    import sys
    from .core import knowledge_check as implementation
    sys.modules[__name__] = implementation
