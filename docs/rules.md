# Rule reference

`specguard rules <name>` prints the same information for one checker.

Counting rules accept `min`, `max`, `exact` and `between: [lo, hi]`. `at_least`, `at_most` and `exactly` are synonyms. Text rules that scan the document also accept `exclude_code_blocks: true` and `exclude_sections: [Heading, ...]`. An excluded section runs from its heading to the next heading of the same or higher level.

## word_count

```yaml
checker: word_count
parameters:
  between: [1500, 2000]
  exclude_sections: [References]
  include_headings: true       # default
  include_tables: true         # default
  count_method: words          # or: whitespace
  within_section: Abstract     # optional: count only this section (or a list)
```

`words` counts runs of letters and digits; a hyphenated word or `don't` counts once, `1,500` counts once, a URL or DOI counts once, a statistic such as `p<0.05` or `OR=2.3` counts once, and `—` or Markdown markers are not words. `whitespace` counts space-separated chunks, closer to Microsoft Word. Neither includes DOCX text boxes, headers or footnotes.

`within_section` takes a heading name (`Abstract`, `Literature Review`; common names such as "Review of Related Literature" count) or a chapter (`Chapter Three`, `Chapter 3`, `Chapter III`). A chapter runs from its heading to the next chapter heading or to References, so `CHAPTER THREE` followed by a separate `METHODOLOGY` heading is counted as one chapter. If the section is not found the result is UNVERIFIED, never PASS. `extract` adds `within_section` whenever a limit names a section ("The abstract must not exceed 300 words"); it never turns such a limit into a whole-document limit.

## forbidden_text / required_text

```yaml
checker: forbidden_text
parameters:
  values: [delve, "in conclusion"]
  case_sensitive: false        # default
  whole_word: false            # default; true stops "art" matching "article"
  inflections: false           # forbidden_text only; true makes "delve" also find delves, delved, delving
```

Curly and straight quotes and apostrophes match each other (`it's` finds `it’s`), and soft hyphens and zero-width characters inside a phrase are ignored, because Word and web pages insert them without showing them. Locations still point at the original text. `extract` sets `whole_word` and `inflections` for banned word lists, and `case_sensitive` for first-person pronoun bans (so "US" is not read as "us").

`required_text` adds `require: all | any`. Spaces in a phrase match any whitespace, so a phrase still matches across a hard line wrap. Markdown emphasis and links are removed before matching.

`required_text` also takes `within: first_paragraph | last_paragraph` (default `document`). A paragraph here is body text: headings, list items, tables and code blocks do not count. If the document has no body paragraph the result is UNVERIFIED.

## forbidden_regex / required_regex

```yaml
checker: forbidden_regex
parameters:
  pattern: '\[(?:insert|tbc)[^\]]*\]'
  flags: [ignorecase]          # ignorecase, multiline, dotall
```

Patterns match inside one paragraph or table cell. Patterns longer than 1,000 characters, invalid patterns, and patterns that can match the empty string are rejected at validation. Matching runs under a 2-second timeout.

## occurrences

```yaml
checker: occurrences
parameters:
  text: climate change         # or: pattern: 'v\d+'
  min: 2
```

## element_count

```yaml
checker: element_count
parameters:
  element: references          # bullets | numbered_items | list_items | headings |
  min: 30                      # tables | code_blocks | paragraphs | references
```

`references` counts the paragraphs and list items under a heading named References, Reference list, Bibliography or Works cited (override with `section_names`). It assumes one entry per paragraph, so its results carry a confidence below 1 and say so. `headings` accepts `level: 2`.

## required_section

```yaml
checker: required_section
parameters:
  headings:
    - Introduction
    - [Methodology, Methods]   # a nested list means "any of these"
    - Conclusion
  require: all                 # default
  exact: true                  # default; false = the name may appear inside a longer heading
  case_sensitive: false        # default
  synonyms: true               # default; common academic names for the same section count
```

Numbering such as `2.1`, `Chapter 3:` or `CHAPTER THREE:` and a trailing colon are ignored when comparing. With `synonyms` (the default), "Materials and Methods", "Research Methodology" and "Methods" satisfy "Methodology", and "Review of Related Literature" satisfies "Literature Review". Singular and plural forms ("Conclusion" / "Conclusions") are not merged; list both as alternatives. Only real headings count: `#` in Markdown, Heading styles in Word, and (in plain text) `#`, an underline of `=`/`-`, numbering, or ALL CAPS. In plain text a short standalone line with no full stop is also accepted, with a note and reduced confidence. On failure the report lists the headings that do exist and suggests near matches.

`ordered: true` (with `require: all`) also requires the headings to appear in the order listed; a missing heading is still reported as missing, and an out-of-order set fails with the order that was found.

## spelling_variant

```yaml
checker: spelling_variant
parameters:
  variant: british             # or american
  allow: [Color]               # optional: words to ignore, such as a proper name
```

A word-list check, not a spell checker. It looks for spellings of the *other* variant from a built-in list of common pairs (`color`/`colour`, `center`/`centre`, `analyze`/`analyse`, `traveled`/`travelled`, health terms such as `anemia`/`anaemia`, `hemoglobin`/`haemoglobin`, `fetal`/`foetal`, `program`/`programme`, and `-ise`/`-ize` stems), including common endings. Words spelled the same in both (rigorous, humorous, honorary, literary, programming) are not reported. `extract` adds `exclude_sections: [References]`, because a reference list keeps each source's own spelling. A failure names the words and places. A pass has confidence 0.75, because words that are not on the list are not examined, and the evidence says how many pairs were checked. `-ize` is never reported in a British document (Oxford spelling); `-ise` is reported in an American one. Matches inside double quotation marks are not counted, because a title or quotation keeps its own spelling; they are listed in the evidence and in `details.ignored_in_quotes`.

## forbidden_punctuation

```yaml
checker: forbidden_punctuation
parameters:
  marks: [em_dash, ";"]
  max_allowed: 0               # total across all marks
```

Names: `em_dash`, `en_dash`, `semicolon`, `exclamation_mark`, `ellipsis` (`…` and `...`), `colon`, `double_hyphen`, `ampersand`, `curly_quotes`, `dash` (em and en dash), `bracket`, `parenthesis`, and `dash_like` (an em dash plus the substitutes people type for one: `--`, `―` and a hyphen with a space on each side). Spelling variants (`em dash`, `em-dashes`, `ellipses`, `semi-colons`, `exclamation points`, `parentheses`) work. Any literal character also works. Nothing is forbidden unless you list it.

## preserve_text

See [specification.md](specification.md#protected-text). Options: `case_sensitive` (default true), `normalize_whitespace` (default true), `normalize_quotes` (curly and straight quotes count as the same and invisible characters are ignored; default true for .docx, where Word curls quotes as you type, and false for text and Markdown). The MCP tool `compare_preserved_content` accepts `normalize_quotes` too.

## file_type

```yaml
checker: file_type
parameters:
  extensions: [docx]
```

## docx_format

```yaml
checker: docx_format
parameters:
  margin_cm: 2.54              # or margins_cm: {top: 2.54, left: 3.0}
  orientation: portrait
  font_name: Times New Roman   # default (Normal) style
  font_size_pt: 12
  line_spacing: 1.5
```

Reads page setup and the Normal style only. If the file does not set a value (it is inherited from the theme), the result is UNVERIFIED rather than a guess. On non-DOCX files the result is UNVERIFIED.

## Locations in reports

- Markdown and text: `line 72`, `paragraph 14`, `table 3, row 4, column 2`, and the enclosing heading.
- DOCX: `paragraph 14` counts non-empty body paragraphs in order; tables are `table N, row R, column C`. There are no line numbers.
