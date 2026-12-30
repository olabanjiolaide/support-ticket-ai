"""Compatibility entry point for support_ticket_ai.experiments.calibrate."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.calibrate", run_name="__main__")
else:
    import sys
    from .experiments import calibrate as implementation
    sys.modules[__name__] = implementation
