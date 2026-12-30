"""Compatibility entry point for support_ticket_ai.experiments.compare_features."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.compare_features", run_name="__main__")
else:
    import sys
    from .experiments import compare_features as implementation
    sys.modules[__name__] = implementation
