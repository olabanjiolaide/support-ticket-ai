"""Compatibility entry point for support_ticket_ai.experiments.semantic_multilabel."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.semantic_multilabel", run_name="__main__")
else:
    import sys
    from .experiments import semantic_multilabel as implementation
    sys.modules[__name__] = implementation
