# Local storm diagnostics

This folder owns the observer, a loopback load client and a disposable sample.
It supports [features 1 and 2](../_shared/FEATURES-100.md) by checking local
storage and keeping diagnostics on the device. No production server is wired in.
Use synthetic data only. Keep generated files in the ignored runs directory.

Check with `python -B -m unittest discover -s storm_observe -v` from the
repository root, then follow the smoke procedure in [the report](../SIM_OBSERVE_CODEX.md).
