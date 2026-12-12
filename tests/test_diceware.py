"""Checks how the boot tests recognize a diceware passphrase."""

import pytest

from diceware import joins_words

WORDLIST = {"abacus", "shirt", "t-shirt", "yo-yo", "zoom"}


@pytest.mark.parametrize(
    ("passphrase", "word_count"),
    [
        ("abacus-zoom", 2),
        ("abacus-t-shirt-zoom", 3),
        ("yo-yo-yo-yo", 2),
        ("t-shirt-shirt", 2),
    ],
)
def test_joins_words_accepts_words_of_the_list(passphrase: str, word_count: int) -> None:
    assert joins_words(passphrase, WORDLIST, word_count)


@pytest.mark.parametrize(
    ("passphrase", "word_count", "reason"),
    [
        ("abacus-zoom", 3, "too few words"),
        ("abacus-zoom-zoom", 2, "too many words"),
        ("abacus-zebra", 2, "a word outside the list"),
        ("abacus--zoom", 2, "an empty word"),
        ("", 1, "no word"),
    ],
)
def test_joins_words_rejects_other_passphrases(
    passphrase: str, word_count: int, reason: str
) -> None:
    assert not joins_words(passphrase, WORDLIST, word_count), reason
