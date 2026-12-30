"""Compatibility entry point for support_ticket_ai.experiments.proposal_metrics."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.proposal_metrics", run_name="__main__")
else:
    import sys
    from .experiments import proposal_metrics as implementation
    sys.modules[__name__] = implementation
