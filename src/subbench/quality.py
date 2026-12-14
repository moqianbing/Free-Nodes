from __future__ import annotations

from statistics import median
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .benchmark import MihomoBenchmark
    from .models import Node


def recheck_latency(
    benchmark: "MihomoBenchmark",
    nodes: list["Node"],
    *,
    limit: int = 120,
    rounds: int = 3,
) -> None:
    """Recheck the best initial candidates and retain median/jitter metrics.

    These measurements describe the GitHub/local runner path only. They are
    not a substitute for tests from each end user's network.
    """
    candidates = [
        node for node in nodes
        if node.error is None and node.latency_ms is not None and node.clash
    ]
    candidates.sort(key=lambda node: (node.latency_ms or 10**9, -(node.speed_mbps or 0)))
    selected = candidates[: max(0, limit)]
    if not selected:
        return

    total = len(selected)
    for index, node in enumerate(selected, start=1):
        samples: list[int] = []
        for _ in range(max(2, rounds)):
            previous_error = node.error
            node.error = None
            benchmark.latency(node)
            if node.latency_ms is not None and node.error is None:
                samples.append(int(node.latency_ms))
            node.error = previous_error
        if samples:
            ordered = sorted(samples)
            node.latency_ms = int(median(samples))
            node.metadata["latency_samples_ms"] = samples
            node.metadata["latency_jitter_ms"] = max(samples) - min(samples)
            node.metadata["latency_p95_ms"] = ordered[min(len(ordered) - 1, int((len(ordered) - 1) * 0.95))]
            node.metadata["latency_sample_count"] = len(samples)
        else:
            node.metadata["latency_recheck_failed"] = True
        if index % 20 == 0 or index == total:
            print(f"Repeatability test {index}/{total}", flush=True)
