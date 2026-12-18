"""Maximum matching for a single dispatch round. All times are in minutes."""
from collections import deque


def assign(jobs, options):
    """jobs: (id, time left), options: (ticket, crew, duration)."""
    remaining = dict(jobs)
    graph = {ticket: [] for ticket in remaining}
    for ticket, crew, duration in options:
        if duration <= remaining[ticket]:
            graph[ticket].append((duration, crew))
    for edges in graph.values():
        edges.sort()

    owner, plan = {}, {}
    for ticket in sorted(remaining, key=lambda t: (remaining[t], t)):
        augment(ticket, graph, owner, plan)
    return plan


def augment(root, graph, owner, plan):
    queue = deque([root])
    parent = {}
    while queue:
        ticket = queue.popleft()
        for _, crew in graph[ticket]:
            if crew in parent:
                continue
            parent[crew] = ticket
            if crew in owner:
                queue.append(owner[crew])
                continue
            # Flip the alternating path, starting with the free crew.
            while crew is not None:
                ticket = parent[crew]
                previous = plan.get(ticket)
                plan[ticket] = crew
                owner[crew] = ticket
                crew = previous
            return
