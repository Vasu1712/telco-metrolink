from __future__ import annotations

import heapq
from collections import defaultdict
from typing import Any

from backend.models import DeviceModel, LinkModel, PathChange, WhatIfResult


class NetworkGraph:
    """Weighted undirected graph of MetroLink routers and links."""

    def __init__(self, devices: dict[str, DeviceModel], links: list[LinkModel]) -> None:
        self.devices = devices
        self.links = links
        self.adj: dict[str, list[tuple[str, LinkModel]]] = defaultdict(list)
        for link in links:
            self.adj[link.device_a].append((link.device_b, link))
            self.adj[link.device_b].append((link.device_a, link))

    def degree(self, device: str) -> int:
        return len(self.adj.get(device, []))

    def neighbors(self, device: str) -> list[dict[str, Any]]:
        result = []
        for nbr, link in self.adj.get(device, []):
            local_if = link.interface_a if link.device_a == device else link.interface_b
            remote_if = link.interface_b if link.device_a == device else link.interface_a
            result.append(
                {
                    "neighbor": nbr,
                    "neighbor_role": self.devices[nbr].role,
                    "neighbor_site": self.devices[nbr].site,
                    "link_id": link.link_id,
                    "local_interface": local_if,
                    "remote_interface": remote_if,
                    "igp_metric": link.igp_metric,
                    "capacity_gbps": link.capacity_gbps,
                }
            )
        return result

    def shortest_path(
        self,
        source: str,
        target: str,
        excluded_links: set[str] | None = None,
        excluded_nodes: set[str] | None = None,
    ) -> tuple[list[str], int] | None:
        excluded_links = excluded_links or set()
        excluded_nodes = excluded_nodes or set()
        if source in excluded_nodes or target in excluded_nodes:
            return None

        # Dijkstra with deterministic lexicographical tie-breaking on path
        pq: list[tuple[int, list[str]]] = [(0, [source])]
        best_cost: dict[str, int] = {source: 0}

        while pq:
            cost, path = heapq.heappop(pq)
            node = path[-1]
            if node == target:
                return path, cost
            if cost > best_cost.get(node, 10**9):
                continue
            for nbr, link in sorted(self.adj.get(node, []), key=lambda x: x[0]):
                if link.link_id in excluded_links or nbr in excluded_nodes:
                    continue
                new_cost = cost + link.igp_metric
                if new_cost < best_cost.get(nbr, 10**9):
                    best_cost[nbr] = new_cost
                    heapq.heappush(pq, (new_cost, path + [nbr]))
        return None

    def all_pairs_shortest_paths(
        self,
        excluded_links: set[str] | None = None,
        excluded_nodes: set[str] | None = None,
    ) -> dict[tuple[str, str], tuple[list[str], int] | None]:
        names = sorted(self.devices.keys())
        paths: dict[tuple[str, str], tuple[list[str], int] | None] = {}
        for i, src in enumerate(names):
            for dst in names[i + 1 :]:
                paths[(src, dst)] = self.shortest_path(
                    src,
                    dst,
                    excluded_links=excluded_links,
                    excluded_nodes=excluded_nodes,
                )
        return paths

    def simulate_link_failure(self, link_id: str) -> WhatIfResult:
        link = next((l for l in self.links if l.link_id == link_id), None)
        if link is None:
            raise ValueError(f"Unknown link_id: {link_id}")

        baseline = self.all_pairs_shortest_paths()
        after = self.all_pairs_shortest_paths(excluded_links={link_id})

        changes: list[PathChange] = []
        disconnected_counts: dict[str, int] = defaultdict(int)
        total_other = len(self.devices) - 1

        for (src, dst), base_res in baseline.items():
            if base_res is None:
                continue
            base_path, base_cost = base_res
            after_res = after[(src, dst)]
            if after_res is None:
                disconnected_counts[src] += 1
                disconnected_counts[dst] += 1
                changes.append(
                    PathChange(
                        source=src,
                        target=dst,
                        before_path=base_path,
                        before_cost=base_cost,
                        after_path=None,
                        after_cost=None,
                        status="disconnected",
                        cost_delta=None,
                    )
                )
            else:
                after_path, after_cost = after_res
                if after_path != base_path or after_cost != base_cost:
                    changes.append(
                        PathChange(
                            source=src,
                            target=dst,
                            before_path=base_path,
                            before_cost=base_cost,
                            after_path=after_path,
                            after_cost=after_cost,
                            status="rerouted",
                            cost_delta=after_cost - base_cost,
                        )
                    )

        isolated = sorted(
            dev for dev, cnt in disconnected_counts.items() if cnt == total_other
        )
        return WhatIfResult(
            failed_link_id=link.link_id,
            device_a=link.device_a,
            device_b=link.device_b,
            affected_pair_count=len(changes),
            disconnected_pair_count=sum(1 for c in changes if c.status == "disconnected"),
            isolated_devices=isolated,
            changes=changes,
        )

    def node_blast_radius(self, device: str) -> dict[str, Any]:
        if device not in self.devices:
            raise ValueError(f"Unknown device: {device}")
        connected = self.neighbors(device)
        remaining = [d for d in sorted(self.devices.keys()) if d != device]
        isolated_others: list[str] = []
        for d in remaining:
            reachable = 0
            for other in remaining:
                if d == other:
                    continue
                if self.shortest_path(d, other, excluded_nodes={device}) is not None:
                    reachable += 1
            if len(remaining) > 1 and reachable == 0:
                isolated_others.append(d)

        return {
            "device": device,
            "role": self.devices[device].role,
            "site": self.devices[device].site,
            "connected_links": connected,
            "affected_link_ids": [c["link_id"] for c in connected],
            "isolated_other_devices": isolated_others,
        }
