# Changelog

All notable changes are recorded here. This project follows [Semantic Versioning](https://semver.org/); versions below 1.0 may change behaviour between minor releases.

## Unreleased

### Fixed (December 2026 review)

- Extraction no longer turns a ban into a requirement: `the document does not contain the words "X"` is now `forbidden_text`, not `required_text`.
- Banned-phrase lists written with `like`, `such as`, `the following ...:`, `steer clear of`, `remove all instances of`, `free of`, a passive `"X" is not allowed` / `are banned`, or as bullets under a ban lead-in are extracted. `Em dashes are not allowed` is extracted.
- Literal matching folds curly quotes and apostrophes to straight ones and ignores soft hyphens and zero-width characters, in both the values and the document. Punctuation rules still see the real characters.
- `.docx` reading now includes text typed with Track Changes on, content controls, simple fields and nested tables. Deleted text is still ignored.
- `word_count` gains `within_section`; extraction scopes section-named limits ("The abstract must not exceed 300 words") instead of applying them to the whole document. "excluding references" adds `exclude_sections`.
- `preserve_text` folds quotes by default for `.docx` documents; the MCP tool `compare_preserved_content` accepts `normalize_quotes`.
- Headings such as `CHAPTER THREE: METHODOLOGY` are recognised; `required_section` accepts common academic synonyms (`synonyms`, default true).
- More word-count wording: `Word limit: 5000`, `Word count: 3000-3500`, `3000 words ± 10%`, `3k`, and `N words long` (manual).
- `spelling_variant` covers health spellings (anaemia, haemoglobin, oedema, foetal, oestrogen, gynaecology, paediatrician, programme) and no longer flags rigorous, humorous, honorary or literary. Extracted spelling rules skip References.
- `forbidden_punctuation` understands `ellipses`, `dashes`, `semi-colons`, `exclamation points`, `brackets`, `parentheses`; `ellipsis` includes `...`; new `dash_like` group.
- URLs, DOIs and statistics such as `p<0.05` count as one word.
- `forbidden_text` gains `inflections`; extracted word bans use it. First-person pronoun bans are extracted as a case-sensitive whole-word ban.
- `Font: Times New Roman 12, double spacing` is recorded as unsupported instead of being skipped.
- New example: `examples/academic/meta_writing.yml`.

### Security

- MCP text tools refuse oversized inline input (`input_too_large`).
- `specguard mcp --transport streamable-http` warns when the bind address is reachable from other machines.
- SECURITY.md now mentions the one subprocess (`specguard done record`).

Extraction now reads more instructions as tests instead of leaving them unverified: section order (`required_section` gains `ordered`), a stated figure or date that must appear as written, British or American spelling (new `spelling_variant` checker), placeholder text such as `[TBC]`, a closing Conclusion heading, a term in the opening or final paragraph (`required_text` gains `within`), numbered or author-year citations, and `a bulleted list of exactly N points`.
`spelling_variant` is a word-list check, not a spell checker: a failure is reliable, a pass has confidence 0.75 and says how many pairs were checked. Spellings inside quotation marks are listed in the evidence but not counted. Oxford `-ize` is accepted as British. This changes the earlier rule that `Use British English` is always semantic.
Fixed `Include a bulleted list of exactly 5 action points` being read as an instruction to preserve text; `exactly` followed by a number is no longer a preservation cue.
### Added

- A `coverage` block in every audit report (JSON, Markdown and terminal): requirements decided and undecided, the reasons (`semantic_judgement`, `human_judgement`, `no_checker`, `checker_error`), and the number switched off. No existing field changed.
- `specguard audit --min-coverage PCT`: exit code 5 when nothing failed but fewer than PCT percent of requirements could be tested.
- `specguard extract` keeps the sentences that became no requirement as `not_extracted` in the specification, says how many on screen, and the audit notes how many were never tested.

## 0.2.0

### Added

- `specguard done record` and `specguard done check`: run a test command and keep a tamper-evident record, then check that a folder's files, criteria and test record support a claim of completion. Stale, edited or count-less records fail.
- `specguard context`: lint AGENTS.md, CLAUDE.md, GEMINI.md, .cursorrules and Copilot instruction files for duplicates, contradictions, bloat, broken `@` imports and credential-disclosure instructions.
- `specguard scope snapshot` and `specguard scope check`: compare a folder with a hash baseline against allowed and protected path patterns.

## 0.1.0

First usable release.

### Added

- Audit engine that tests `.txt`, `.md` and `.docx` documents against a YAML specification and reports PASS, FAIL, WARNING, UNVERIFIED or ERROR with evidence and locations.
- Checkers: `word_count`, `forbidden_text`, `required_text`, `forbidden_regex`, `required_regex`, `occurrences`, `element_count`, `required_section`, `forbidden_punctuation`, `preserve_text`, `file_type`, `docx_format`.
- Separate compliance score (verified requirements only, severity weighted) and verification coverage. Both are `null` when nothing was verified.
- `specguard` CLI: `init`, `extract`, `validate`, `audit`, `rules`, `mcp`. Documented exit codes and `--fail-on` / `--fail-on-unverified`.
- Conservative natural-language extraction. Subjective, ambiguous or unsupported instructions are kept as `semantic`, `manual` or `unsupported` and reported UNVERIFIED.
- Terminal, JSON, Markdown and SARIF 2.1.0 reports.
- MCP server on the official Python SDK v2 (stdio and Streamable HTTP) with six read-only tools and folder confinement.
- `SemanticVerifier` interface for future semantic checks (no implementation ships).
- Registry-based checker and extractor extension points.
- Example rule packs for academic, business and coding documents.
