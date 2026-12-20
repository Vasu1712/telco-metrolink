# Take-home assignment: Full Stack AI Forward Deployed Engineer (Telco)

**Time box:** 4–6 hours. Please don't spend more; we value judgement about what to leave out.
**Stack:** your choice. You may use any LLM (Large Language Model) API or a local model.

## The scenario

You're deployed at **MetroLink**, a regional telecom operator. Their network team audits router configurations by hand in spreadsheets, and they keep missing risky misconfigurations. They want a small tool that **finds config and compliance risks, explains them, and answers engineers' questions** about the network.

Start with `network_primer.md`. It explains everything you need, and telecom experience isn't required.

## What's in this pack

| File | Contents |
|---|---|
| `configs/*.txt` | Running configurations for 6 routers (PE1, PE2, P1, P2, P3, P4), Cisco IOS-XR style |
| `topology.csv` | Links: device and interface at each end, IGP (Interior Gateway Protocol) metric, capacity |
| `inventory.csv` | Device, role (PE = Provider Edge, P = Provider core), model, OS version, site, loopback |
| `rules.yaml` | 10 compliance rules: 8 checked per device, 2 that need several devices (`scope: network`) |
| `network_primer.md` | A plain-language guide to the network, the config format and the rules |

## What to build

### Core (required)

1. **Parse and model.** Parse the configs plus the CSVs into a structured model of the network: devices, interfaces, links and settings. A small **graph** (devices as nodes, links as edges) is encouraged.
2. **Rule engine.** Evaluate every rule in `rules.yaml` against every applicable device or link, including both `scope: network` rules. Each finding should point to the **evidence**: the device, and the config lines (or missing lines) responsible.
3. **Risk score.** Use the severity weights from `rules.yaml`, and choose a criticality for each device. Produce a per-device risk score and an overall compliance percentage. Explain your formula.
4. **Web app.**
   - A **backend API** exposing findings, scores and the network graph.
   - A **frontend** with a findings table (filterable by device and severity) and a simple topology view showing device risk.
5. **AI assistant.** A chat panel where an engineer can ask questions like those in section 5 of the primer. Answers must be **grounded**: the assistant gets its facts by calling your API or tools, not from the LLM's memory, and it **cites the findings or config lines** it used. If it can't answer from the data, it should say so.

### Bonus (pick one at most)

- **What-if simulation:** fail a chosen link, rerun shortest-path calculation over the IGP metrics, and show which device-to-device paths change.
- **Fix drafting:** the assistant drafts the corrective config for a finding, clearly marked "for human review", never applied automatically.
- **Customer-ready report:** a one-click PDF or HTML audit report for MetroLink's management.

Beyond the 10 rules, a thoughtful engineer may notice **other real-world risks** in this network. Mention any you find.

## Deliverables

1. A **Git repository** with a README covering how to run it (one command preferred, e.g. Docker Compose), your design, the trade-offs you made, and what you'd do next.
2. A **5-minute demo video**, recorded as if presenting to MetroLink's network manager rather than to engineers.
3. A **one-page note** covering how you'd take this to production at a real operator: data access, security, scale to 10,000 devices, and keeping a human in the loop.

## Rules of the road

- Never let the AI change configs automatically. It may only recommend.
- If you use an LLM API, tell us which one, and include a mock or replay mode so we can run the app without a key.
- Shortcuts are fine if you name them in the README.
- All data in this pack is fictional.

## How we'll evaluate

Correctness of findings, data model and design, quality and groundedness of the AI assistant, full-stack execution, communication (demo and note), and telecom judgement.

Good luck, and have fun with it.