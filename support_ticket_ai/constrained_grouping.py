"""Compatibility entry point for support_ticket_ai.experiments.constrained_grouping."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.constrained_grouping", run_name="__main__")
else:
    import sys
    from .experiments import constrained_grouping as implementation
    sys.modules[__name__] = implementation
