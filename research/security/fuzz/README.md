# fuzz/ — raw LLM session artifacts (not maintained docs)

The files in this directory (`bundle*_prompt.md`, `bundle*_output*.md`,
`synthesis_*.md`, and the `v2/`, `v2_bundle2/` subdirectories) are **raw, unedited
model prompt/output captures** from fuzz-target brainstorming sessions. They are kept as
provenance only.

- They are **not authored findings** and are not maintained to the repo's doc conventions
  (evidence tags, technical-not-narrative style, single-owner facts). Several contain
  chat-mode prose ("Thinking…", "we discovered…") and line-wrap transcription doubling.
- Do **not** cite their contents as established results. Any finding that survived review
  lives in the authored `research/security/` documents (e.g.
  `VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md`), which are the owners.
- These artifacts are intentionally omitted from `INDEX.md` and
  `research/MATURITY_RATINGS.md` for that reason.
