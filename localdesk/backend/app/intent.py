from app.turkish import tokenize, turkish_lower


SMALLTALK = {
    "merhaba",
    "selam",
    "selamlar",
    "nasılsın",
    "nasilsin",
    "naber",
    "hey",
    "hello",
    "hi",
    "günaydın",
    "gunaydin",
    "iyi günler",
    "iyi aksamlar",
    "iyi akşamlar",
    "teşekkürler",
    "tesekkurler",
    "sağol",
    "sagol",
    "teşekkür ederim",
}

SYNONYMS = {
    "sertifika": ["certificate", "certificates", "certification", "certified"],
    "sertifikalar": ["certificate", "certificates", "certification"],
    "sertifikaları": ["certificate", "certificates", "certification"],
    "deneyim": ["experience", "employment", "work"],
    "eğitim": ["education", "university", "degree"],
    "egitim": ["education", "university", "degree"],
    "beceri": ["skill", "skills"],
    "beceriler": ["skill", "skills"],
    "iş": ["job", "role", "position"],
    "unvan": ["title", "position"],
    "adres": ["address"],
    "telefon": ["phone", "mobile"],
    "eğitimler": ["education"],
    "kdv": ["katma", "değer", "vergisi", "vat"],
    "oran": ["rate", "percentage"],
    "tutar": ["amount", "total", "bedel"],
    "bedel": ["tutar", "amount", "ücret", "ucret"],
    "tarih": ["date"],
    "fatura": ["invoice"],
}


def is_smalltalk(question: str) -> bool:
    normalized = " ".join(turkish_lower(question).replace("?", " ").split())
    if normalized in SMALLTALK:
        return True
    tokens = tokenize(question, drop_stopwords=False)
    return len(tokens) <= 2 and any(token in SMALLTALK for token in tokens)


def expand_query_tokens(question: str) -> list[str]:
    tokens = tokenize(question)
    expanded: list[str] = []
    for token in tokens:
        if token not in expanded:
            expanded.append(token)
        for value in synonyms_for(token):
            if value not in expanded:
                expanded.append(value)
    return expanded


def synonyms_for(token: str) -> list[str]:
    values: list[str] = []
    for key, mapped in SYNONYMS.items():
        if token == key or (len(key) >= 5 and token.startswith(key)):
            values.extend(mapped)
    return values
