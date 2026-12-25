---
name: dart-native-assets-ffi
title: "Dart Native Assets & FFI Bindings"
category: "Mobile & Cross-Platform"
triggers: ["dart-native-assets-ffi", "dart native assets ffi", "manage_flutter_architecture"]
required_tools: ["manage_flutter_architecture"]
hard_rail_tier: 1
---

# Dart Native Assets & FFI Bindings

- **Skill Identifier**: `dart-native-assets-ffi`
- **Domain Category**: Mobile & Cross-Platform
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `dart-native-assets-ffi`, `dart native assets ffi`, `manage_flutter_architecture`

## Summary & Architectural Blueprint
Compiling C/C++ libraries via Dart hook/build.dart, package:native_toolchain_c, package:ffigen automated binding generation, and cross-platform native interop.

## Required Tools & Entrypoints
- `manage_flutter_architecture`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
