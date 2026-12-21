"""A request made of parts, and the last check before it leaves (Document masking specs v1.0, B7,
B10, B11, B18; R7, R8, R10, R16; T6, T7, T12, T19)."""

import re
import time

import pytest

from aios_backend import privacy
from aios_backend.privacy import masker, rules
from aios_backend.privacy.masker import Part

NAMES = re.compile(r"Sara Bianchi|Marco Rossi|Anna Rossi|Rose\b")


@pytest.fixture(autouse=True)
def names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        rules, "ENTITIES", lambda t: [(m.start(), m.end(), "PERSON") for m in NAMES.finditer(t)]
    )


def ask(parts: list[Part], known: dict[str, str] | None = None, **more: object) -> privacy.Masked:
    content = "".join(p.text for p in parts)
    policy = more.pop("policy", None) or privacy.policy(rules.DEFAULT_OFF)
    return privacy.mask(
        [{"role": "user", "content": content}],
        policy,
        instruct=False,
        parts={content: parts},
        known=known,
        first=parts[-1].text,
        **more,
    )


def test_ac_DM_T7_question_document_and_web_share_one_table() -> None:
    page = "Sara Bianchi must give 60 days notice."
    out = ask(
        [
            Part("Sara Bianchi, and Marco Rossi, a footballer.\n", light=True),
            Part(page, finds=((0, 12, "PERSON"),)),
            Part("\nQuestion: when does Sara Bianchi leave?"),
        ],
        known={"Sara Bianchi": "PERSON"},
    )
    assert out.messages[0]["content"] == (
        # A new name on a public page goes as written; one the conversation hides does not (R16).
        "[PERSON_1], and Marco Rossi, a footballer.\n"
        "[PERSON_1] must give 60 days notice.\n"
        "Question: when does [PERSON_1] leave?"
    )
    assert [p.text for p in out.parts] == [
        "[PERSON_1], and Marco Rossi, a footballer.\n",
        "[PERSON_1] must give 60 days notice.",
        "\nQuestion: when does [PERSON_1] leave?",
    ]


def test_ac_DM_a_document_part_is_not_read_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its names were found when it was checked, a web page has none looked for (T22, R16)."""
    read: list[str] = []
    monkeypatch.setattr(rules, "ENTITIES", lambda t: read.append(t) or [])
    ask([Part("web", light=True), Part("Lee signs.", finds=((0, 3, "PERSON"),)), Part("ok?")])
    assert read == ["ok?"]


def test_ac_DM_T6_a_name_from_another_page_links_its_forms() -> None:
    """The full name stands on a page that is not sent; the page sent says "Ms Bianchi"."""
    out = ask(
        [Part("Ms Bianchi pays. S. Bianchi signs.", finds=()), Part(" Who signs?")],
        known={"Sara Bianchi": "PERSON", "Zoe Lang": "PERSON"},
    )
    assert out.parts[0].text == "Ms [PERSON_1] pays. [PERSON_1] signs."
    assert out.table == {"PERSON_1": "Sara Bianchi"}  # nothing of a person who is not in it


def test_ac_DM_B10_a_single_word_of_a_document_is_not_spread() -> None:
    out = ask(
        [Part("Rose signed.", finds=((0, 4, "PERSON"),)), Part("Rose wine.", finds=())],
        known={"Rose": "PERSON"},
    )
    assert [p.text for p in out.parts] == ["[PERSON_1] signed.", "Rose wine."]


def test_ac_DM_C2_what_the_person_sends_goes_in_documents_too() -> None:
    policy = privacy.policy(rules.DEFAULT_OFF, (), (), (), ["Sara Bianchi"])
    parts = [Part("Sara Bianchi, pin: 4711", finds=((0, 12, "PERSON"),)), Part(" ok?")]
    known = {"Sara Bianchi": "PERSON", "4711": "PASSWORD"}
    assert ask(parts, known, policy=policy).parts[0].text == "Sara Bianchi, pin: [PASSWORD_1]"


def test_ac_DM_kinds_switched_off_stay_off_for_document_finds() -> None:
    parts = [Part("Acme Ltd in Turin.", finds=((0, 8, "COMPANY"),)), Part(" ok?")]
    assert ask(parts, {"Acme Ltd": "COMPANY", "Turin": "PLACE"}).parts[0].text == parts[0].text


def test_ac_DM_one_number_written_two_ways_is_one_value() -> None:
    out = ask(
        [
            Part("IBAN IT60 X054 2811 1010 0000 0123 456."),
            Part(" Is IT60X0542811101000000123456 ok?"),
        ]
    )
    assert out.parts[1].text == " Is [IBAN_1] ok?" and "[IBAN_1]" in out.parts[0].text


def test_ac_DM_parts_that_do_not_make_the_message_are_ignored() -> None:
    """Then the whole message is searched as typed text: nothing slips past as "already read"."""
    out = privacy.mask(
        [{"role": "user", "content": "Sara Bianchi calls"}],
        privacy.policy(rules.DEFAULT_OFF),
        instruct=False,
        parts={"Sara Bianchi calls": [Part("Sara Bianchi", light=True)]},
    )
    assert out.messages[0]["content"] == "[PERSON_1] calls"


# ------------------------------------------------------------------ the leak check
@pytest.mark.parametrize(
    "written",
    ["Sara  Bianchi", "Sara\nBianchi", "SARA\n  BIANCHI", "Sara - Bianchi", "S a r a Bianchi",
     "Sara Bian-\nchi", "sara_bianchi"],
)  # fmt: skip
def test_ac_DM_T12_a_missed_copy_is_hidden_and_counted(written: str) -> None:
    out = ask([Part(f"From {written}, today.", finds=()), Part(" ok?")], {"Sara Bianchi": "PERSON"})
    assert out.parts[0].text == "From [PERSON_1], today."
    assert out.table == {"PERSON_1": "Sara Bianchi"}
    assert out.repaired == (0 if written == "sara_bianchi" else 1)


@pytest.mark.parametrize(
    "text",
    [
        "a rosebud. Rose wine",  # a single word: as the finder decided
        "Ask Sara. Bianchi is a colour.",  # two sentences
        "Sara Bianchini",  # another name
        "It costs 47.11 or 47 11",  # a short code is not looked for across marks
    ],
)
def test_ac_DM_the_leak_check_leaves_other_words(text: str) -> None:
    known = {"Sara Bianchi": "PERSON", "Rose": "PERSON", "4711": "PASSWORD"}
    out = ask([Part(text, finds=()), Part(" ok?")], known)
    assert (out.repaired, "[" in out.parts[0].text.replace("Ask Sara. [PERSON_1]", "")) == (
        0,
        False,
    )


@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("Signed by A. Rose.", "Signed by [PERSON_1]."),
        ("Signed by A.Rose.", "Signed by [PERSON_1]."),
        ("Signed by A.Rose. She likes a rose.", "Signed by [PERSON_1]. She likes a rose."),
        ("Signed by A.\nRose. She likes a rose.", "Signed by [PERSON_1]. She likes a rose."),
        ("Signed by A Rose. She likes a rose.", None),  # no dot: only the names model can tell
        ("He gave her a rose.", None),
        ("The sun rose. A rose is red.", None),
        ("A question arose.", None),
    ],
)
def test_ac_DM_B11_an_initial_is_told_from_a_word_by_its_dot(text: str, sent: str | None) -> None:
    out = ask([Part(text, finds=()), Part(" ok?")], {"Anna Rose": "PERSON"})
    assert out.parts[0].text == (sent or text)


def test_ac_DM_T12_a_value_that_cannot_be_hidden_stops_the_send(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(masker, "_repair", lambda spans, hits: spans)
    with pytest.raises(masker.Leak) as raised:
        ask([Part("Sara\nBianchi", finds=()), Part(" ok?")], {"Sara Bianchi": "PERSON"})
    assert "Bianchi" not in str(raised.value)


def test_ac_DM_T22_a_questions_parts_are_masked_quickly() -> None:
    """8,000 tokens of a customer list with 2,000 known people. The spec's 100 ms are for the
    8 GB laptop; this guards the order of size on any computer."""
    people = {f"Name{i} Surname{i}": "PERSON" for i in range(2000)}
    rows = [f"Contact: Name{i} Surname{i}; Note: pays in {i} days" for i in range(480)]
    parts = [Part("\n".join(rows[i : i + 40]), finds=()) for i in range(0, 480, 40)]
    start = time.perf_counter()
    out = ask([*parts, Part(" ok?")], people)
    took = time.perf_counter() - start
    assert len(out.table) == 480
    assert took < 2.0, took
