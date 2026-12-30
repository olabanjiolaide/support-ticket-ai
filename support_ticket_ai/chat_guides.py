"""Compatibility entry point for support_ticket_ai.core.chat_guides."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.chat_guides", run_name="__main__")
else:
    import sys
    from .core import chat_guides as implementation
    sys.modules[__name__] = implementation
