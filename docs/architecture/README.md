# C4 & 4+1 Architecture Documentation

Architectural views combining C4 levels (`1`–`3`) and Kruchten 4+1 views (`4`–`8`), with [Mermaid](https://mermaid.js.org) diagrams validated offline and locally.

```mermaid
flowchart TB
    P1["1_Project_Overview.md"] --> P2["2_Architecture_Overview.md"]
    P2 --> P3["3_Workflow_Overview.md"]
    P2 --> P4["4_Logical_View.md"]
    P2 --> P5["5_Process_View.md"]
    P2 --> P6["6_Development_View.md"]
    P2 --> P7["7_Physical_View.md"]
    P3 & P4 & P5 & P6 & P7 --> P8["8_Scenarios_View.md"]
```

## Files

| View | Description |
| :--- | :--- |
| [1_Project_Overview.md](1_Project_Overview.md) | Project scope, technology stack, and high-level structure |
| [2_Architecture_Overview.md](2_Architecture_Overview.md) | C4 System Context, Container, and Component diagrams |
| [3_Workflow_Overview.md](3_Workflow_Overview.md) | End-to-end ingestion, GUI, media STT, and Stage C PR review workflows |
| [4_Logical_View.md](4_Logical_View.md) | Domain models, protocols, and class relationships |
| [5_Process_View.md](5_Process_View.md) | Runtime concurrency, checkpointing, and error-handling flows |
| [6_Development_View.md](6_Development_View.md) | Package layering, `uv` dependency groups, and BDD test boundaries |
| [7_Physical_View.md](7_Physical_View.md) | Deployment topology, local storage, browser runtime, and CI targets |
| [8_Scenarios_View.md](8_Scenarios_View.md) | Capability→Feature affinity atlas and verification quality targets |
