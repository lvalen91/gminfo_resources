"""Third-party code vendored into the core (kept out of the main modules so its provenance and
license stay obvious). Currently: opendbc_can -- a trimmed, read-only, PURE-STDLIB subset of
commaai/opendbc's can/ parser (MIT, see opendbc_can/LICENSE), copied byte-for-byte from
tools/bench/pi_dashboard/backend/vendor/. It is imported lazily and only by core/decoder.py, so
the hardware owner still runs if this directory is missing."""
