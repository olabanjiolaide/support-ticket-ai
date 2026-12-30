"""Compatibility entry point for support_ticket_ai.experiments.reference_resolution."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.reference_resolution", run_name="__main__")
else:
    import sys
    from .experiments import reference_resolution as implementation
    sys.modules[__name__] = implementation
