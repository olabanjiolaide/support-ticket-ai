"""Compatibility entry point for support_ticket_ai.serving.demo."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.serving.demo", run_name="__main__")
else:
    import sys
    from .serving import demo as implementation
    sys.modules[__name__] = implementation
