"""Compatibility entry point for support_ticket_ai.experiments.clarification_pilot."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.clarification_pilot", run_name="__main__")
else:
    import sys
    from .experiments import clarification_pilot as implementation
    sys.modules[__name__] = implementation
