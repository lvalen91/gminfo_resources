# fuzz/ — raw LLM session artifacts (not maintained docs)

The files in this directory (`bundle*_prompt.md`, `bundle*_output*.md`,
`synthesis_*.md`, and the `v2/`, `v2_bundle2/` subdirectories) are **raw, unedited
model prompt/output captures** from sessions that listed fuzz targets. The repo keeps them as
provenance only.

- They are **not authored findings**. The repo's doc conventions (evidence tags,
  technical-not-narrative style, single-owner facts) do not apply to them.
  Several files contain chat-mode prose ("Thinking…", "we discovered…") and line-wrap transcription doubling.
- Do **not** cite their contents as established results. Each finding that survived review
  is in the authored `research/security/` documents (e.g.
  `VMM1_PARSER_FUZZ_TARGETS_ANALYSIS.md`). Those documents are the owners.
- These artifacts are intentionally omitted from `INDEX.md` and
  `research/MATURITY_RATINGS.md` for that reason.
