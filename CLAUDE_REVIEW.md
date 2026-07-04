# Claude Review

---

## v0.1.0 — Initial Scaffold
*2026-07-04*
*Rating: 6.5/10 as a tool, 8/10 as a project foundation*

### What Changed
Scaffold only. Framework docs, data models, all six source files, first search config. No working scraper yet — CycleTrader and Craigslist scrapers are stubbed with the right interface but need real CSS selectors from live pages.

### What's Good
- Architecture is clean. The config-driven approach is correct — domain knowledge in YAML, pipeline in Python. Adding a new search topic genuinely requires zero code changes.
- The data model is well-scoped. `RawListing → DetectedMod → ScoredListing` is the right abstraction chain.
- Image analysis via Vision is the differentiating feature. Most buyers skip photos or don't know what they're looking at. This is where the tool earns its keep.
- The `.searchresults/` gitignore convention is the right call — results are ephemeral and user-local, configs are the IP.

### What Needs Work
- **Scrapers are not tested against live sites.** CSS selectors for CycleTrader will break the moment they change their HTML. Need to validate against real pages before calling v0.1.0 usable.
- **No rate limiting yet.** Craigslist will block after ~20 requests without randomized delays. The stub has a placeholder but it's not real.
- **No resume/checkpoint.** If a 100-listing run fails at listing 80, it restarts from zero. Need incremental save to raw/ before analysis.
- **Condition score is vague.** "LLM judgment 0–10" is fine for v0.1 but needs a concrete rubric in the prompt by v0.2 or scores will be inconsistent across runs.

### Long-Term Concerns
- Facebook Marketplace is the highest-volume source and it requires auth. The workaround (Playwright with saved session) works but adds credential storage complexity that conflicts with the secret-scanner hook. Needs a real plan.
- CycleTrader's terms of service allows personal use scraping but not commercial redistribution. Fine for this use case; document it if the tool goes public.
- Image analysis cost scales linearly. At 10 photos × 100 listings × $0.002/image = $2/run. Fine now. If the tool gets used for high-volume searches (real estate, used cars) the cost model needs a photo-cap config option.
