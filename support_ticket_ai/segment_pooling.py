"""Compatibility entry point for support_ticket_ai.experiments.segment_pooling."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.segment_pooling", run_name="__main__")
else:
    import sys
    from .experiments import segment_pooling as implementation
    sys.modules[__name__] = implementation
