---
name: redteam-adversarial-analysis
description: Stress-test ideas, plans, strategies, and architectures by extracting atomic claims, attacking them from opposing adversarial angles, ranking fatal flaws by severity, and producing a steelman, strongest counter-argument, and Hard-Rail-compliant remediation. Adapted from MIT-licensed LifeOS RedTeam for Bud_Genius Pure-Gemini.
---

# Adversarial Red-Team Analysis (`execute_cognitive_framework`)

Defensive stress-testing of plans, bets, architectures, and arguments before committing resources. Strictly non-offensive — evaluates ideas and designs, never attacks live external systems (Hard-Rail Rules 4–6). Invoked via `/redteam <plan or idea>`.

## Method
1. **Atomic Claims**: Extract the load-bearing claims the plan collapses without.
2. **Adversarial Attack**: Probe each load-bearing claim across technical, economic, operational, strategic, and long-horizon risk vectors. Discard low-value nitpicks.
3. **Severity Ranking**: Rank surviving flaws as `CRITICAL`, `HIGH`, or `MEDIUM`, tying each finding to the exact claim it breaks.
4. **Steelman vs. Strongest Counter-Argument**: Present the sharpest defense and sharpest falsifier side by side.
5. **Constraint-Compliant Remediation**: Propose concrete fixes that honor stated budgets, legal walls, and Hard-Rail invariants.
