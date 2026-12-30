"""Compatibility entry point for support_ticket_ai.experiments.http_benchmark."""
if __name__ == "__main__":
    import runpy
    runpy.run_module("support_ticket_ai.experiments.http_benchmark", run_name="__main__")
else:
    import sys
    from .experiments import http_benchmark as implementation
    sys.modules[__name__] = implementation
