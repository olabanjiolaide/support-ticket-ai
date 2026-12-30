"""Compatibility entry point for support_ticket_ai.core.action_plan."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.core.action_plan", run_name="__main__")
else:
    import sys
    from .core import action_plan as implementation
    sys.modules[__name__] = implementation
