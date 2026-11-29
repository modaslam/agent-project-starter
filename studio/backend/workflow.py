"""Validate collaboration dependencies and their optional diagram positions."""

from .management import ManagementError
from .models import WorkflowEdge, WorkflowPosition


def validate_layout(layout: list[WorkflowPosition | None] | None, count: int) -> None:
    if layout is not None and len(layout) != count:
        raise ManagementError("Workflow layout must provide one entry per role slot")


def validate_handoffs(edges: list[WorkflowEdge] | None, count: int) -> None:
    """None preserves legacy unrestricted reviewed handoffs; [] is independent."""
    if edges is None:
        return
    seen: set[tuple[int, int]] = set()
    incoming = [0] * count
    outgoing: list[list[int]] = [[] for _ in range(count)]
    for edge in edges:
        source, target = edge.source, edge.target
        if not (0 <= source < count and 0 <= target < count):
            raise ManagementError("Handoff refers to a role that does not exist")
        if source == target or (source, target) in seen:
            raise ManagementError("Handoffs must be unique and connect distinct roles")
        seen.add((source, target))
        outgoing[source].append(target)
        incoming[target] += 1
    ready = [i for i, degree in enumerate(incoming) if degree == 0]
    visited = 0
    while ready:
        source = ready.pop()
        visited += 1
        for target in outgoing[source]:
            incoming[target] -= 1
            if incoming[target] == 0:
                ready.append(target)
    if visited != count:
        raise ManagementError("Handoffs cannot contain a cycle")
