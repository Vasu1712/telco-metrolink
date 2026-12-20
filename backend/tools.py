"""Read-only tools the assistant grounds its answers in.

There is one tool per source the audit reads (the rules.yaml policies, the router configs,
inventory.csv and topology.csv) and one per result the audit computes from them (findings,
advisories and the what-if simulation). Each tool returns text for the model, with a bracketed
reference before every fact, plus the same references as Citation objects (the tool message's
artifact) for the UI. No tool can change anything.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.tools import BaseTool, tool

from backend.models import Citation, ConfigLine, DeviceModel, EvidenceItem
from backend.store import AuditStore

Result = tuple[str, list[Citation]]


def line_ref(config_file: str, numbers: list[int]) -> str:
    """The reference for some lines of a config, e.g. PE1.txt:125-130."""
    first, last = min(numbers), max(numbers)
    return f"{config_file}:{first}" if first == last else f"{config_file}:{first}-{last}"


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _is_separator(line: ConfigLine) -> bool:
    return line.text.strip() in ("", "!")


def _indent(line: ConfigLine) -> int:
    return len(line.text) - len(line.text.lstrip(" "))


def select_config_lines(lines: list[ConfigLine], needles: list[str]) -> list[ConfigLine]:
    """Lines containing any needle (in any case), each with its parent lines and the block under it."""
    needles = [needle.lower() for needle in needles]
    picked: set[int] = set()
    for i, line in enumerate(lines):
        if not any(needle in line.text.lower() for needle in needles):
            continue
        level = _indent(line)
        for j in range(i - 1, -1, -1):  # Parents: the nearest less-indented line, repeatedly.
            if level == 0:
                break
            if not _is_separator(lines[j]) and _indent(lines[j]) < level:
                picked.add(j)
                level = _indent(lines[j])
        end = i
        for j in range(i + 1, len(lines)):  # Children: what is indented deeper below it.
            if _is_separator(lines[j]):
                continue
            if _indent(lines[j]) <= _indent(line):
                break
            end = j
        picked.update(range(i, end + 1))
    return [lines[i] for i in sorted(picked)]


def _runs(lines: list[ConfigLine]) -> list[list[ConfigLine]]:
    """Split lines into runs of consecutive line numbers."""
    runs: list[list[ConfigLine]] = []
    for line in lines:
        if runs and line.line_number == runs[-1][-1].line_number + 1:
            runs[-1].append(line)
        else:
            runs.append([line])
    return runs


def _evidence(item: EvidenceItem) -> Result:
    if not item.line_numbers:
        return f"Evidence [{item.config_file}]: {item.note}", [
            Citation(type="config", ref=item.config_file, detail=item.note or "")
        ]
    ref = line_ref(item.config_file, item.line_numbers)
    body = "\n".join(f"  {n} | {text}" for n, text in zip(item.line_numbers, item.lines))
    note = f" {item.note}" if item.note else ""
    return f"Evidence [{ref}]:{note}\n{body}", [
        Citation(type="config", ref=ref, detail=item.note or item.lines[0].strip())
    ]


def build_tools(store: AuditStore) -> list[BaseTool]:
    """The assistant's tools, reading from one AuditStore."""

    def find_device(name: str) -> DeviceModel | None:
        return store.devices.get(name.strip().upper().removesuffix(".TXT"))

    def no_such_device(name: str) -> Result:
        return f"There is no router named {name!r}. Routers: {', '.join(store.devices)}.", []

    def find_policies(query: str) -> list[dict[str, Any]]:
        """The policy with this id, or else those whose text mentions it, ignoring case and punctuation."""
        rules = store.rules_doc["rules"]
        if exact := [rule for rule in rules if rule["id"] == query.strip().upper()]:
            return exact
        needle = _squash(query)
        return [rule for rule in rules if needle and needle in _squash(" ".join(map(str, rule.values())))]

    def no_such_policy(query: str) -> Result:
        names = "; ".join(f"{rule['id']} {rule['name']}" for rule in store.rules_doc["rules"])
        return f"No policy matches {query!r}. Policies: {names}.", []

    @tool(response_format="content_and_artifact", parse_docstring=True)
    def get_policies(policy: str = "") -> Result:
        """Policies from rules.yaml: what each compliance rule checks, why it matters, its severity, the router roles it applies to, and which routers fail it now.

        Args:
            policy: A policy id such as RES-001, or a word from it such as TI-LFA, telnet or MTU. Leave empty for all of them.
        """
        rules = store.rules_doc["rules"]
        if policy.strip() and not (rules := find_policies(policy)):
            return no_such_policy(policy)
        weights = ", ".join(f"{sev} {w}" for sev, w in store.rules_doc["severity_weights"].items())
        blocks, sources = [f"Severity weights: {weights}."], []
        for rule in rules:
            failing = store.get_findings(rule_id=rule["id"])
            status = "; ".join(f"fails on {', '.join(f.affected_devices)} [{f.finding_id}]" for f in failing)
            blocks.append(
                f"[{rule['id']}] {rule['name']} ({rule['severity']}; applies to "
                f"{' and '.join(rule['applies_to'])} routers; {rule['scope']} scope)\n"
                f"Check: {rule['check']}\n"
                f"Why: {rule['why']}\n"
                f"Status: {status or 'passes on every router it applies to'}"
            )
            sources.append(Citation(type="policy", ref=rule["id"], detail=f"rules.yaml: {rule['name']}"))
            sources += [Citation(type="finding", ref=f.finding_id, detail=f.summary) for f in failing]
        return "\n\n".join(blocks), sources

    @tool(response_format="content_and_artifact", parse_docstring=True)
    def list_findings(device: str = "", policy: str = "") -> Result:
        """Audit findings: each place a router config breaks a policy, with the config lines (or missing lines) as evidence, why it is risky and a fix for human review, most severe first. With no filter it starts with overall compliance and each router's risk score.

        Args:
            device: A router such as PE1, to keep only the findings that affect it.
            policy: A policy id such as RES-001, or a word from it such as TI-LFA, telnet or MTU, to keep only the findings for it.
        """
        dev = find_device(device) if device.strip() else None
        if device.strip() and dev is None:
            return no_such_device(device)
        findings = store.get_findings(device=device.strip() or None)
        if policy.strip():
            if not (rules := find_policies(policy)):
                return no_such_policy(policy)
            findings = [f for f in findings if f.rule_id in {rule["id"] for rule in rules}]
        blocks, sources = [], []
        if dev is not None:
            failed = {f.rule_id for f in findings}
            applicable = [rule for rule in store.rules_doc["rules"] if dev.role in rule["applies_to"]]
            passed = "; ".join(f"{r['id']} {r['name']}" for r in applicable if r["id"] not in failed)
            blocks.append(
                f"{dev.device} is checked against {len(applicable)} policies. "
                f"Passes: {passed or 'none'}. Fails: {', '.join(sorted(failed)) or 'none'}."
            )
        if not device.strip() and not policy.strip():
            s = store.summary
            counts = ", ".join(f"{n} {sev}" for sev, n in s.findings_by_severity.items())
            risk = ", ".join(
                f"{d.device} {d.weighted_risk_score} ({d.risk_band})"
                for d in sorted(store.device_scores, key=lambda d: -d.weighted_risk_score)
            )
            blocks.append(
                f"Overall compliance {s.overall_compliance_pct}% ({s.passed_checks} of {s.total_checks} "
                f"checks pass). Findings: {counts}.\n"
                f"Risk score per router (severity weights x device criticality), highest first: {risk}."
            )
        if not findings:
            blocks.append("No findings: every policy that applies passes.")
        elif len(findings) > 1:
            blocks.append("Findings in fix order, most severe first:")
        for rank, f in enumerate(sorted(findings, key=lambda f: (-f.severity_weight, f.finding_id)), start=1):
            where = ", ".join(f.affected_devices) + (f", link {f.link_id}" if f.link_id else "")
            lines = [
                f"{rank}. [{f.finding_id}] {f.severity.upper()}: {f.rule_id} {f.rule_name}, on {where}",
                f"What: {f.summary}",
                f"Why: {f.why}",
                f"Suggested fix: {f.remediation_hint}",
            ]
            sources.append(Citation(type="finding", ref=f.finding_id, detail=f.summary))
            for item in f.evidence:
                text, cites = _evidence(item)
                lines.append(text)
                sources += cites
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks), sources

    @tool(response_format="content_and_artifact")
    def list_advisories() -> Result:
        """Risks the audit found beyond the policies in rules.yaml, such as single points of failure, missing management redundancy and weak cryptography."""
        blocks, sources = [], []
        for a in store.advisories:
            lines = [
                f"[{a.advisory_id}] {a.title} ({a.severity}), affects {', '.join(a.affected_devices)}",
                a.summary,
                f"Recommendation (for human review): {a.recommendation}",
            ]
            sources.append(Citation(type="advisory", ref=a.advisory_id, detail=a.title))
            for item in a.evidence:
                text, cites = _evidence(item)
                lines.append(text)
                sources += cites
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks) or "The audit found no risks beyond the policies.", sources

    @tool(response_format="content_and_artifact", parse_docstring=True)
    def read_config(device: str, search: str = "") -> Result:
        """A router's running config with line numbers. With search, only the lines containing it, each with its parent lines and the block under it.

        Args:
            device: The router: PE1, PE2, P1, P2, P3 or P4.
            search: Text to find, in any case, such as telnet, ntp, router bgp, maximum-prefix or HundredGigE0/0/0/2. Leave empty for the whole config.
        """
        dev = find_device(device)
        if dev is None:
            return no_such_device(device)
        search = search.strip()
        needles = [search]
        lines = select_config_lines(dev.raw_lines, needles) if search else dev.raw_lines
        if not lines and len(words := [w for w in search.split() if len(w) >= 3]) > 1:
            needles = words  # No line has the whole phrase, so look for its words.
            lines = select_config_lines(dev.raw_lines, needles)
        wanted = " or ".join(repr(needle) for needle in needles)
        if not lines:
            return f"[{dev.config_file}] No line contains {wanted}, so {dev.device}'s running config doesn't have it.", [
                Citation(type="config", ref=dev.config_file, detail=f"No line contains {wanted}")
            ]
        heading = f"lines containing {wanted}" if search else "the whole running config"
        blocks, sources = [f"{dev.config_file}, {heading}:"], []
        for run in _runs(lines):
            ref = line_ref(dev.config_file, [line.line_number for line in run])
            shown = [line for line in run if not _is_separator(line)]
            blocks.append(f"[{ref}]\n" + "\n".join(f"  {line.line_number} | {line.text}" for line in shown))
            sources.append(Citation(type="config", ref=ref, detail=shown[0].text.strip() if shown else ""))
        return "\n".join(blocks), sources

    @tool(response_format="content_and_artifact", parse_docstring=True)
    def get_inventory(device: str = "", site: str = "") -> Result:
        """Routers from inventory.csv: role (PE = provider edge, P = provider core), hardware model, OS version, site and loopback address.

        Args:
            device: A router such as P3. Leave empty for every router.
            site: A city: Bengaluru, Hyderabad or Chennai. Leave empty for every site.
        """
        devices = list(store.devices.values())
        if device.strip():
            dev = find_device(device)
            if dev is None:
                return no_such_device(device)
            devices = [dev]
        if site.strip():
            devices = [d for d in devices if d.site.lower() == site.strip().lower()]
            if not devices:
                sites = ", ".join(dict.fromkeys(d.site for d in store.devices.values()))
                return f"No router matches site {site!r}. Sites: {sites}.", []
        roles = {"PE": "provider edge", "P": "provider core"}
        rows = [
            f"[inventory.csv ({d.device})] {d.device}: {d.role} ({roles.get(d.role, d.role)}), {d.model}, "
            f"{d.os} {d.os_version}, site {d.site}, loopback {d.loopback}"
            for d in devices
        ]
        where = f" in {devices[0].site}" if site.strip() else ""
        sources = [
            Citation(
                type="inventory",
                ref=f"inventory.csv ({d.device})",
                detail=f"{d.role} {d.model} at {d.site}, loopback {d.loopback}",
            )
            for d in devices
        ]
        return "\n".join([f"{len(devices)} router(s){where}:", *rows]), sources

    @tool(response_format="content_and_artifact", parse_docstring=True)
    def get_topology(device: str = "") -> Result:
        """Links from topology.csv: the router and interface at each end, IGP metric and capacity. With a router, only its links and what its failure would cut off.

        Args:
            device: A router such as P2. Leave empty for every link.
        """
        links = store.links
        dev = None
        if device.strip():
            dev = find_device(device)
            if dev is None:
                return no_such_device(device)
            links = [link for link in links if dev.device in (link.device_a, link.device_b)]
        rows = [
            f"[topology.csv ({l.link_id})] {l.link_id}: {l.device_a} {l.interface_a} <-> "
            f"{l.device_b} {l.interface_b}, IGP metric {l.igp_metric}, {l.capacity_gbps} Gbps"
            for l in links
        ]
        sources = [
            Citation(
                type="topology",
                ref=f"topology.csv ({l.link_id})",
                detail=f"{l.device_a} {l.interface_a} <-> {l.device_b} {l.interface_b}",
            )
            for l in links
        ]
        if dev is None:
            single = [d for d in store.devices if store.graph.degree(d) == 1]
            tail = f"Single-homed (one link only): {', '.join(single)}." if single else "Every router has two or more links."
            return "\n".join([f"{len(links)} links:", *rows, tail]), sources
        blast = store.graph.node_blast_radius(dev.device)
        cut_off = blast["isolated_other_devices"]
        impact = (
            f"{', '.join(cut_off)} would lose every path to the other routers"
            if cut_off
            else "every other router would still have a path"
        )
        return "\n".join(
            [
                f"{dev.device} ({dev.role}, {dev.site}) has {len(links)} link(s):",
                *rows,
                f"If {dev.device} failed, links {', '.join(blast['affected_link_ids'])} would go down and {impact}.",
            ]
        ), sources

    @tool(response_format="content_and_artifact", parse_docstring=True)
    def simulate_link_failure(link_id: str) -> Result:
        """What-if: fail one link, rerun shortest paths over the IGP metrics, and list the router pairs whose path changes or that lose their connection.

        Args:
            link_id: A link from topology.csv, L1 to L7.
        """
        try:
            sim = store.simulate_link_failure(link_id.strip())
        except ValueError:
            return f"There is no link {link_id!r}. Links: {', '.join(l.link_id for l in store.links)}.", []
        ref = f"topology.csv ({sim.failed_link_id})"
        if sim.isolated_devices:
            verb = "is" if len(sim.isolated_devices) == 1 else "are"
            outcome = (
                f"{', '.join(sim.isolated_devices)} {verb} cut off and "
                f"{sim.disconnected_pair_count} router pairs lose their connection"
            )
        else:
            outcome = f"no router is cut off and {sim.affected_pair_count} router pairs reroute"
        rows = []
        for c in sim.changes:
            before = f"{' > '.join(c.before_path)} (cost {c.before_cost})"
            after = (
                "no path"
                if c.after_path is None
                else f"{' > '.join(c.after_path)} (cost {c.after_cost}, +{c.cost_delta})"
            )
            rows.append(f"- {c.source} to {c.target}: {before} becomes {after}")
        heading = f"If [{ref}] {sim.failed_link_id} ({sim.device_a} <-> {sim.device_b}) fails, {outcome}:"
        return "\n".join([heading, *rows]), [
            Citation(type="topology", ref=ref, detail=f"{sim.device_a} <-> {sim.device_b}")
        ]

    return [
        list_findings,
        get_policies,
        read_config,
        get_inventory,
        get_topology,
        simulate_link_failure,
        list_advisories,
    ]
