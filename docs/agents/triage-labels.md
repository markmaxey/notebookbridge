# Triage Labels

The skills speak in terms of canonical triage state and category roles. This file maps those roles to the actual GitHub label strings synchronized on `markmaxey/notebookbridge`.

| Role in skills | Label in GitHub Issues | Meaning |
| --- | --- | --- |
| `needs-triage` | `needs-triage` | Maintainer or agent needs to evaluate this issue |
| `needs-info` | `needs-info` | Waiting on reporter for more information |
| `ready-for-agent` | `ready-for-agent` | Fully specified and approved for automated agent execution |
| `ready-for-human` | `ready-for-human` | Requires human implementation, judgment, or manual access |
| `awaiting-verification` | `awaiting-verification` | Fix implemented (`Refs #N`) and awaiting issue author verification |
| `wontfix` | `wontfix` | Will not be actioned |
| `bug` | `bug` | Reproducible defect or regression |
| `enhancement` | `enhancement` | Feature request or improvement |
| `duplicate` | `duplicate` | Duplicate of an existing issue or PR |

When a skill mentions a role (e.g. "apply the AFK-ready triage label"), use the corresponding label string from this table via `gh issue edit <N> --add-label ...`.
