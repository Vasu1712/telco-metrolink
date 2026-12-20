# MetroLink network primer

You don't need telecom experience for this assignment. This primer explains everything you need to know about the network and the rules.

## 1. The network

MetroLink is a fictional regional operator with six routers in three cities.

```
                 [PE1]  Bengaluru
                 /    \
               L1      L2
               /        \
   Bengaluru [P1]---L4---[P3] Chennai
               |           |
               L3          L6
               |           |
   Hyderabad [P2]---L5---[P4] Chennai
               |
               L7
               |
             [PE2]  Hyderabad
```

- **P (Provider) routers** (P1–P4) form the **core**. They carry traffic between other routers.
- **PE (Provider Edge) routers** (PE1, PE2) sit at the **edge**. They connect to customers and to upstream internet providers.
- Link details (interfaces, IGP metric, capacity) are in `topology.csv`. Device details (role, model, software version, site, loopback) are in `inventory.csv`.

## 2. How to read the configs

The files in `configs/` are Cisco IOS-XR style running configurations. They're plain text, organised in indented blocks, with `!` as a separator.

| Block | What it means |
|---|---|
| `hostname P1` | The device name |
| `interface HundredGigE0/0/0/1` | A 100 Gbps port. Settings indented below it (`mtu`, `ipv4 address`, `description`) belong to that port |
| `interface Loopback0` | A virtual interface used as the router's stable identity |
| `ntp`, `logging`, `ssh server`, `telnet ...`, `aaa ...`, `tacacs-server ...` | Management settings: time, logs, remote access, login |
| `router isis CORE` | The internal routing protocol (see section 3). Interfaces listed under it take part in routing |
| `segment-routing` and `prefix-sid index N` | Segment routing: each router's loopback gets a unique index, which becomes its label (16000 + index) |
| `router bgp 65001` | BGP (Border Gateway Protocol), which exchanges routes with other networks. MetroLink's AS (Autonomous System) number is 65001 |
| `neighbor X` / `remote-as N` | A BGP peer. If `remote-as` differs from 65001, it's an **external (eBGP)** peer; if it's 65001, it's **internal (iBGP)** |

Secrets have been replaced with `<REDACTED>`.

## 3. The concepts behind the rules

- **IS-IS (Intermediate System to Intermediate System)** is the internal routing protocol. Routers on both ends of each link form an "adjacency" and share a map of the network. Each interface under `router isis` has a **metric** (cost).
- **BFD (Bidirectional Forwarding Detection)** detects a failed link in milliseconds.
- **TI-LFA (Topology-Independent Loop-Free Alternate)** pre-computes a backup path for every destination. When a link fails, traffic switches to the backup in about 50 ms. It's enabled per interface with `fast-reroute per-prefix ti-lfa`.
- **Segment routing prefix-SID** is a unique number per router. If two routers use the same index, traffic meant for one can be delivered to the other.
- **MTU (Maximum Transmission Unit)** is the largest packet an interface accepts. Both ends of a link must agree.
- **Maximum-prefix** caps how many routes a BGP peer may send. It's a safety net against an upstream provider accidentally sending far too many routes.
- **Telnet vs SSH:** Telnet is unencrypted remote login and must not be used. SSH is the secure replacement.
- **NTP and syslog:** synchronised time and central logs are essential for investigating incidents and for audits.
- **Redundancy:** a router connected to the rest of the network by only one link is a single point of failure. If that link fails, the router and its customers are cut off.

## 4. Device criticality

How important each device is (its criticality) is your call. Think about how much traffic and how many customers depend on it, and explain your choice.

## 5. Questions an engineer might ask your assistant

- "Which devices are non-compliant, and what should I fix first?"
- "Why is the TI-LFA finding risky?"
- "What's connected to P2, and which links would be affected if it failed?"
- "Show me the config lines that caused the finding on PE1."
- "Which devices are in Chennai?"
