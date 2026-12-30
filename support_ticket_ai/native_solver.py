"""Compatibility entry point for support_ticket_ai.experiments.native_solver."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.native_solver", run_name="__main__")
else:
    import sys
    from .experiments import native_solver as implementation
    sys.modules[__name__] = implementation
