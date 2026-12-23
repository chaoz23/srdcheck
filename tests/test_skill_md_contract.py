"""SKILL.md must state this tool's exact contract, not a narrower one.

SKILL.md is the clause-7 acceptance condition: an agent that reads only this
file must get the real contract. Two defects showed that prose drifts silently
from the code it describes.

#78: the query-type roster was an unhedged enumeration of 19 of the adapter's
21 types, omitting `jurisdiction` and `transition.commit`. An agent treating it
as complete -- which its phrasing invited -- could never emit those queries.

#77: the exit-2 section told agents "do not retry, rephrase, or guess"
unconditionally. Refusal contract 1.1 marks `invalid-input` and `missing-fact`
as `recoverability: retry`, so the file instructed the opposite of the
published contract for those codes, and "route it to a human ruling" is correct
only for the two `authority` codes -- wrong guidance for 5 of 7 reason codes.

These tests make both fatal rather than reviewable.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from srdcheck.adapter import Adapter          # noqa: E402
from srdcheck.verdict import (_REFUSAL_CONTRACT as REFUSAL_CONTRACT,  # noqa: E402
                             REFUSAL_REASON_CODES,
                             REFUSAL_RECOVERABILITY)

SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
ADAPTER = Adapter(ROOT / "srdcheck/adapters/srd-5.2.1")


def _rostered_query_types():
    found = re.search(
        r"Query types \(srd-5\.2\.1 adapter[^)]*\):(.*?)\n\n", SKILL, re.S)
    assert found, "SKILL.md: query-type roster not found"
    return {t.strip() for t in found.group(1).replace("\n", " ").split("·")}


def test_query_type_roster_is_complete_and_accurate():
    """The roster reads as exhaustive, so it must be (#78)."""
    rostered = _rostered_query_types()
    declared = set(ADAPTER.query_types)
    assert not declared - rostered, (
        f"SKILL.md omits declared query types: {sorted(declared - rostered)}")
    assert not rostered - declared, (
        f"SKILL.md lists undeclared query types: {sorted(rostered - declared)}")


def test_the_roster_scan_is_not_vacuous():
    """Guard the guard: an unmatched regex would pass the check above."""
    rostered = _rostered_query_types()
    assert len(rostered) >= 20, rostered
    assert "transition.commit" in rostered
    assert "jurisdiction" in rostered


def test_every_refusal_reason_code_is_documented():
    """An agent acting on `data.reason_code` must find it here (#77)."""
    codes = set(REFUSAL_CONTRACT["reason_mappings"])
    assert codes == set(REFUSAL_REASON_CODES), (
        "the contract mapping and the published code tuple disagree")
    assert len(codes) >= 7, codes
    for code in codes:
        assert f"`{code}`" in SKILL, f"SKILL.md never mentions reason code {code}"


def test_every_recoverability_class_is_documented_with_its_handling():
    """The handling rule is per class; stating one rule for all of them is the
    #77 defect."""
    classes = {m["recoverability"]
               for m in REFUSAL_CONTRACT["reason_mappings"].values()}
    # `terminal` is published in REFUSAL_RECOVERABILITY but no reason code maps
    # to it, so SKILL.md documents the classes the engine can actually emit.
    assert classes <= set(REFUSAL_RECOVERABILITY), (
        f"mappings use classes outside the published tuple: "
        f"{sorted(classes - set(REFUSAL_RECOVERABILITY))}")
    assert len(classes) >= 4, classes
    for klass in classes:
        assert f"`{klass}`" in SKILL, (
            f"SKILL.md never mentions recoverability class {klass}")


def test_human_escalation_is_scoped_to_the_authority_class():
    """"Route to a human" must not be stated unconditionally: it is correct for
    `authority` only, and wrong for retry/alternate-path/conflict."""
    authority = {code for code, m in REFUSAL_CONTRACT["reason_mappings"].items()
                 if m["recoverability"] == "authority"}
    assert authority == {"rules-ambiguous", "gm-discretion"}, authority
    assert "do not retry, rephrase, or guess" not in SKILL, (
        "SKILL.md restates the unconditional handling rule removed in #77")
    assert "do not blanket-escalate" in SKILL.lower() or \
           "not blanket-escalate" in SKILL.lower()


def test_exit_two_is_described_as_a_verdict_not_an_error_shape():
    section = SKILL[SKILL.index("Exit 2 is a first-class"):]
    section = section[:section.index("\n3.")]
    assert "not an error shape" in section
    assert "reason_code" in section
    assert "suggested_next_action" in section
    assert "missing_inputs" in section
