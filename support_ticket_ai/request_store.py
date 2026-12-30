"""Compatibility entry point for support_ticket_ai.serving.request_store."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.serving.request_store", run_name="__main__")
else:
    import sys
    from .serving import request_store as implementation
    sys.modules[__name__] = implementation
