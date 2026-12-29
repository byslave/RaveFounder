from app.turkish import tokenize, turkish_lower


def test_turkish_lower_maps_dotted_and_dotless_i():
    assert turkish_lower("İSTANBUL") == "istanbul"
    assert turkish_lower("IĞDIR") == "ığdır"
    assert turkish_lower("ŞİRKET") == "şirket"


def test_tokenize_keeps_turkish_letters_and_drops_punctuation():
    assert tokenize("KDV oranı %20'dir.") == ["kdv", "oranı", "20", "dir"]
