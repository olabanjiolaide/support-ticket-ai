"""Compatibility entry point for support_ticket_ai.experiments.freeze_review."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.freeze_review", run_name="__main__")
else:
    import sys
    from .experiments import freeze_review as implementation
    sys.modules[__name__] = implementation
