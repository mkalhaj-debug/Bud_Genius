---
name: google-lyria-3-5-music-studio
title: "Google Lyria 3.5 Full-Song Music, Lyrics & Soundtrack Synthesis"
category: "Google Creative Suite & Generative Audio"
triggers: ["google-lyria-3-5-music-studio", "google lyria 3 5 music studio", "compose_lyria_music"]
required_tools: ["compose_lyria_music"]
hard_rail_tier: 1
---

# Google Lyria 3.5 Full-Song Music, Lyrics & Soundtrack Synthesis

- **Skill Identifier**: `google-lyria-3-5-music-studio`
- **Domain Category**: Google Creative Suite & Generative Audio
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `google-lyria-3-5-music-studio`, `google lyria 3 5 music studio`, `compose_lyria_music`

## Summary & Architectural Blueprint
Composes full-length songs, vocals/lyrics, and 30s loops via lyria-3.5 and lyria-3-clip-preview with arrangement sheets and local harmonic WAV synthesis fallback.

## Required Tools & Entrypoints
- `compose_lyria_music`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
