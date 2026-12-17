import re
from difflib import SequenceMatcher
from operator import attrgetter

EN_LAYOUT = "qwertyuiop[]asdfghjkl;'zxcvbnm,.`"
RU_LAYOUT = "йцукенгшщзхъфывапролджэячсмитьбюё"
EN_TO_RU = str.maketrans(EN_LAYOUT, RU_LAYOUT)
RU_TO_EN = str.maketrans(RU_LAYOUT, EN_LAYOUT)


def normalize(text):
    return str(text).lower().replace('ё', 'е')


def get_words(text):
    return re.findall(r'\w+', normalize(text))


def is_similar(query_word, word):
    if query_word in word:
        return True
    if len(query_word) < 4:
        return False
    limit = 0.75
    if SequenceMatcher(None, query_word, word).ratio() >= limit:
        return True
    prefix = word[:len(query_word)]
    return SequenceMatcher(None, query_word, prefix).ratio() >= limit


def get_variants(query):
    query = normalize(query.strip())
    return {query, query.translate(EN_TO_RU), query.translate(RU_TO_EN)}


def get_text(obj, fields):
    values = []
    for field in fields:
        value = attrgetter(field)(obj)
        if value is not None:
            values.append(str(value))
    return normalize(' '.join(values))


def search_queryset(queryset, query, fields, fuzzy=False):
    if not query.strip():
        return queryset
    variants = get_variants(query) if fuzzy else {normalize(query.strip())}
    found = []
    for obj in queryset:
        text = get_text(obj, fields)
        words = get_words(text)
        for variant in variants:
            if variant in text:
                found.append(obj.pk)
                break
            if fuzzy:
                query_words = get_words(variant)
                if query_words and all(any(is_similar(q, w) for w in words) for q in query_words):
                    found.append(obj.pk)
                    break
    return queryset.filter(pk__in=found)
