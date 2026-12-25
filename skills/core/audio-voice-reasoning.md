---
name: audio-voice-reasoning
title: "Audio Perception, Speech Recognition & Multimodal Voice Reasoning"
category: "Audio & Speech Reasoning"
triggers: ["audio-voice-reasoning", "audio voice reasoning", "record_microphone_sample", "synthesize_voice_speech", "audio_voice_reasoning_pipeline"]
required_tools: ["record_microphone_sample", "synthesize_voice_speech", "audio_voice_reasoning_pipeline"]
hard_rail_tier: 1
---

# Audio Perception, Speech Recognition & Multimodal Voice Reasoning

- **Skill Identifier**: `audio-voice-reasoning`
- **Domain Category**: Audio & Speech Reasoning
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `audio-voice-reasoning`, `audio voice reasoning`, `record_microphone_sample`, `synthesize_voice_speech`, `audio_voice_reasoning_pipeline`

## Summary & Architectural Blueprint
Microphone audio ingestion, acoustic token reasoning with Gemini Multimodal Audio, local Speech-to-Text via speech_recognition, and asynchronous Text-to-Speech vocalization using Windows SAPI and pyttsx3.

## Required Tools & Entrypoints
- `record_microphone_sample`
- `synthesize_voice_speech`
- `audio_voice_reasoning_pipeline`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
