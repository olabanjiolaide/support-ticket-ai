"""Compatibility entry point for support_ticket_ai.experiments.reference_audit."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.reference_audit", run_name="__main__")
else:
    import sys
    from .experiments import reference_audit as implementation
    sys.modules[__name__] = implementation
