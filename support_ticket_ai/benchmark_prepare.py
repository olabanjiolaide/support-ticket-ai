"""Compatibility entry point for support_ticket_ai.experiments.benchmark_prepare."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.benchmark_prepare", run_name="__main__")
else:
    import sys
    from .experiments import benchmark_prepare as implementation
    sys.modules[__name__] = implementation
