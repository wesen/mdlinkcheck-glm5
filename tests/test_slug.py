"""Unit tests for the frozen slug algorithm (TASK.md.txt:58).

These exercise the tricky punctuation / spacing rules directly.
"""

from mdlinkcheck.parser import slugify


def test_worked_example_faq_help():
    # The canonical example from the spec: "## FAQ & Help" -> "faq--help".
    assert slugify("FAQ & Help") == "faq--help"


def test_simple_heading():
    assert slugify("My Title") == "my-title"


def test_lowercase_only():
    assert slugify("AllCAPS") == "allcaps"


def test_digits_preserved():
    assert slugify("Section 42") == "section-42"


def test_existing_hyphens_preserved():
    assert slugify("already-hyphenated") == "already-hyphenated"


def test_multiple_spaces_become_multiple_hyphens():
    assert slugify("a   b") == "a---b"  # three spaces -> three hyphens


def test_punctuation_removed():
    # Everything that is not [a-z0-9 space -] is removed AFTER lowercasing.
    assert slugify("Hello, World!") == "hello-world"
    assert slugify("(parenthetical)") == "parenthetical"
    assert slugify("a.b.c") == "abc"


def test_only_punctuation_yields_empty():
    assert slugify("!!!") == ""
    assert slugify("") == ""


def test_leading_and_trailing_whitespace_stripped():
    assert slugify("   padded   ") == "padded"


def test_non_ascii_letter_removed():
    # "café" -> lowercase "café" -> é removed -> "caf"
    assert slugify("café") == "caf"


def test_underscore_not_preserved():
    # Underscore is not in the allowed set; it is removed (GitHub does replace
    # it, but the spec's documented subset removes it).
    assert slugify("foo_bar") == "foobar"
