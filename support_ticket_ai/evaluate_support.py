"""Compatibility entry point for support_ticket_ai.experiments.evaluate_support."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.evaluate_support", run_name="__main__")
else:
    import sys
    from .experiments import evaluate_support as implementation
    sys.modules[__name__] = implementation
