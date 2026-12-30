"""Compatibility entry point for support_ticket_ai.experiments.audit_overlap."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.audit_overlap", run_name="__main__")
else:
    import sys
    from .experiments import audit_overlap as implementation
    sys.modules[__name__] = implementation
