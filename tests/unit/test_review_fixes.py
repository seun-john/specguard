"""Regression tests for the December 2026 review (one class per reported bug)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from tests.helpers import md, run_rule, txt

from specguard import api
from specguard.extractors import load_document
from specguard.extractors.instructions import extract_requirements
from specguard.models.requirement import Requirement, VerificationType
from specguard.models.result import Status
from specguard.utils.text import count_words, normalize_heading

DET = VerificationType.DETERMINISTIC


def reqs(text: str) -> list[Requirement]:
    return extract_requirements(text).requirements


def only(text: str) -> Requirement:
    found = reqs(text)
    assert len(found) == 1, [(r.checker, r.parameters, r.description) for r in found]
    return found[0]


def det(text: str) -> tuple[str | None, dict[str, Any]]:
    req = only(text)
    assert req.verification_type is DET, (req.verification_type, req.description)
    return req.checker, req.parameters


# -- Bug 1: "does not contain X" must never become "must include X" ---------------------


class TestBanIsNotARequirement:
    def test_does_not_contain_the_words_is_a_ban(self) -> None:
        checker, params = det(
            'Please ensure the document does not contain the words "obviously" and "clearly".'
        )
        assert checker == "forbidden_text"
        assert params["values"] == ["obviously", "clearly"]

    @pytest.mark.parametrize(
        "text",
        [
            'Make sure the essay doesn\'t include "very unique".',
            'The draft must not contain the phrase "as an AI".',
            'Ensure the report is free of "TBC".',
        ],
    )
    def test_negated_requirement_wording_is_a_ban(self, text: str) -> None:
        checker, _ = det(text)
        assert checker == "forbidden_text"

    def test_remove_all_instances_is_a_ban(self) -> None:
        checker, params = det('Remove all instances of "In conclusion".')
        assert checker == "forbidden_text"
        assert params["values"] == ["In conclusion"]

    def test_plain_include_is_still_a_requirement(self) -> None:
        checker, params = det('The report must include the phrase "informed consent".')
        assert checker == "required_text"
        assert params["values"] == ["informed consent"]


# -- Bug 2: banned-phrase lists written with like / such as / the following / passive -------


class TestMetaWritingPhraseLists:
    @pytest.mark.parametrize(
        ("text", "values"),
        [
            (
                'Do not use phrases like "In this chapter", "This section discusses" or '
                '"As mentioned earlier".',
                ["In this chapter", "This section discusses", "As mentioned earlier"],
            ),
            (
                'Avoid phrases such as "In this chapter" and "This section".',
                ["In this chapter", "This section"],
            ),
            ('Steer clear of "It is important to note".', ["It is important to note"]),
            ('Phrases like "in this section" are not allowed.', ["in this section"]),
            (
                'The following phrases are banned: "in this chapter", "this section discusses".',
                ["in this chapter", "this section discusses"],
            ),
            ('Do not write "In this chapter".', ["In this chapter"]),
        ],
    )
    def test_quoted_lists_become_forbidden_text(self, text: str, values: list[str]) -> None:
        checker, params = det(text)
        assert checker == "forbidden_text"
        assert params["values"] == values

    def test_unquoted_word_list_after_the_following(self) -> None:
        checker, params = det("Do not use the following words: delve, robust, pivotal.")
        assert checker == "forbidden_text"
        assert params["values"] == ["delve", "robust", "pivotal"]
        assert params["whole_word"] is True

    def test_passive_punctuation_ban(self) -> None:
        checker, params = det("Em dashes are not allowed.")
        assert checker == "forbidden_punctuation"
        assert params["marks"] == ["em_dash"]

    def test_position_bans_are_not_widened_to_everywhere(self) -> None:
        # "Do not begin paragraphs with X" is about position; banning X everywhere would be wrong.
        found = reqs('Do not begin paragraphs with "This study".')
        assert all(r.checker != "forbidden_text" for r in found)


# -- Bug 3: curly quotes and invisible characters must not defeat literal matching ---------


class TestTypographicFolding:
    BAN: ClassVar[dict[str, Any]] = {"values": ["it's worth noting"]}

    def test_straight_value_finds_curly_text(self) -> None:
        doc = txt("It’s worth noting that malaria remains endemic in Oyo State.")
        assert run_rule(doc, "forbidden_text", self.BAN).status is Status.FAIL

    def test_curly_value_finds_straight_text(self) -> None:
        doc = txt("It's worth noting that malaria remains endemic.")
        result = run_rule(doc, "forbidden_text", {"values": ["it’s worth noting"]})
        assert result.status is Status.FAIL

    @pytest.mark.parametrize("hidden", ["­", "​", "‌", "‍", "⁠"])
    def test_invisible_characters_inside_a_phrase(self, hidden: str) -> None:
        doc = txt(f"This chap{hidden}ter presents results.")
        result = run_rule(doc, "forbidden_text", {"values": ["this chapter"]})
        assert result.status is Status.FAIL
        assert "chap" in (result.locations[0].excerpt or "")

    def test_location_excerpt_points_at_the_original_text(self) -> None:
        doc = txt("Intro. It’s worth noting this.")
        result = run_rule(doc, "forbidden_text", self.BAN)
        assert "It’s worth noting" in (result.locations[0].excerpt or "")

    def test_required_text_also_folds(self) -> None:
        doc = txt("Women’s perceptions were explored.")
        result = run_rule(doc, "required_text", {"values": ["women's perceptions"]})
        assert result.status is Status.PASS

    def test_curly_quote_punctuation_rule_is_not_folded(self) -> None:
        doc = txt("It's plain ASCII here.")
        result = run_rule(doc, "forbidden_punctuation", {"marks": ["curly_quotes"]})
        assert result.status is Status.PASS

    def test_inflections_option_catches_delved_and_delving(self) -> None:
        doc = txt("We delved into the data; delving deeper shows more. She delves.")
        strict = run_rule(doc, "forbidden_text", {"values": ["delve"], "whole_word": True})
        assert strict.status is Status.PASS
        loose = run_rule(
            doc, "forbidden_text", {"values": ["delve"], "whole_word": True, "inflections": True}
        )
        assert loose.status is Status.FAIL
        assert loose.details["occurrences"] == 3

    def test_extracted_word_bans_cover_inflections(self) -> None:
        _, params = det("Never use the words delve, tapestry or showcase.")
        assert params.get("inflections") is True


# -- Bug 4: .docx text in tracked insertions, content controls, fields, nested tables -------


def _tracked_docx(path: Path) -> Path:
    d = docx.Document()
    d.add_heading("Chapter Three", level=1)
    d.add_paragraph("Plain body paragraph.")
    p = d.add_paragraph("Tracked: ")
    p._p.append(
        parse_xml(
            f'<w:ins {nsdecls("w")} w:id="1" w:author="Sup" w:date="2026-01-01T00:00:00Z">'
            '<w:r><w:t xml:space="preserve">in this chapter TRACKEDINS we show</w:t></w:r></w:ins>'
        )
    )
    p = d.add_paragraph("Deleted: ")
    p._p.append(
        parse_xml(
            f'<w:del {nsdecls("w")} w:id="2" w:author="Sup" w:date="2026-01-01T00:00:00Z">'
            '<w:r><w:delText xml:space="preserve">DELETEDTEXT</w:delText></w:r></w:del>'
        )
    )
    body = d.element.body
    body.insert(
        len(body) - 1,
        parse_xml(
            f"<w:sdt {nsdecls('w')}><w:sdtPr/><w:sdtContent><w:p><w:r>"
            "<w:t>SDTBLOCK in this chapter</w:t></w:r></w:p></w:sdtContent></w:sdt>"
        ),
    )
    p = d.add_paragraph("Inline: ")
    p._p.append(
        parse_xml(
            f"<w:sdt {nsdecls('w')}><w:sdtPr/><w:sdtContent><w:r><w:t>SDTINLINE</w:t></w:r>"
            "</w:sdtContent></w:sdt>"
        )
    )
    p = d.add_paragraph("Field: ")
    p._p.append(
        parse_xml(
            f'<w:fldSimple {nsdecls("w")} w:instr="REF x"><w:r><w:t>FLDSIMPLE</w:t></w:r>'
            "</w:fldSimple>"
        )
    )
    t = d.add_table(rows=1, cols=1)
    t.cell(0, 0).text = "OUTERCELL"
    t.cell(0, 0).add_table(rows=1, cols=1).cell(0, 0).text = "NESTEDCELL"
    out = path / "tracked.docx"
    d.save(str(out))
    return out


class TestDocxHiddenText:
    @pytest.mark.parametrize(
        "token", ["TRACKEDINS", "SDTBLOCK", "SDTINLINE", "FLDSIMPLE", "NESTEDCELL", "OUTERCELL"]
    )
    def test_text_is_read(self, tmp_path: Path, token: str) -> None:
        doc = load_document(_tracked_docx(tmp_path))
        assert token in doc.text()

    def test_deleted_text_is_not_read(self, tmp_path: Path) -> None:
        doc = load_document(_tracked_docx(tmp_path))
        assert "DELETEDTEXT" not in doc.text()

    def test_banned_phrase_typed_with_track_changes_is_caught(self, tmp_path: Path) -> None:
        doc = load_document(_tracked_docx(tmp_path))
        result = run_rule(doc, "forbidden_text", {"values": ["in this chapter"]})
        assert result.status is Status.FAIL
        assert result.details["occurrences"] == 2  # tracked insertion + content control


# -- Bug 5: section word limits stay inside their section ---------------------------------


THESIS = """# Abstract

{abstract}

# CHAPTER ONE: INTRODUCTION

{intro}

# CHAPTER TWO: LITERATURE REVIEW

{review}

# CHAPTER THREE: METHODOLOGY

{method}

# References

{refs}
"""


def _thesis(abstract: int, intro: int, review: int, method: int, refs: int = 5) -> str:
    return THESIS.format(
        abstract="word " * abstract,
        intro="word " * intro,
        review="word " * review,
        method="word " * method,
        refs="ref " * refs,
    )


class TestSectionWordLimits:
    @pytest.mark.parametrize(
        ("text", "section", "bounds"),
        [
            (
                "The literature review should not exceed 8,000 words.",
                "literature review",
                {"max": 8000},
            ),
            ("The abstract must not exceed 300 words.", "abstract", {"max": 300}),
            ("Max 250 words for the abstract.", "abstract", {"max": 250}),
        ],
    )
    def test_section_named_limits_are_scoped(
        self, text: str, section: str, bounds: dict[str, int]
    ) -> None:
        checker, params = det(text)
        assert checker == "word_count"
        assert normalize_heading(params["within_section"]) == section
        for key, value in bounds.items():
            assert params[key] == value

    def test_chapter_range_is_scoped(self) -> None:
        found = reqs("Chapter Three must be between 4000 and 6000 words.")
        assert {r.checker for r in found} == {"word_count"}
        assert all(r.parameters["within_section"] == "Chapter Three" for r in found)
        assert {(r.parameters.get("min"), r.parameters.get("max")) for r in found} == {
            (4000, None),
            (None, 6000),
        }

    def test_thesis_brief_never_yields_a_document_wide_limit(self) -> None:
        brief = (
            "The literature review should not exceed 8,000 words.\n"
            "Chapter Three must be between 4000 and 6000 words.\n"
            "The abstract must not exceed 300 words.\n"
        )
        for r in reqs(brief):
            if r.checker == "word_count":
                assert "within_section" in r.parameters, r.description

    def test_unclear_section_mention_is_manual_not_document_wide(self) -> None:
        req = only("Write 3000 words at most, including an introduction.")
        assert req.checker is None or "within_section" in req.parameters

    def test_within_section_counts_only_that_section(self) -> None:
        doc = md(_thesis(abstract=250, intro=900, review=100, method=100))
        ok = run_rule(doc, "word_count", {"max": 300, "within_section": "Abstract"})
        assert ok.status is Status.PASS
        assert ok.details["word_count"] == 251  # the heading counts by default
        bad = run_rule(doc, "word_count", {"max": 300, "within_section": ["Introduction"]})
        assert bad.status is Status.FAIL

    def test_within_section_by_chapter_number(self) -> None:
        doc = md(_thesis(abstract=10, intro=10, review=10, method=4500))
        result = run_rule(
            doc, "word_count", {"min": 4000, "max": 6000, "within_section": "Chapter Three"}
        )
        assert result.status is Status.PASS

    def test_chapter_heading_on_its_own_line_spans_to_next_chapter(self) -> None:
        doc = md(
            "# CHAPTER THREE\n\n# METHODOLOGY\n\n" + "word " * 50 + "\n\n# CHAPTER FOUR\n\n"
            "# RESULTS\n\n" + "word " * 500
        )
        result = run_rule(doc, "word_count", {"max": 100, "within_section": "Chapter 3"})
        assert result.status is Status.PASS
        assert 50 <= result.details["word_count"] < 100

    def test_missing_section_is_unverified_never_pass(self) -> None:
        doc = md("# Introduction\n\nShort text.")
        result = run_rule(doc, "word_count", {"max": 300, "within_section": "Abstract"})
        assert result.status is Status.UNVERIFIED


# -- Bug 6: preserve-text and Word's smart quotes ------------------------------------------


class TestPreserveSmartQuotes:
    def test_docx_documents_normalise_quotes_by_default(self, tmp_path: Path) -> None:
        d = docx.Document()
        d.add_paragraph("We explored women’s perceptions of antenatal care.")
        path = tmp_path / "q.docx"
        d.save(str(path))
        doc = load_document(path)
        result = run_rule(doc, "preserve_text", {"text": "women's perceptions"})
        assert result.status is Status.PASS

    def test_text_documents_keep_strict_default(self) -> None:
        doc = txt("women’s perceptions")
        assert run_rule(doc, "preserve_text", {"text": "women's perceptions"}).status is Status.FAIL

    def test_normalising_also_ignores_invisible_characters(self) -> None:
        doc = txt("women’s per­ceptions")
        params = {"text": "women's perceptions", "normalize_quotes": True}
        assert run_rule(doc, "preserve_text", params).status is Status.PASS

    def test_api_exposes_normalize_quotes(self) -> None:
        result = api.compare_preserved(
            "women’s perceptions", "women's perceptions", normalize_quotes=True
        )
        assert result.status is Status.PASS

    def test_mcp_tool_accepts_normalize_quotes(self) -> None:
        import inspect

        from specguard.mcp import server as mcp_server

        source = inspect.getsource(mcp_server.create_server)
        assert "normalize_quotes" in source


# -- Bug 7: spelled-out chapter headings and common academic synonyms ----------------------


class TestAcademicHeadings:
    @pytest.mark.parametrize(
        ("heading", "expected"),
        [
            ("CHAPTER THREE: METHODOLOGY", "methodology"),
            ("Chapter Five - Discussion", "discussion"),
            ("CHAPTER 3: METHODOLOGY", "methodology"),
            ("Chapter III. Methods", "methods"),
        ],
    )
    def test_spelled_out_chapter_numbers_are_stripped(self, heading: str, expected: str) -> None:
        assert normalize_heading(heading) == expected

    @pytest.mark.parametrize(
        ("heading", "required"),
        [
            ("CHAPTER THREE: METHODOLOGY", [["Methodology", "Methods"]]),
            ("Materials and Methods", [["Methodology", "Methods"]]),
            ("Research Methodology", ["Methodology"]),
            ("Review of Related Literature", ["Literature Review"]),
        ],
    )
    def test_required_section_accepts_synonyms(self, heading: str, required: list[Any]) -> None:
        doc = md(f"# {heading}\n\ntext")
        assert run_rule(doc, "required_section", {"headings": required}).status is Status.PASS

    def test_synonyms_can_be_switched_off(self) -> None:
        doc = md("# Materials and Methods\n\ntext")
        params = {"headings": ["Methods"], "synonyms": False}
        assert run_rule(doc, "required_section", params).status is Status.FAIL


# -- Bug 8: common word-count wording -------------------------------------------------------


class TestWordCountWording:
    @pytest.mark.parametrize(
        ("text", "bounds"),
        [
            ("Word limit: 5000.", {"max": 5000}),
            ("Word count: 3000-3500.", {"min": 3000, "max": 3500}),
            ("3000 words (plus or minus 10%).", {"min": 2700, "max": 3300}),
            ("3000 words ± 10%.", {"min": 2700, "max": 3300}),
            ("Between 3k and 4k words.", {"min": 3000, "max": 4000}),
            ("No more than 2.5k words.", {"max": 2500}),
        ],
    )
    def test_forms_are_extracted(self, text: str, bounds: dict[str, int]) -> None:
        found = reqs(text)
        assert found and all(r.checker == "word_count" for r in found), [
            (r.checker, r.description) for r in found
        ]
        merged: dict[str, int] = {}
        for r in found:
            merged.update({k: v for k, v in r.parameters.items() if k in ("min", "max")})
        assert merged == bounds

    def test_should_be_n_words_long_is_an_approximate_target(self) -> None:
        req = only("The essay should be 2500 words long.")
        assert req.verification_type is VerificationType.MANUAL
        assert "2,500" in req.description


# -- Bug 9: spelling variants used in health writing ---------------------------------------


class TestHealthSpelling:
    BRIT: ClassVar[dict[str, Any]] = {"variant": "british"}

    @pytest.mark.parametrize(
        "word",
        [
            "Anemia",
            "anemic",
            "program",
            "hemoglobin",
            "hemorrhage",
            "edema",
            "fetal",
            "estrogen",
            "gynecology",
            "pediatrician",
        ],
    )
    def test_american_medical_spelling_is_flagged(self, word: str) -> None:
        result = run_rule(txt(f"The {word} was noted."), "spelling_variant", self.BRIT)
        assert result.status is Status.FAIL, result.message

    @pytest.mark.parametrize(
        "word",
        ["rigorous", "vigorous", "humorous", "honorary", "literary", "programme", "programming"],
    )
    def test_words_spelled_the_same_in_both_are_not_flagged(self, word: str) -> None:
        result = run_rule(txt(f"A {word} approach."), "spelling_variant", self.BRIT)
        assert result.status is Status.PASS, result.message

    def test_extracted_spelling_rule_skips_the_reference_list(self) -> None:
        _, params = det("Write in UK English throughout.")
        assert params.get("exclude_sections") == ["References"]


# -- Bug 10: punctuation names and look-alikes ----------------------------------------------


class TestPunctuationNames:
    @pytest.mark.parametrize(
        ("name", "text"),
        [
            ("ellipses", "Results were mixed…"),
            ("dashes", "high—especially"),
            ("semi-colons", "a; b"),
            ("exclamation points", "Wow!"),
            ("brackets", "see [1]"),
            ("parentheses", "see (Table 1)"),
        ],
    )
    def test_names_are_understood(self, name: str, text: str) -> None:
        result = run_rule(txt(text), "forbidden_punctuation", {"marks": [name]})
        assert result.status is Status.FAIL

    def test_ellipsis_includes_three_dots(self) -> None:
        result = run_rule(
            txt("Results were mixed..."), "forbidden_punctuation", {"marks": ["ellipsis"]}
        )
        assert result.status is Status.FAIL

    def test_dash_like_group_catches_typed_substitutes(self) -> None:
        doc = txt("Prevalence was high - especially in Ibadan -- and rising ― fast.")
        result = run_rule(doc, "forbidden_punctuation", {"marks": ["dash_like"]})
        assert result.details["occurrences"] == 3

    def test_em_dash_alone_does_not_flag_hyphens(self) -> None:
        result = run_rule(
            txt("A well-known - spaced hyphen."), "forbidden_punctuation", {"marks": ["em_dash"]}
        )
        assert result.status is Status.PASS


# -- Bug 11: URLs, DOIs and statistics count as one word each ------------------------------


class TestWordCountTokens:
    def test_doi_url_is_one_word(self) -> None:
        text = "See https://doi.org/10.11604/pamj.2019.33.101.14800 for details."
        assert count_words(text) == count_words(text, "whitespace") == 4

    def test_bare_doi_is_one_word(self) -> None:
        assert count_words("doi:10.1016/j.jhep.2020.01.002 was cited") == 3

    def test_statistics_count_like_word(self) -> None:
        text = "p<0.05 and OR=2.3 (95% CI: 1.2–4.1)"
        assert count_words(text) == count_words(text, "whitespace") == 6


# -- Real-use items -----------------------------------------------------------------------


class TestRealUse:
    def test_first_person_pronoun_ban(self) -> None:
        checker, params = det("Avoid using first person pronouns (I, we, our).")
        assert checker == "forbidden_text"
        assert params["case_sensitive"] is True
        assert params["whole_word"] is True
        assert {"I", "we", "We", "our", "Our"} <= set(params["values"])
        doc = txt("The US data were used. In the USA we saw gains.")
        result = run_rule(doc, "forbidden_text", params)
        assert result.details["occurrences"] == 1

    def test_formatting_label_lines_are_recorded_as_unsupported(self) -> None:
        req = only("Font: Times New Roman 12, double spacing.")
        assert req.verification_type is VerificationType.UNSUPPORTED

    def test_meta_writing_example_spec_is_valid(self) -> None:
        root = Path(__file__).resolve().parents[2]
        result = api.validate_file(root / "examples" / "academic" / "meta_writing.yml")
        assert result.ok, result.issues


# -- Security pass ------------------------------------------------------------------------


class TestSecurity:
    def test_oversized_inline_content_is_refused(self) -> None:
        from specguard.mcp.server import MAX_INLINE_TEXT_CHARS, InputTooLargeError, _limit

        _limit("content", "x" * 10, MAX_INLINE_TEXT_CHARS)
        with pytest.raises(InputTooLargeError):
            _limit("content", "x" * (MAX_INLINE_TEXT_CHARS + 1), MAX_INLINE_TEXT_CHARS)
        with pytest.raises(InputTooLargeError):
            _limit("protected_text", ["x" * 6, "y" * 6], 10)

    def test_mcp_tools_check_inline_sizes(self) -> None:
        import inspect

        from specguard.mcp import server as mcp_server

        source = inspect.getsource(mcp_server.create_server)
        for name in ('"instructions"', '"content"', '"protected_text"'):
            assert f"_limit({name}" in source

    @pytest.mark.parametrize(
        ("host", "loopback"),
        [
            ("127.0.0.1", True),
            ("localhost", True),
            ("::1", True),
            ("0.0.0.0", False),
            ("192.168.1.10", False),
            ("example.org", False),
        ],
    )
    def test_loopback_detection_for_http_warning(self, host: str, loopback: bool) -> None:
        from specguard.mcp.server import is_loopback_host

        assert is_loopback_host(host) is loopback


class TestBanListUnderLeadIn:
    def test_bulleted_phrases_under_a_ban_lead_in(self) -> None:
        checker, params = det(
            'Avoid these phrases:\n- In this chapter\n- "As mentioned earlier"\n- It is worth noting'
        )
        assert checker == "forbidden_text"
        assert params["values"] == ["In this chapter", "As mentioned earlier", "It is worth noting"]

    def test_excluding_references_keeps_document_limit_but_excludes(self) -> None:
        checker, params = det("The essay must not exceed 3000 words, excluding references.")
        assert checker == "word_count"
        assert params == {"max": 3000, "exclude_sections": ["References"]}
