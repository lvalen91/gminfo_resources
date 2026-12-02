"""pibench: centralized bench-control backend for the GM Info 3.7 research bench.

Two processes, two systemd units (see pibench/deploy/):
  * pibench.core  -- the long-lived daemon that OWNS can0 (bring-up, the 0x53B keepalive,
                     the RX observer fan-out, and a single exclusive TX lease). It holds the
                     observable state store and serves everything over a unix-domain socket.
  * pibench.web   -- a separate FastAPI process that is only a CLIENT of the core over that
                     socket. A web crash never drops hardware ownership.

This package replaces the scattered tools/bench/* scripts with one in-process owner of can0;
those scripts remain as the reference/fallback until this is proven. See pibench/README.md for
the owned-vs-coordinated resource table and how to run it alongside (not replacing) the old
stack.

Named `pibench` (not `platform`) on purpose: `platform` is both the repo's documentation
directory and a Python standard-library module -- an importable `platform` package would
shadow the stdlib and break dependencies. `pibench` matches the rest of the stack's naming.
"""

__all__ = ["__version__"]
__version__ = "0.1.0"
