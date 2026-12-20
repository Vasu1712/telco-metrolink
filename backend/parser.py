from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

import yaml

from backend.models import (
    BgpNeighborConfig,
    ConfigLine,
    DeviceModel,
    InterfaceConfig,
    IsisInterfaceConfig,
    LinkModel,
)


def load_rules(rules_path: Path) -> dict[str, Any]:
    with rules_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_inventory(inventory_path: Path) -> list[dict[str, str]]:
    with inventory_path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_topology(topology_path: Path) -> list[LinkModel]:
    links: list[LinkModel] = []
    with topology_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            links.append(
                LinkModel(
                    link_id=row["link_id"].strip(),
                    device_a=row["device_a"].strip(),
                    interface_a=row["interface_a"].strip(),
                    device_b=row["device_b"].strip(),
                    interface_b=row["interface_b"].strip(),
                    igp_metric=int(row["igp_metric"]),
                    capacity_gbps=int(row["capacity_gbps"]),
                )
            )
    return links


def _indent_level(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def parse_ios_xr_config(
    config_path: Path,
    inventory_row: dict[str, str],
) -> DeviceModel:
    """Parse a Cisco IOS-XR running config preserving 1-based line numbers."""
    text = config_path.read_text(encoding="utf-8")
    raw_lines = [
        ConfigLine(line_number=idx, text=line.rstrip("\r\n"))
        for idx, line in enumerate(text.splitlines(), start=1)
    ]

    device = DeviceModel(
        device=inventory_row["device"].strip(),
        role=inventory_row["role"].strip(),
        model=inventory_row["model"].strip(),
        os=inventory_row["os"].strip(),
        os_version=inventory_row["os_version"].strip(),
        site=inventory_row["site"].strip(),
        loopback=inventory_row["loopback"].strip(),
        config_file=config_path.name,
        raw_lines=raw_lines,
    )

    n = len(raw_lines)
    i = 0

    while i < n:
        cl = raw_lines[i]
        stripped = cl.text.strip()
        indent = _indent_level(cl.text)

        if not stripped or stripped.startswith("!"):
            i += 1
            continue

        # Top-level statements (indent == 0)
        if indent == 0:
            # Telnet server detection (any VRF, ipv4/ipv6)
            if re.match(r"^telnet\b.*\bserver\b", stripped):
                device.telnet_lines.append(cl)

            # SSH server v2
            elif re.match(r"^ssh\s+server\s+v2\b", stripped):
                device.ssh_v2_lines.append(cl)

            # Remote syslog (logging <ip> ...)
            elif re.match(r"^logging\s+(\d{1,3}(?:\.\d{1,3}){3})\b", stripped):
                match = re.match(r"^logging\s+(\d{1,3}(?:\.\d{1,3}){3})\b", stripped)
                if match:
                    device.syslog_servers.append(match.group(1))
                    device.syslog_lines.append(cl)

            # TACACS+ host
            elif re.match(r"^tacacs-server\s+host\s+(\S+)", stripped):
                match = re.match(r"^tacacs-server\s+host\s+(\S+)", stripped)
                if match:
                    device.tacacs_servers.append(match.group(1))

            # AAA TACACS+ group
            elif re.match(r"^aaa\s+group\s+server\s+tacacs\+\s+(\S+)", stripped):
                match = re.match(r"^aaa\s+group\s+server\s+tacacs\+\s+(\S+)", stripped)
                if match:
                    device.tacacs_groups.append(match.group(1))

            # AAA authentication login
            elif stripped.startswith("aaa authentication login"):
                device.aaa_login_lines.append(cl)

            # NTP block
            elif stripped == "ntp":
                device.ntp_lines.append(cl)
                j = i + 1
                while j < n and (
                    _indent_level(raw_lines[j].text) > 0
                    or raw_lines[j].text.strip() == ""
                ):
                    sub = raw_lines[j].text.strip()
                    if sub == "!":
                        break
                    device.ntp_lines.append(raw_lines[j])
                    m_srv = re.match(r"^server\s+(\S+)", sub)
                    if m_srv:
                        device.ntp_servers.append(m_srv.group(1))
                    j += 1
                i = j
                continue

            # Key chain block
            elif stripped.startswith("key chain "):
                chain_name = stripped.split("key chain ", 1)[1].strip()
                block_lines = [cl]
                j = i + 1
                while j < n:
                    sub = raw_lines[j].text.strip()
                    if _indent_level(raw_lines[j].text) == 0 and sub:
                        break
                    block_lines.append(raw_lines[j])
                    j += 1
                device.key_chains[chain_name] = block_lines
                i = j
                continue

            # Top-level interface block
            elif stripped.startswith("interface "):
                iface_name = stripped.split("interface ", 1)[1].strip()
                block_lines = [cl]
                desc = None
                mtu = None
                ipv4 = None
                j = i + 1
                while j < n:
                    sub_cl = raw_lines[j]
                    sub = sub_cl.text.strip()
                    if _indent_level(sub_cl.text) == 0 and sub:
                        break
                    if sub and sub != "!":
                        block_lines.append(sub_cl)
                        if sub.startswith("description "):
                            desc = sub.split("description ", 1)[1].strip()
                        elif sub.startswith("mtu "):
                            try:
                                mtu = int(sub.split()[1])
                            except ValueError:
                                pass
                        elif sub.startswith("ipv4 address "):
                            ipv4 = sub.split("ipv4 address ", 1)[1].strip()
                    j += 1
                device.interfaces[iface_name] = InterfaceConfig(
                    name=iface_name,
                    description=desc,
                    mtu=mtu,
                    ipv4_address=ipv4,
                    line_start=block_lines[0].line_number,
                    line_end=block_lines[-1].line_number,
                    raw_lines=block_lines,
                )
                i = j
                continue

            # Router IS-IS block
            elif stripped.startswith("router isis "):
                device.isis_process = stripped.split("router isis ", 1)[1].strip()
                j = i + 1
                while j < n:
                    sub_cl = raw_lines[j]
                    sub = sub_cl.text.strip()
                    sub_indent = _indent_level(sub_cl.text)
                    if sub_indent == 0 and sub and sub != "!":
                        break
                    if sub_indent == 0 and sub == "!":
                        j += 1
                        break
                    if sub_indent == 1 and sub.startswith("lsp-password"):
                        device.isis_lsp_password_lines.append(sub_cl)
                    elif sub_indent == 1 and sub.startswith("interface "):
                        isis_iface_name = sub.split("interface ", 1)[1].strip()
                        iface_lines = [sub_cl]
                        passive = False
                        p2p = False
                        hello_kc = None
                        bfd_fast = False
                        ti_lfa = False
                        metric = None
                        sid_idx = None
                        k = j + 1
                        while k < n:
                            inner_cl = raw_lines[k]
                            inner = inner_cl.text.strip()
                            inner_indent = _indent_level(inner_cl.text)
                            if inner_indent <= 1 and inner:
                                break
                            if inner and inner != "!":
                                iface_lines.append(inner_cl)
                                if inner == "passive":
                                    passive = True
                                elif inner == "point-to-point":
                                    p2p = True
                                elif inner.startswith("hello-password keychain "):
                                    hello_kc = inner.split("hello-password keychain ", 1)[1].strip()
                                elif inner.startswith("bfd fast-detect"):
                                    bfd_fast = True
                                elif inner == "fast-reroute per-prefix ti-lfa":
                                    ti_lfa = True
                                elif re.match(r"^metric\s+(\d+)$", inner):
                                    metric = int(inner.split()[1])
                                elif re.match(r"^prefix-sid\s+index\s+(\d+)$", inner):
                                    sid_idx = int(inner.split()[-1])
                            k += 1
                        device.isis_interfaces[isis_iface_name] = IsisInterfaceConfig(
                            name=isis_iface_name,
                            passive=passive,
                            point_to_point=p2p,
                            hello_password_keychain=hello_kc,
                            bfd_fast_detect=bfd_fast,
                            ti_lfa=ti_lfa,
                            metric=metric,
                            prefix_sid_index=sid_idx,
                            line_start=iface_lines[0].line_number,
                            line_end=iface_lines[-1].line_number,
                            raw_lines=iface_lines,
                        )
                        j = k
                        continue
                    j += 1
                i = j
                continue

            # Router BGP block
            elif stripped.startswith("router bgp "):
                try:
                    device.bgp_local_as = int(stripped.split()[2])
                except (IndexError, ValueError):
                    device.bgp_local_as = None
                j = i + 1
                while j < n:
                    sub_cl = raw_lines[j]
                    sub = sub_cl.text.strip()
                    sub_indent = _indent_level(sub_cl.text)
                    if sub_indent == 0 and sub and sub != "!":
                        break
                    if sub_indent == 0 and sub == "!":
                        j += 1
                        break
                    if sub_indent == 1 and sub.startswith("neighbor "):
                        nbr_ip = sub.split("neighbor ", 1)[1].strip()
                        nbr_lines = [sub_cl]
                        remote_as = None
                        nbr_desc = None
                        max_pfx = None
                        rp_in = None
                        rp_out = None
                        k = j + 1
                        while k < n:
                            inner_cl = raw_lines[k]
                            inner = inner_cl.text.strip()
                            inner_indent = _indent_level(inner_cl.text)
                            if inner_indent <= 1 and inner:
                                break
                            if inner and inner != "!":
                                nbr_lines.append(inner_cl)
                                if inner.startswith("remote-as "):
                                    try:
                                        remote_as = int(inner.split()[1])
                                    except ValueError:
                                        pass
                                elif inner.startswith("description "):
                                    nbr_desc = inner.split("description ", 1)[1].strip()
                                elif inner.startswith("maximum-prefix "):
                                    try:
                                        max_pfx = int(inner.split()[1])
                                    except ValueError:
                                        pass
                                elif re.match(r"^route-policy\s+(\S+)\s+in$", inner):
                                    rp_in = inner.split()[1]
                                elif re.match(r"^route-policy\s+(\S+)\s+out$", inner):
                                    rp_out = inner.split()[1]
                            k += 1
                        is_ebgp = (
                            remote_as is not None
                            and device.bgp_local_as is not None
                            and remote_as != device.bgp_local_as
                        )
                        device.bgp_neighbors.append(
                            BgpNeighborConfig(
                                neighbor_ip=nbr_ip,
                                remote_as=remote_as,
                                description=nbr_desc,
                                is_ebgp=is_ebgp,
                                maximum_prefix=max_pfx,
                                route_policy_in=rp_in,
                                route_policy_out=rp_out,
                                line_start=nbr_lines[0].line_number,
                                line_end=nbr_lines[-1].line_number,
                                raw_lines=nbr_lines,
                            )
                        )
                        j = k
                        continue
                    j += 1
                i = j
                continue

        i += 1

    return device


def load_network_data(data_dir: Path) -> tuple[dict[str, DeviceModel], list[LinkModel], dict[str, Any]]:
    inventory_rows = load_inventory(data_dir / "inventory.csv")
    links = load_topology(data_dir / "topology.csv")
    rules_doc = load_rules(data_dir / "rules.yaml")

    devices: dict[str, DeviceModel] = {}
    for row in inventory_rows:
        dev_name = row["device"].strip()
        cfg_path = data_dir / "configs" / f"{dev_name}.txt"
        devices[dev_name] = parse_ios_xr_config(cfg_path, row)

    return devices, links, rules_doc
