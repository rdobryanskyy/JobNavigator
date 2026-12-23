"""Which consent of a form is the data processing consent of this application (AC-13, AC-24).

A list of complete sentences, because a wrong "yes" gives a legal consent that the Job Seeker did
not select. Each other text is not this consent: a second purpose, a time period, a negation or a
form that is not here. The Job Seeker decides then.
"""
import re

from backend.apply.domain.text import normalize_text

# The patterns run on normalized text: lower-case words with one space, no punctuation
_DATA_EN = r"(?:my|your) (?:personal |application )?(?:data|information)"
_FOR_EN = (r"(?:for|in connection with|as part of|in the context of|for the purposes? of) "
           r"(?:processing )?(?:(?:this|my|the) )?(?:job )?application(?: process| procedure)?")
_CONSENT_EN = r"(?:i (?:hereby )?)?(?:consent|agree|give my consent) to"
_DATA_DE = (r"meiner (?:personenbezogenen |persönlichen )?"
            r"(?:daten|bewerbungsdaten|bewerberdaten)")
_FOR_DE = (r"(?:für|im rahmen|zum zwecke?|zwecks|zur bearbeitung) "
           r"(?:(?:diese|dieser|dieses|die|der|das|des|meine|meiner) )?"
           r"(?:bewerbung|bewerbungsverfahrens?|bewerbungsprozess(?:es)?)")
_PROCESSING_DE = rf"verarbeitung {_DATA_DE} {_FOR_DE}"
_SENTENCES = tuple(re.compile(pattern) for pattern in (
    rf"{_CONSENT_EN} (?:the )?processing of {_DATA_EN} {_FOR_EN}",
    rf"(?:{_CONSENT_EN} )?process {_DATA_EN} {_FOR_EN}",
    rf"ich willige (?:hiermit )?in die {_PROCESSING_DE} ein",
    rf"ich stimme (?:hiermit )?der {_PROCESSING_DE} zu",
    rf"ich bin (?:damit )?mit der {_PROCESSING_DE} einverstanden",
    rf"(?:einwilligung in die|zustimmung zur) {_PROCESSING_DE}"))


def is_data_processing_consent(text: str) -> bool:
    plain = normalize_text(text)
    return any(sentence.fullmatch(plain) for sentence in _SENTENCES)
