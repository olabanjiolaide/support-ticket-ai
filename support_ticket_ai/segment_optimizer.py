"""Compatibility entry point for support_ticket_ai.experiments.segment_optimizer."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.segment_optimizer", run_name="__main__")
else:
    import sys
    from .experiments import segment_optimizer as implementation
    sys.modules[__name__] = implementation
