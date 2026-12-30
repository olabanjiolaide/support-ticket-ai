"""Compatibility entry point for support_ticket_ai.experiments.robustness."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.robustness", run_name="__main__")
else:
    import sys
    from .experiments import robustness as implementation
    sys.modules[__name__] = implementation
