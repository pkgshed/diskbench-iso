"""Checks the diceware passphrases that the live system sets as the
root password."""


def joins_words(passphrase: str, wordlist: set[str], word_count: int) -> bool:
    """Tells whether PASSPHRASE is WORD_COUNT words of WORDLIST joined by
    hyphens. Some words hold a hyphen themselves, such as t-shirt, so
    each way to split the passphrase counts."""
    parts = passphrase.split("-")

    def joins_from(start: int, words_left: int) -> bool:
        if start == len(parts):
            return words_left == 0
        return words_left > 0 and any(
            "-".join(parts[start:end]) in wordlist and joins_from(end, words_left - 1)
            for end in range(start + 1, len(parts) + 1)
        )

    return joins_from(0, word_count)
