"""Compatibility entry point for support_ticket_ai.experiments.semantic_experiment."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.semantic_experiment", run_name="__main__")
else:
    import sys
    from .experiments import semantic_experiment as implementation
    sys.modules[__name__] = implementation
