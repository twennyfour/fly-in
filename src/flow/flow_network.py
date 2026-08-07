"""A hand-written maximum-flow solver over integer capacities.

The class here knows nothing about zones, drones or turns: it moves
units through numbered nodes. Everything specific to the simulation is
built on top of it by :mod:`src.flow.time_expanded`.
"""

from collections import deque


class FlowNetwork:
    """A directed graph of capacitated arcs, solved with Dinic.

    Arcs are kept in one flat list. Adding an arc appends two entries,
    the arc itself and a reverse arc of capacity zero, so the reverse
    of arc ``e`` is always ``e ^ 1``. Pushing units forward subtracts
    from one and adds to the other, which is what lets the algorithm
    take back an earlier decision instead of committing to it.

    The solver is incremental. Nodes and arcs may be added between
    calls to :meth:`max_flow`, and the next call resumes from the
    residual capacities the previous one left behind. Adding arcs only
    ever grants capacity, so flow already pushed stays valid and the
    new call merely looks for the paths that opened up.
    """

    def __init__(self, size: int = 0) -> None:
        """Create a network of isolated nodes.

        Args:
            size: How many nodes to start with, numbered from zero.

        Raises:
            ValueError: If the size is negative.
        """
        if size < 0:
            raise ValueError(f"a network cannot hold {size} nodes")
        self._to: list[int] = []
        self._cap: list[int] = []
        self._head: list[list[int]] = [[] for _ in range(size)]
        self._level: list[int] = []
        self._next: list[int] = []

    @property
    def size(self) -> int:
        """How many nodes the network holds.

        Returns:
            The node count.
        """
        return len(self._head)

    @property
    def arcs(self) -> int:
        """How many arcs were added, reverse arcs excluded.

        Returns:
            The arc count.
        """
        return len(self._to) // 2

    def add_node(self) -> int:
        """Append one isolated node.

        Returns:
            The identifier of the new node.
        """
        self._head.append([])
        return len(self._head) - 1

    def add_edge(self, src: int, dst: int, capacity: int) -> int:
        """Append an arc and its reverse.

        Args:
            src: Node the arc leaves.
            dst: Node the arc enters.
            capacity: Units the arc may carry, zero or more.

        Returns:
            The identifier of the arc, used later by :meth:`flow_on`.

        Raises:
            ValueError: If a node is unknown, if both ends are the same
                node, or if the capacity is negative.
        """
        self._check_node(src)
        self._check_node(dst)
        if src == dst:
            raise ValueError(f"arc from node {src} to itself")
        if capacity < 0:
            raise ValueError(f"negative capacity {capacity}")
        arc = len(self._to)
        self._to.append(dst)
        self._cap.append(capacity)
        self._to.append(src)
        self._cap.append(0)
        self._head[src].append(arc)
        self._head[dst].append(arc + 1)
        return arc

    def flow_on(self, arc: int) -> int:
        """Report how many units an arc currently carries.

        The reverse arc's capacity counts exactly the units pushed
        along the forward one, so no separate bookkeeping is needed.

        Args:
            arc: An identifier returned by :meth:`add_edge`.

        Returns:
            The units carried.

        Raises:
            ValueError: If the identifier names no forward arc.
        """
        if arc < 0 or arc >= len(self._to) or arc % 2 == 1:
            raise ValueError(f"{arc} is not a forward arc")
        return self._cap[arc ^ 1]

    def residual(self, arc: int) -> int:
        """Report how many more units an arc could carry.

        Args:
            arc: An identifier returned by :meth:`add_edge`.

        Returns:
            The capacity left.

        Raises:
            ValueError: If the identifier names no forward arc.
        """
        if arc < 0 or arc >= len(self._to) or arc % 2 == 1:
            raise ValueError(f"{arc} is not a forward arc")
        return self._cap[arc]

    def max_flow(self, source: int, sink: int) -> int:
        """Push as many units as possible from source to sink.

        Args:
            source: Node the units leave.
            sink: Node the units must reach.

        Returns:
            The units pushed by this call. Repeated calls on a
            growing network return the extra flow each one found, so
            the caller adds them up to get the running total.

        Raises:
            ValueError: If a node is unknown or the two are the same.
        """
        self._check_node(source)
        self._check_node(sink)
        if source == sink:
            raise ValueError("source and sink must differ")
        pushed = 0
        while self._build_levels(source, sink):
            self._next = [0] * len(self._head)
            while True:
                found = self._augment(source, sink)
                if found == 0:
                    break
                pushed += found
        return pushed

    def forward_arcs_from(self, node: int) -> list[int]:
        """List the arcs leaving a node, reverse arcs excluded.

        Args:
            node: The node to look around.

        Returns:
            The identifiers of the arcs that were added at this node.

        Raises:
            ValueError: If no such node exists.
        """
        self._check_node(node)
        return [arc for arc in self._head[node] if arc % 2 == 0]

    def target(self, arc: int) -> int:
        """Name the node an arc points at.

        Args:
            arc: An identifier returned by :meth:`add_edge`.

        Returns:
            The node the arc enters.

        Raises:
            ValueError: If the identifier names no forward arc.
        """
        if arc < 0 or arc >= len(self._to) or arc % 2 == 1:
            raise ValueError(f"{arc} is not a forward arc")
        return self._to[arc]

    def _check_node(self, node: int) -> None:
        """Reject a node identifier the network does not hold.

        Args:
            node: The identifier to check.

        Raises:
            ValueError: If no such node exists.
        """
        if node < 0 or node >= len(self._head):
            raise ValueError(f"unknown node {node}")

    def _build_levels(self, source: int, sink: int) -> bool:
        """Label every node with its hop distance from the source.

        Only arcs with capacity left are followed, so the labelling
        describes the residual network. The next phase pushes flow
        strictly from one level to the next, which is what makes the
        paths it finds the shortest ones available.

        Args:
            source: Node to measure distances from.
            sink: Node the search is trying to reach.

        Returns:
            True while the sink is still reachable.
        """
        self._level = [-1] * len(self._head)
        self._level[source] = 0
        queue: deque[int] = deque([source])
        while queue:
            node = queue.popleft()
            for arc in self._head[node]:
                target = self._to[arc]
                if self._cap[arc] > 0 and self._level[target] < 0:
                    self._level[target] = self._level[node] + 1
                    queue.append(target)
        return self._level[sink] >= 0

    def _augment(self, source: int, sink: int) -> int:
        """Walk one path down the levels and saturate it.

        The walk is iterative rather than recursive: a time-expanded
        network is deep, and a recursive descent would risk exhausting
        the interpreter's stack on the larger maps.

        Each node keeps a cursor into its arc list. An arc that leads
        nowhere is stepped over once and never revisited during this
        phase, which is what keeps the phase linear in the arc count.

        Args:
            source: Node to start the walk at.
            sink: Node the walk is trying to reach.

        Returns:
            The units pushed, or zero when no path is left.
        """
        path: list[int] = []
        node = source
        while True:
            if node == sink:
                return self._push(path)
            arc = self._advance(node)
            if arc is not None:
                path.append(arc)
                node = self._to[arc]
                continue
            self._level[node] = -1
            if not path:
                return 0
            arc = path.pop()
            node = self._to[arc ^ 1]
            self._next[node] += 1

    def _advance(self, node: int) -> int | None:
        """Find the next usable arc leaving a node.

        Args:
            node: Node whose cursor to move.

        Returns:
            An arc going one level deeper with capacity to spare, or
            None once the node's arcs are exhausted.
        """
        while self._next[node] < len(self._head[node]):
            arc = self._head[node][self._next[node]]
            target = self._to[arc]
            deeper = self._level[target] == self._level[node] + 1
            if self._cap[arc] > 0 and deeper:
                return arc
            self._next[node] += 1
        return None

    def _push(self, path: list[int]) -> int:
        """Send as much as the tightest arc of a path allows.

        Args:
            path: The arcs of a source-to-sink walk, in order.

        Returns:
            The units pushed.
        """
        units = min(self._cap[arc] for arc in path)
        for arc in path:
            self._cap[arc] -= units
            self._cap[arc ^ 1] += units
        return units
