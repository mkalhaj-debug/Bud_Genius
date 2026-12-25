---
name: extract-wisdom-alpha
description: Content-adaptive extraction of insights, mandatory contrarian takes, 2-minute takeaways, and ranked net-new highest-alpha ideas from local files, transcripts, YouTube URLs, articles, or pasted text. Adapted from MIT-licensed LifeOS ExtractWisdom for Bud_Genius Pure-Gemini.
---

# Content-Adaptive Wisdom & High-Alpha Extraction (`execute_cognitive_framework`)

Distills high-signal ideas from articles, documents (`@filepath`), YouTube videos (via `youtube_transcript_api`), or raw text without forcing rigid boilerplate headers.

## Modes
- **`/extractwisdom <source>` or `/ew <source>`**: Dynamically creates sections matching what the content actually holds, always surfaces genuine **Contrarian / Non-Consensus Takes** when present, and closes with **If You Only Have 2 Minutes** and a **One-Sentence Takeaway**.
- **`/ea <source>` (`extract_alpha`)**: Returns N short, ranked, net-new highest-alpha ideas tailored for an already well-read reader (strictly grounded in the source; never fabricates claims).
