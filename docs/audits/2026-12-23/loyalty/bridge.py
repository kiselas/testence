"""Measure isolated startup and fresh reads from the NextDish test directory."""

import sys
from statistics import median
from time import perf_counter as now

import loyalty_scan as scan

openings: list[float] = []
reads: list[float] = []
shutdown: list[float] = []
for i in range(7):
    start = now()
    with scan.bridge() as (b, read):
        live = now()
        if not scan.valid(b["snapshot"]):
            msg = "Unexpected scanner fixture"
            raise ValueError(msg)
        for j in range(3):
            before = now()
            if b["snapshot"] != read():
                msg = "Unexpected snapshot drift"
                raise ValueError(msg)
            reads.append((now() - before) * 1000)
        done = now()
    shutdown.append((now() - done) * 1000)
    openings.append((live - start) * 1000)
for label, values in zip(("startup", "read", "exit"), (openings, reads, shutdown), strict=True):
    times = " ".join(f"{v:.2f}" for v in (min(values), median(values), max(values)))
    sys.stdout.write(f"{label} {len(values)} {times}\n")
