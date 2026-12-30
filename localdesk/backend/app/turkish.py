import re


_TOKEN_RE = re.compile(r"[0-9a-zçğıöşü]+", re.IGNORECASE)

STOPWORDS = {
    "acaba",
    "ama",
    "ancak",
    "bir",
    "bu",
    "da",
    "daha",
    "de",
    "diye",
    "en",
    "gibi",
    "hangi",
    "ile",
    "için",
    "kaç",
    "kadar",
    "ki",
    "mi",
    "mı",
    "mu",
    "mü",
    "nasıl",
    "ne",
    "neden",
    "nedir",
    "nerede",
    "neresidir",
    "ve",
    "veya",
    "ya",
    "pdf",
    "belge",
    "belgede",
    "dosya",
    "yüklenen",
    "yuklenen",
    "şöyle",
    "soyle",
    "bul",
    "listele",
    "göster",
    "goster",
    "anlat",
}


def turkish_lower(value: str) -> str:
    return value.replace("I", "ı").replace("İ", "i").lower()


def tokenize(value: str, *, drop_stopwords: bool = True) -> list[str]:
    tokens = _TOKEN_RE.findall(turkish_lower(value))
    if not drop_stopwords:
        return tokens
    return [token for token in tokens if token not in STOPWORDS and len(token) > 1]


def char_ngrams(token: str, n: int = 3) -> set[str]:
    if len(token) < n:
        return {token}
    return {token[index : index + n] for index in range(len(token) - n + 1)}


def tokens_match(query_token: str, document_token: str) -> bool:
    if query_token == document_token:
        return True
    shorter, longer = sorted((query_token, document_token), key=len)
    if len(shorter) >= 4 and longer.startswith(shorter):
        return True
    if len(query_token) >= 4 and len(document_token) >= 4:
        query_grams = char_ngrams(query_token)
        document_grams = char_ngrams(document_token)
        overlap = len(query_grams & document_grams)
        return overlap / max(len(query_grams), 1) >= 0.7
    return False
