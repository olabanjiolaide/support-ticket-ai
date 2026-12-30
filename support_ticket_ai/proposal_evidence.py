"""Compatibility entry point for support_ticket_ai.core.proposal_evidence."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.proposal_evidence", run_name="__main__")
else:
    import sys
    from .core import proposal_evidence as implementation
    sys.modules[__name__] = implementation
