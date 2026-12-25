---
name: google-veo-omni-flash-video
title: "Google Veo / Gemini Omni 1.2 Flash Video Generation, Keyframe Transitions & Editing"
category: "Google Creative Suite & Generative Video"
triggers: ["google-veo-omni-flash-video", "google veo omni flash video", "generate_veo_omni_flash_video"]
required_tools: ["generate_veo_omni_flash_video"]
hard_rail_tier: 1
---

# Google Veo / Gemini Omni 1.2 Flash Video Generation, Keyframe Transitions & Editing

- **Skill Identifier**: `google-veo-omni-flash-video`
- **Domain Category**: Google Creative Suite & Generative Video
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `google-veo-omni-flash-video`, `google veo omni flash video`, `generate_veo_omni_flash_video`

## Summary & Architectural Blueprint
Text-to-video (3s-15s), first/last-frame transitions (3s-10s), clip extension up to 30s, reference-to-video, audio stripping, and turn-by-turn editing at 360p/720p/1080p/4K via gemini-omni-1.2-flash.

## Required Tools & Entrypoints
- `generate_veo_omni_flash_video`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
