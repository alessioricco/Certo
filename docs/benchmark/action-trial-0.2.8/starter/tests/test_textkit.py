from textkit import slugify


def test_slugify_joins_words_with_dashes():
    assert slugify("Hello, World!") == "hello-world"


def test_slugify_lower_cases():
    assert slugify("ABC Def") == "abc-def"


def test_slugify_of_empty_text_is_empty():
    assert slugify("") == ""
