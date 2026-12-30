"""Compatibility entry point for support_ticket_ai.experiments.multilabel_baseline."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.multilabel_baseline", run_name="__main__")
else:
    import sys
    from .experiments import multilabel_baseline as implementation
    sys.modules[__name__] = implementation
