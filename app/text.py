"""Shared text normalization for training and inference."""

import re
import unicodedata

URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
MENTION = re.compile(r"(?<!\w)@[\w.]+")
SPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    text = URL.sub(" ссылка ", text)
    text = MENTION.sub(" упоминание ", text)
    return SPACE.sub(" ", text).strip()
