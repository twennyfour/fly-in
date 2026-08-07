"""The flow solver answers textbook graphs correctly.

Nothing here mentions a zone or a drone: the solver is meant to stay
verifiable on its own.
"""

import pytest

from src.flow.flow_network import FlowNetwork


def test_a_single_chain_is_limited_by_its_tightest_arc() -> None:
    """Flow through a chain equals its smallest capacity."""
    network = FlowNetwork(4)
    network.add_edge(0, 1, 5)
    network.add_edge(1, 2, 2)
    network.add_edge(2, 3, 4)
    assert network.max_flow(0, 3) == 2


def test_parallel_routes_add_up() -> None:
    """Two disjoint routes carry the sum of their capacities."""
    network = FlowNetwork(4)
    network.add_edge(0, 1, 3)
    network.add_edge(1, 3, 3)
    network.add_edge(0, 2, 4)
    network.add_edge(2, 3, 4)
    assert network.max_flow(0, 3) == 7


def test_flow_is_taken_back_when_a_route_was_a_mistake() -> None:
    """A greedy first choice must not cap the answer.

    Sending a unit along ``0-1-2-3`` blocks both remaining routes, so
    a solver without reverse arcs would stop at one unit. Dinic pushes
    back along the middle arc and reaches two.
    """
    network = FlowNetwork(4)
    network.add_edge(0, 1, 1)
    network.add_edge(0, 2, 1)
    network.add_edge(1, 2, 1)
    network.add_edge(1, 3, 1)
    network.add_edge(2, 3, 1)
    assert network.max_flow(0, 3) == 2


def test_an_unreachable_sink_carries_nothing() -> None:
    """A disconnected sink yields no flow rather than an error."""
    network = FlowNetwork(3)
    network.add_edge(0, 1, 4)
    assert network.max_flow(0, 2) == 0


def test_arcs_report_what_they_carry() -> None:
    """Each arc knows its own load and its remaining room."""
    network = FlowNetwork(3)
    first = network.add_edge(0, 1, 5)
    second = network.add_edge(1, 2, 3)
    assert network.max_flow(0, 2) == 3
    assert network.flow_on(first) == 3
    assert network.residual(first) == 2
    assert network.flow_on(second) == 3
    assert network.residual(second) == 0


def test_conservation_holds_at_every_inner_node() -> None:
    """What enters an inner node leaves it again."""
    network = FlowNetwork(6)
    into_middle = [network.add_edge(0, 1, 3), network.add_edge(0, 2, 2)]
    across = [network.add_edge(1, 3, 2), network.add_edge(2, 3, 2)]
    out_of_middle = [network.add_edge(3, 4, 3), network.add_edge(4, 5, 3)]
    assert network.max_flow(0, 5) == 3
    entering = sum(network.flow_on(arc) for arc in across)
    leaving = network.flow_on(out_of_middle[0])
    assert entering == leaving
    assert sum(network.flow_on(arc) for arc in into_middle) == 3


def test_the_solver_resumes_after_the_network_grows() -> None:
    """Later calls find only the flow the new arcs opened up.

    This is what the scheduler relies on when it adds one turn of the
    map at a time instead of rebuilding the whole network.
    """
    network = FlowNetwork(2)
    network.add_edge(0, 1, 1)
    assert network.max_flow(0, 1) == 1
    middle = network.add_node()
    network.add_edge(0, middle, 4)
    network.add_edge(middle, 1, 4)
    assert network.max_flow(0, 1) == 4
    assert network.size == 3


def test_growing_gives_the_same_answer_as_building_at_once() -> None:
    """Incremental solving is not a different algorithm."""
    grown = FlowNetwork(4)
    grown.add_edge(0, 1, 2)
    grown.add_edge(1, 3, 2)
    first = grown.max_flow(0, 3)
    grown.add_edge(0, 2, 3)
    grown.add_edge(2, 3, 3)
    total = first + grown.max_flow(0, 3)

    whole = FlowNetwork(4)
    whole.add_edge(0, 1, 2)
    whole.add_edge(1, 3, 2)
    whole.add_edge(0, 2, 3)
    whole.add_edge(2, 3, 3)
    assert total == whole.max_flow(0, 3)


def test_a_long_chain_does_not_exhaust_the_stack() -> None:
    """Deep networks are walked iteratively, not recursively."""
    length = 5000
    network = FlowNetwork(length + 1)
    for node in range(length):
        network.add_edge(node, node + 1, 2)
    assert network.max_flow(0, length) == 2


def test_unknown_nodes_are_refused() -> None:
    """Arcs and solves both check the node identifiers they get."""
    network = FlowNetwork(2)
    with pytest.raises(ValueError, match="unknown node"):
        network.add_edge(0, 7, 1)
    with pytest.raises(ValueError, match="unknown node"):
        network.max_flow(0, 7)


def test_degenerate_arcs_are_refused() -> None:
    """Self-loops and negative capacities are rejected outright."""
    network = FlowNetwork(2)
    with pytest.raises(ValueError, match="itself"):
        network.add_edge(1, 1, 1)
    with pytest.raises(ValueError, match="negative capacity"):
        network.add_edge(0, 1, -1)


def test_a_solve_needs_two_distinct_nodes() -> None:
    """Asking for flow from a node to itself is a caller mistake."""
    network = FlowNetwork(2)
    with pytest.raises(ValueError, match="must differ"):
        network.max_flow(1, 1)


def test_reverse_arcs_are_not_public() -> None:
    """Only identifiers handed out by add_edge may be inspected."""
    network = FlowNetwork(2)
    arc = network.add_edge(0, 1, 1)
    with pytest.raises(ValueError, match="forward arc"):
        network.flow_on(arc + 1)
    with pytest.raises(ValueError, match="forward arc"):
        network.residual(arc + 1)
