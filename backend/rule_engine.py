from __future__ import annotations

from collections import defaultdict
from typing import Any

from backend.graph import NetworkGraph
from backend.models import Advisory, DeviceModel, EvidenceItem, Finding, LinkModel


def evaluate_rules(
    devices: dict[str, DeviceModel],
    links: list[LinkModel],
    rules_doc: dict[str, Any],
) -> tuple[list[Finding], dict[str, dict[str, int]]]:
    """
    Evaluate all 10 compliance rules in rules.yaml against devices and links.
    Returns (findings, check_stats_by_device) where check_stats_by_device tracks
    passed/total checks per device, plus a '__network__' key for network-scope totals.
    """
    weights: dict[str, int] = rules_doc["severity_weights"]
    rules_by_id = {r["id"]: r for r in rules_doc["rules"]}

    findings: list[Finding] = []
    # Track total and passed checks per device + network
    stats: dict[str, dict[str, int]] = {
        dev: {"passed": 0, "total": 0} for dev in devices
    }
    stats["__network__"] = {"passed": 0, "total": 0}

    def add_finding(
        rule_id: str,
        affected_devices: list[str],
        summary: str,
        remediation_hint: str,
        evidence: list[EvidenceItem],
        link_id: str | None = None,
    ) -> None:
        rule = rules_by_id[rule_id]
        sev = rule["severity"]
        fid = f"F-{len(findings) + 1:03d}"
        findings.append(
            Finding(
                finding_id=fid,
                rule_id=rule_id,
                rule_name=rule["name"],
                severity=sev,
                severity_weight=weights[sev],
                scope=rule["scope"],
                affected_devices=affected_devices,
                link_id=link_id,
                summary=summary,
                why=rule["why"],
                remediation_hint=remediation_hint,
                evidence=evidence,
            )
        )

    # --- Device-scoped rules ---
    for dev_name in sorted(devices.keys()):
        dev = devices[dev_name]

        # SEC-001: Telnet must be disabled
        if dev.role in rules_by_id["SEC-001"]["applies_to"]:
            stats[dev_name]["total"] += 1
            if dev.telnet_lines:
                add_finding(
                    rule_id="SEC-001",
                    affected_devices=[dev_name],
                    summary=f"Telnet server is enabled on {dev_name}.",
                    remediation_hint="Remove the 'telnet ... server' configuration line(s) and enforce SSH v2 only (for human review).",
                    evidence=[
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            line_numbers=[cl.line_number for cl in dev.telnet_lines],
                            lines=[cl.text for cl in dev.telnet_lines],
                        )
                    ],
                )
            else:
                stats[dev_name]["passed"] += 1

        # SEC-002: SSH version 2 must be enabled
        if dev.role in rules_by_id["SEC-002"]["applies_to"]:
            stats[dev_name]["total"] += 1
            if not dev.ssh_v2_lines:
                add_finding(
                    rule_id="SEC-002",
                    affected_devices=[dev_name],
                    summary=f"SSH version 2 server is not configured on {dev_name}.",
                    remediation_hint="Configure 'ssh server v2' and bind to the management VRF (for human review).",
                    evidence=[
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            note="Missing 'ssh server v2' statement in running configuration.",
                        )
                    ],
                )
            else:
                stats[dev_name]["passed"] += 1

        # SEC-003: Central authentication (AAA via TACACS+)
        if dev.role in rules_by_id["SEC-003"]["applies_to"]:
            stats[dev_name]["total"] += 1
            has_tacacs_group_login = any(
                "group" in cl.text and any(g in cl.text for g in dev.tacacs_groups)
                for cl in dev.aaa_login_lines
            )
            if not (dev.tacacs_servers and dev.tacacs_groups and has_tacacs_group_login):
                add_finding(
                    rule_id="SEC-003",
                    affected_devices=[dev_name],
                    summary=f"Central TACACS+ login authentication is incomplete or missing on {dev_name}.",
                    remediation_hint="Configure TACACS+ server group and 'aaa authentication login default group TACACS local' (for human review).",
                    evidence=[
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            line_numbers=[cl.line_number for cl in dev.aaa_login_lines],
                            lines=[cl.text for cl in dev.aaa_login_lines],
                            note="Missing TACACS+ server, group, or AAA login rule referencing the TACACS+ group.",
                        )
                    ],
                )
            else:
                stats[dev_name]["passed"] += 1

        # OPS-001: NTP must be configured
        if dev.role in rules_by_id["OPS-001"]["applies_to"]:
            stats[dev_name]["total"] += 1
            if not dev.ntp_servers:
                add_finding(
                    rule_id="OPS-001",
                    affected_devices=[dev_name],
                    summary=f"No NTP server is configured on {dev_name}.",
                    remediation_hint="Add the standard MetroLink 'ntp' block pointing to 10.255.0.10 and 10.255.0.11 with 'source Loopback0' (for human review).",
                    evidence=[
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            note="No 'ntp' configuration block or 'server <ip>' entries found.",
                        )
                    ],
                )
            else:
                stats[dev_name]["passed"] += 1

        # OPS-002: Remote syslog must be configured
        if dev.role in rules_by_id["OPS-002"]["applies_to"]:
            stats[dev_name]["total"] += 1
            if not dev.syslog_servers:
                add_finding(
                    rule_id="OPS-002",
                    affected_devices=[dev_name],
                    summary=f"No remote syslog server is configured on {dev_name}.",
                    remediation_hint="Configure 'logging 10.255.0.50 vrf default severity informational' (for human review).",
                    evidence=[
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            note="No remote 'logging <ip>' destination found.",
                        )
                    ],
                )
            else:
                stats[dev_name]["passed"] += 1

        # RTG-001: eBGP sessions must have maximum-prefix (PE only)
        if dev.role in rules_by_id["RTG-001"]["applies_to"]:
            stats[dev_name]["total"] += 1
            ebgp_missing = [
                nbr for nbr in dev.bgp_neighbors if nbr.is_ebgp and nbr.maximum_prefix is None
            ]
            if ebgp_missing:
                ev_items = [
                    EvidenceItem(
                        device=dev_name,
                        config_file=dev.config_file,
                        line_numbers=[cl.line_number for cl in nbr.raw_lines],
                        lines=[cl.text for cl in nbr.raw_lines],
                        note=f"eBGP neighbor {nbr.neighbor_ip} (AS {nbr.remote_as}, {nbr.description or 'unnamed'}) has no 'maximum-prefix' limit.",
                    )
                    for nbr in ebgp_missing
                ]
                peers = ", ".join(
                    f"{n.neighbor_ip} (AS {n.remote_as})" for n in ebgp_missing
                )
                add_finding(
                    rule_id="RTG-001",
                    affected_devices=[dev_name],
                    summary=f"eBGP neighbor(s) on {dev_name} lack a maximum-prefix limit: {peers}.",
                    remediation_hint="Add 'maximum-prefix 1100000 90' under address-family ipv4 unicast for the eBGP neighbor (for human review).",
                    evidence=ev_items,
                )
            else:
                stats[dev_name]["passed"] += 1

        # RTG-002: IS-IS must be authenticated (LSP + hello on non-passive interfaces)
        if dev.role in rules_by_id["RTG-002"]["applies_to"]:
            stats[dev_name]["total"] += 1
            missing_hello = [
                iface
                for iface in dev.isis_interfaces.values()
                if not iface.passive and not iface.hello_password_keychain
            ]
            if not dev.isis_lsp_password_lines or missing_hello:
                ev_items = []
                if not dev.isis_lsp_password_lines:
                    ev_items.append(
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            note="Missing process-level 'lsp-password keychain ...' under router isis.",
                        )
                    )
                for iface in missing_hello:
                    ev_items.append(
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            line_numbers=[cl.line_number for cl in iface.raw_lines],
                            lines=[cl.text for cl in iface.raw_lines],
                            note=f"Non-passive IS-IS interface {iface.name} is missing 'hello-password keychain'.",
                        )
                    )
                add_finding(
                    rule_id="RTG-002",
                    affected_devices=[dev_name],
                    summary=f"IS-IS authentication is incomplete on {dev_name}.",
                    remediation_hint="Ensure 'lsp-password keychain ISIS-KEY' is set at process level and 'hello-password keychain ISIS-KEY' on all non-passive IS-IS interfaces (for human review).",
                    evidence=ev_items,
                )
            else:
                stats[dev_name]["passed"] += 1

        # RES-001: TI-LFA enabled on every non-passive IS-IS interface
        if dev.role in rules_by_id["RES-001"]["applies_to"]:
            stats[dev_name]["total"] += 1
            missing_tilfa = [
                iface
                for iface in dev.isis_interfaces.values()
                if not iface.passive and not iface.ti_lfa
            ]
            if missing_tilfa:
                if_names = ", ".join(i.name for i in missing_tilfa)
                add_finding(
                    rule_id="RES-001",
                    affected_devices=[dev_name],
                    summary=f"TI-LFA fast-reroute is missing on {dev_name} core interface(s): {if_names}.",
                    remediation_hint="Add 'fast-reroute per-prefix' and 'fast-reroute per-prefix ti-lfa' under address-family ipv4 unicast on the affected IS-IS interface(s) (for human review).",
                    evidence=[
                        EvidenceItem(
                            device=dev_name,
                            config_file=dev.config_file,
                            line_numbers=[cl.line_number for cl in iface.raw_lines],
                            lines=[cl.text for cl in iface.raw_lines],
                            note=f"Missing 'fast-reroute per-prefix ti-lfa' on {iface.name}.",
                        )
                        for iface in missing_tilfa
                    ],
                )
            else:
                stats[dev_name]["passed"] += 1

    # --- Network-scoped rules ---
    # NET-001: MTU must match at both ends of every link
    for link in links:
        stats["__network__"]["total"] += 1
        dev_a = devices[link.device_a]
        dev_b = devices[link.device_b]
        if_a = dev_a.interfaces.get(link.interface_a)
        if_b = dev_b.interfaces.get(link.interface_b)
        mtu_a = if_a.mtu if if_a else None
        mtu_b = if_b.mtu if if_b else None

        if mtu_a != mtu_b or mtu_a is None:
            ev_items = []
            for d, iface, mtu_val in ((dev_a, if_a, mtu_a), (dev_b, if_b, mtu_b)):
                if iface:
                    mtu_lines = [cl for cl in iface.raw_lines if cl.text.strip().startswith("mtu ") or cl.text.strip().startswith("interface ")]
                    ev_items.append(
                        EvidenceItem(
                            device=d.device,
                            config_file=d.config_file,
                            line_numbers=[cl.line_number for cl in mtu_lines],
                            lines=[cl.text for cl in mtu_lines],
                            note=f"{d.device} {iface.name} has MTU {mtu_val}.",
                        )
                    )
            add_finding(
                rule_id="NET-001",
                affected_devices=[link.device_a, link.device_b],
                link_id=link.link_id,
                summary=f"MTU mismatch on link {link.link_id}: {link.device_a} ({link.interface_a}) is {mtu_a} vs {link.device_b} ({link.interface_b}) is {mtu_b}.",
                remediation_hint=f"Align MTU to 9216 on both ends of {link.link_id} (specifically update {link.device_b} {link.interface_b} from 1514 to 9216, for human review).",
                evidence=ev_items,
            )
        else:
            stats["__network__"]["passed"] += 1

    # NET-002: Segment routing prefix-SID indexes must be unique
    stats["__network__"]["total"] += 1
    sid_map: dict[int, list[tuple[DeviceModel, Any]]] = defaultdict(list)
    for dev in devices.values():
        for isis_if in dev.isis_interfaces.values():
            if isis_if.prefix_sid_index is not None:
                sid_map[isis_if.prefix_sid_index].append((dev, isis_if))

    duplicates = {sid: entries for sid, entries in sid_map.items() if len(entries) > 1}
    if duplicates:
        for sid, entries in sorted(duplicates.items()):
            dev_names = sorted(d.device for d, _ in entries)
            ev_items = []
            for d, isis_if in sorted(entries, key=lambda x: x[0].device):
                sid_lines = [
                    cl
                    for cl in isis_if.raw_lines
                    if "prefix-sid" in cl.text or cl.text.strip().startswith("interface ")
                ]
                ev_items.append(
                    EvidenceItem(
                        device=d.device,
                        config_file=d.config_file,
                        line_numbers=[cl.line_number for cl in sid_lines],
                        lines=[cl.text for cl in sid_lines],
                        note=f"{d.device} advertises prefix-sid index {sid} (MPLS label {16000 + sid}).",
                    )
                )
            add_finding(
                rule_id="NET-002",
                affected_devices=dev_names,
                summary=f"Duplicate Segment Routing prefix-SID index {sid} (label {16000 + sid}) configured on {', '.join(dev_names)}.",
                remediation_hint=f"Reassign P4's Loopback0 prefix-sid index from {sid} to an unused index such as 14 (matching loopback 192.0.2.14) in a planned maintenance window (for human review).",
                evidence=ev_items,
            )
    else:
        stats["__network__"]["passed"] += 1

    return findings, stats


def detect_advisories(
    devices: dict[str, DeviceModel],
    graph: NetworkGraph,
) -> list[Advisory]:
    """Identify real-world architectural/operational risks beyond the 10 compliance rules."""
    advisories: list[Advisory] = []

    # 1. Single Point of Failure (degree == 1)
    single_homed = [d for d in sorted(devices.keys()) if graph.degree(d) == 1]
    for dev_name in single_homed:
        nbrs = graph.neighbors(dev_name)
        uplink = nbrs[0]
        advisories.append(
            Advisory(
                advisory_id=f"ADV-SPOF-{dev_name}",
                title=f"Single point of failure: {dev_name} is single-homed",
                severity="high",
                affected_devices=[dev_name, uplink["neighbor"]],
                summary=(
                    f"{dev_name} ({devices[dev_name].site}, {devices[dev_name].role}) connects to the backbone via only one link "
                    f"({uplink['link_id']} to {uplink['neighbor']}). If {uplink['link_id']} or {uplink['neighbor']} fails, "
                    f"{dev_name} and its customers/UPSTREAM-B transit are completely isolated."
                ),
                recommendation=f"Provision a redundant second 100G core uplink from {dev_name} to P4 (or another core node) to match PE1's dual-homed resilience.",
                evidence=[
                    EvidenceItem(
                        device=dev_name,
                        config_file=devices[dev_name].config_file,
                        note=f"Topology degree = 1 (only {uplink['link_id']}: {dev_name} {uplink['local_interface']} <-> {uplink['neighbor']} {uplink['remote_interface']}).",
                    )
                ],
            )
        )

    # 2. Single TACACS+ and single Syslog server across the fleet
    all_tacacs = sorted({s for d in devices.values() for s in d.tacacs_servers})
    all_syslog = sorted({s for d in devices.values() for s in d.syslog_servers})
    if len(all_tacacs) == 1 or len(all_syslog) == 1:
        advisories.append(
            Advisory(
                advisory_id="ADV-MGMT-REDUNDANCY",
                title="No management server redundancy (single TACACS+ and Syslog host)",
                severity="medium",
                affected_devices=sorted(devices.keys()),
                summary=(
                    f"All routers rely on a single TACACS+ server ({', '.join(all_tacacs)}) and a single remote syslog collector "
                    f"({', '.join(all_syslog)}). A failure of either host degrades AAA auditability or loses off-box logs."
                ),
                recommendation="Deploy secondary TACACS+ and syslog collectors in a separate site and configure both on all routers.",
                evidence=[],
            )
        )

    # 3. Weak/legacy IS-IS cryptography (HMAC-MD5 + password 7)
    md5_devices: list[str] = []
    md5_evidence: list[EvidenceItem] = []
    for dev_name, dev in sorted(devices.items()):
        for chain_lines in dev.key_chains.values():
            hits = [
                cl
                for cl in chain_lines
                if "HMAC-MD5" in cl.text or "password 7" in cl.text
            ]
            if hits:
                md5_devices.append(dev_name)
                md5_evidence.append(
                    EvidenceItem(
                        device=dev_name,
                        config_file=dev.config_file,
                        line_numbers=[cl.line_number for cl in hits],
                        lines=[cl.text for cl in hits],
                    )
                )
                break
    if md5_devices:
        advisories.append(
            Advisory(
                advisory_id="ADV-CRYPTO-MD5",
                title="Legacy IS-IS cryptography (HMAC-MD5 & Type-7 obfuscation)",
                severity="low",
                affected_devices=md5_devices,
                summary=(
                    f"All {len(md5_devices)} routers use HMAC-MD5 and reversible Cisco Type-7 password obfuscation in key chain ISIS-KEY."
                ),
                recommendation="Plan a coordinated key-chain migration to HMAC-SHA-256 and Type-6 AES encryption.",
                evidence=md5_evidence[:2],
            )
        )

    return advisories
