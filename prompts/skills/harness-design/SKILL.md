---
name: harness-design
description: Prepare a design or implementation plan for an architectural change, migration, or uncertain cross-component interface.
---

# Design a change

1. Collect the user-visible contract, relevant existing interfaces, data ownership, and project constraints. Follow a real call path and identify how it is tested.
2. Identify the decisions with a meaningful cost of reversal. Compare feasible options using the current project as evidence.
3. Specify the recommended interfaces, affected files, ordering, compatibility or rollout requirements, failure recovery, and checks. Keep implementation work out of a plan-only task.
4. When delegation is authorized, split independent evidence gathering into bounded questions. Resolve contradictions against the code before presenting a recommendation.
