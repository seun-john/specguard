"""word_count: minimum, maximum, exact or ranged length."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from specguard.models.document import Document, Heading
from specguard.models.requirement import Requirement
from specguard.models.result import CheckResult
from specguard.rules.base import RuleChecker, register_rule
from specguard.rules.params import Bounds, Scope, get_choice, get_str_list, reject_unknown
from specguard.utils.text import chapter_number, count_words, heading_synonyms

# Back matter that closes the last chapter even when it is a heading of the same level.
_END_MATTER = frozenset(
    {"references", "reference list", "bibliography", "works cited", "appendix", "appendices"}
)


@dataclass
class _Config:
    bounds: Bounds
    scope: Scope
    method: str
    within: list[str]


def _chapter_span(document: Document, heading: Heading, number: int) -> tuple[int, int]:
    """A chapter runs to the next chapter heading (or back matter) at the same or a higher
    level, so "# CHAPTER THREE" followed by "# METHODOLOGY" is one chapter."""
    for other in document.headings:
        if other.position <= heading.position or other.level > heading.level:
            continue
        other_number = chapter_number(other.text)
        if (other_number is not None and other_number != number) or (
            other.normalized in _END_MATTER
        ):
            return heading.position, other.position
    return heading.position, 10**9


def section_spans(document: Document, name: str) -> list[tuple[int, int]]:
    """Body-position spans [start, end) of the section(s) called `name`.

    `name` may be a heading ("Abstract", "Literature Review"; common synonyms count) or a
    chapter ("Chapter Three", "Chapter 3", "Chapter III").
    """
    number = chapter_number(name)
    spans: list[tuple[int, int]] = []
    if number is not None:
        for heading in document.headings:
            if chapter_number(heading.text) == number:
                spans.append(_chapter_span(document, heading, number))
                break
        return spans
    wanted = heading_synonyms(name)
    for heading in document.headings:
        if heading.normalized in wanted:
            number_here = chapter_number(heading.text)
            if number_here is not None:
                spans.append(_chapter_span(document, heading, number_here))
            else:
                spans.append(document.section_span(heading))
            break
    return spans


@register_rule
class WordCountRule(RuleChecker):
    rule_type = "word_count"
    summary = "Document length must be at least / at most / exactly N words, or inside a range."
    parameter_help: ClassVar[dict[str, str]] = {
        "min / max / exact / between": "Limits. `between: [1500, 2000]` sets both ends.",
        "count_method": "`words` (default: letters and digits, hyphenated words count once) or "
        "`whitespace` (closer to Microsoft Word).",
        "include_headings": "Count headings (default true).",
        "include_tables": "Count table text (default true).",
        "exclude_sections": "Heading names whose whole section is not counted, e.g. [References].",
        "within_section": "Count only this section (or list of sections), e.g. `Abstract`, "
        "`Literature Review` or `Chapter Three`. If it is not found the result is "
        "UNVERIFIED, never PASS.",
    }

    def parse(self, parameters: Mapping[str, Any]) -> _Config:
        reject_unknown(parameters, (*Bounds.KEYS, *Scope.KEYS, "count_method", "within_section"))
        return _Config(
            bounds=Bounds.from_params(parameters),
            scope=Scope.from_params(parameters),
            method=get_choice(parameters, "count_method", ("words", "whitespace"), "words"),
            within=get_str_list(parameters, "within_section", required=False),
        )

    def check(self, document: Document, requirement: Requirement) -> CheckResult:
        cfg = self.parse(requirement.parameters)
        units, notes = cfg.scope.select(document)
        if cfg.within:
            spans: list[tuple[int, int]] = []
            missing: list[str] = []
            for name in cfg.within:
                found = section_spans(document, name)
                spans.extend(found)
                if not found:
                    missing.append(name)
            if missing:
                shown = ", ".join(f'"{m}"' for m in missing)
                return self.unverified(
                    requirement,
                    f"Section {shown} was not found, so its words could not be counted.",
                    expected=cfg.bounds.describe("words") + f" in {', '.join(cfg.within)}",
                    evidence=notes,
                    remediation_hint="Check the heading text, or adjust `within_section`.",
                )
            units = [u for u in units if any(lo <= u.position < hi for lo, hi in spans)]
            notes = [*notes, "Counted only: " + ", ".join(cfg.within)]
        count = sum(count_words(u.text, cfg.method) for u in units)
        expected = cfg.bounds.describe("words")
        if cfg.within:
            expected += " in " + ", ".join(cfg.within)
        evidence = [f"Counted {count:,} words ({cfg.method} method)", *notes]
        if cfg.scope.exclude_sections:
            evidence.append("Excluded sections: " + ", ".join(cfg.scope.exclude_sections))
        details = {"word_count": count, "count_method": cfg.method}

        if cfg.bounds.contains(count):
            return self.passed(
                requirement,
                f"Word count is {count:,}, which is {expected}.",
                expected=expected,
                actual=f"{count:,} words",
                evidence=evidence,
                details=details,
            )
        gap = cfg.bounds.gap(count)
        return self.failed(
            requirement,
            f"Word count is {count:,}; required {expected} ({gap}).",
            expected=expected,
            actual=f"{count:,} words ({gap})",
            evidence=evidence,
            remediation_hint="Add content." if gap and gap.startswith("short") else "Trim content.",
            details=details,
        )
