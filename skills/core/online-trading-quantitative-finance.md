---
name: online-trading-quantitative-finance
title: "Quantitative Finance, Algorithmic Trading & Portfolio Risk Management"
category: "Quantitative Finance & Algorithmic Trading"
triggers: ["online-trading-quantitative-finance", "online trading quantitative finance", "execute_online_trading_strategy", "query_trading_portfolio_and_risk", "transfer_trading_funds"]
required_tools: ["execute_online_trading_strategy", "query_trading_portfolio_and_risk", "transfer_trading_funds"]
hard_rail_tier: 1
---

# Quantitative Finance, Algorithmic Trading & Portfolio Risk Management

- **Skill Identifier**: `online-trading-quantitative-finance`
- **Domain Category**: Quantitative Finance & Algorithmic Trading
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `online-trading-quantitative-finance`, `online trading quantitative finance`, `execute_online_trading_strategy`, `query_trading_portfolio_and_risk`, `transfer_trading_funds`

## Summary & Architectural Blueprint
Doctoral-level algorithmic trading systems: Markowitz Mean-Variance optimization, Fractional Kelly Criterion position sizing, Black-Litterman models, 95% 1-day VaR/CVaR risk analytics, Alpaca API integration, KEM Wallet & Visa funds transfer, and asynchronous execution with circuit breakers.

## Required Tools & Entrypoints
- `execute_online_trading_strategy`
- `query_trading_portfolio_and_risk`
- `transfer_trading_funds`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
