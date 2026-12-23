"""The kind of a form question, its country and the answer option (AC-07, AC-09, AC-32).

A result that is not clear is "other" or None, never a guess.
"""
import html
import re

from backend.apply.domain.text import normalize_text

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})


def _fold(text: str) -> str:
    """Normalized text in which "ö" and "oe" are one spelling."""
    return normalize_text(text).translate(_UMLAUTS)


# A question is short. Longer external text is not clear, and it makes the patterns slow.
_MAX_LENGTH = 2000
_GAP = r"(?:\w+ ){0,12}"  # a few words between two parts of a pattern

# ── Kind ─────────────────────────────────────────────────────────────────────
# The patterns run on folded text: lower-case, no punctuation, "ae", "oe", "ue", "ss".

_PERMIT = r"(?:permit|visa|visum|authori[sz]ation|arbeitserlaubnis|arbeitsgenehmigung|aufenthaltstitel)"
_PERMIT_TYPE = re.compile(
    rf"\b(?:type|kind|category) of (?:work )?{_PERMIT}|\b(?:permit|visa) (?:type|status|category)\b"
    rf"|\b(?:art (?:von|der|des)|welche[snr]?) {_PERMIT}")
_WORK_PERMIT = re.compile(
    r"\b(?:authori[sz]ed|authori[sz]ation|eligible|allowed|permitted|right|entitled)"
    r" (?:\w+ )?to (?:\w+ )?work\b"
    r"|\bwork (?:permit|authori[sz]ation)\b|arbeits(?:erlaubnis|genehmigung|berechtigung)"
    rf"|\b(?:duerfen sie|sie duerfen|berechtigt) {_GAP}arbeiten\b")
_SPONSORSHIP = re.compile(r"sponsor")
# Wide on purpose: a false alarm only asks the Job Seeker again.
_PERMIT_TOPIC = re.compile(
    r"\bvisas?\b|\bvisum|sponsor|\bwork permit|\b(?:residence|residency) (?:permit|title|status)"
    r"|authori[sz]ed to|work authori[sz]ation|\b(?:right|eligible|entitled|legally|legal right)\b"
    r"|arbeits(?:erlaubnis|genehmigung|berechtigung)|aufenthalt|arbeitsmarktzugang|blaue karte"
    r"|\bblue card\b|\bgreen card\b")
_FUTURE = re.compile(r"\b(?:future|later|zukunft|zukuenftig\w*|kuenftig\w*|spaeter)\b")
_NOW = re.compile(r"\b(?:now|currently|today|jetzt|derzeit|aktuell|heute)\b")
_WILL = re.compile(r"\b(?:will|would|werden|wuerden)\b")

# These words turn the question around or ask for a different fact.
_NEGATION = re.compile(r"\b(?:no|not|without|nicht|ohne|kein\w*)\b")
_NOT_THE_PERMIT_ITSELF = re.compile(
    r"\b(?:need|require\w*|benoetig\w*|brauch\w*|expir\w*|until|when|wann|wie lange|laeuft|gueltig bis)\b")
# The limits of a permit, or the place and the time of the work: a "yes" to the permit is wrong here.
_LIMITS_OR_CONDITIONS = re.compile(
    r"restrict|befristet|beschraenk|eingeschraenkt"
    r"|\b(?:limit\w*|temporary|permanent|from home|remote\w*|home ?office|weekends?|wochenend\w*"
    r"|shifts?|\w*schicht\w*|nights?|nachts?|overtime|ueberstunden|holidays?|feiertag\w*)\b")
_PAST_OR_CURRENT = re.compile(
    r"\b(?:current|currently|present|previous|former|last|was (?:your|the)|derzeit\w*|aktuell\w*"
    r"|bisherig\w*|letzte\w*|jetzig\w*|momentan\w*|gegenwaertig\w*|frueher\w*)\b")
_EDUCATION = re.compile(r"\b(?:university|college|stud(?:y|ies)|education|degree|studi\w*|ausbildung\w*)\b")

_SALARY = re.compile(
    r"\b(?:salary|compensation|remuneration|expected pay|pay expectations?)\b"
    r"|gehalt(?:s\w*)?\b|verguetung|lohnvorstellung")
_NOTICE_PERIOD = re.compile(r"\b(?:notice period|period of notice)\b|kuendigungsfrist")
_START_DATE = re.compile(
    r"\b(?:when|how soon) (?:can|could|would) you (?:start|begin|join)\b|\bstart(?:ing)? date\b"
    r"|\bavailable to start\b|\bverfuegbar ab\b"
    rf"|\bab wann {_GAP}(?:anfangen|beginnen|starten|verfuegbar)\b"
    rf"|\bwann (?:koennen|koennten) sie {_GAP}(?:anfangen|beginnen|starten)\b"
    r"|eintritts(?:termin|datum)|start(?:termin|datum)|\bfruehest\w* (?:\w+ )?(?:beginn|eintritt|start)")

_LANGUAGE = re.compile(
    r"\b(?:german|english|french|spanish|italian|dutch|polish|russian|ukrainian|portuguese|turkish"
    r"|arabic|chinese|mandarin|cantonese|japanese|swedish|danish|norwegian|finnish|czech|slovak"
    r"|slovenian|hungarian|romanian|bulgarian|croatian|serbian|bosnian|albanian|greek|lithuanian"
    r"|latvian|estonian|hebrew|hindi|urdu|korean|vietnamese|thai|indonesian|persian|farsi|catalan"
    r"|(?:deutsch|englisch|franzoesisch|spanisch|italienisch|niederlaendisch|polnisch|russisch"
    r"|ukrainisch|portugiesisch|tuerkisch|arabisch|chinesisch|japanisch|schwedisch|daenisch"
    r"|norwegisch|finnisch|tschechisch|slowakisch|slowenisch|ungarisch|rumaenisch|bulgarisch"
    r"|kroatisch|serbisch|bosnisch|albanisch|griechisch|litauisch|lettisch|estnisch|hebraeisch"
    r"|koreanisch|vietnamesisch|thailaendisch|indonesisch|persisch|katalanisch)"
    r"(?:kenntnisse|niveau|en? sprache)?)\b")
# "German tax law" is a subject, not a language.
_LANGUAGE_AS_ADJECTIVE = re.compile(
    r"\b(?:german|english|french|spanish|italian|dutch|polish|\w+isch\w+) (?:\w+ )?"
    r"(?:laws?|tax|accounting|market|regulations?|standards?|customers?|clients?|recht|steuerrecht|markt)\b")
_LEVEL = re.compile(
    r"\b(?:level|proficien\w*|speak|fluen\w*|how (?:well|good)|skills|wie gut|sprechen|beherrsch\w*"
    r"|fliessend)\b|kenntnisse|niveau")

_FACT = re.compile(
    r"\bdriv(?:er s|ers|ing) licen[cs]e\b|fuehrerschein|\byears of (?:\w+ ){0,2}experience\b"
    r"|\bjahre (?:\w+ )?\w*erfahrung")


def _permit_kinds(text: str) -> list:
    """The work permit and sponsorship topics of the question."""
    kinds = []
    if _PERMIT_TYPE.search(text):
        kinds.append("work_permit_type")
    elif _WORK_PERMIT.search(text):
        unclear = _NOT_THE_PERMIT_ITSELF.search(text) or _LIMITS_OR_CONDITIONS.search(text)
        kinds.append("other" if unclear else "work_permit")
    if _SPONSORSHIP.search(text):
        kinds.append(_sponsorship_kind(text))
    return ["other"] if kinds and _NEGATION.search(text) else kinds


def has_permit_topic(text: str) -> bool:
    """True if the answer depends on the country, also when the kind is not clear."""
    folded = _fold(text)
    return bool(_PERMIT_TOPIC.search(folded)
                or (len(text) <= _MAX_LENGTH and _permit_kinds(folded)))


def has_sensitive_topic(text: str) -> bool:
    """True for a question about a Sensitive Answer, also when the kind is not clear (AC-07)."""
    folded = _fold(text)
    return (has_permit_topic(text)
            or any(p.search(folded) for p in (_SALARY, _NOTICE_PERIOD, _START_DATE))
            or bool(_LANGUAGE.search(folded) and _LEVEL.search(folded)))


def _sponsorship_kind(text: str) -> str:
    """"Now or in the future" has no kind: an answer for one time only can be wrong."""
    if _FUTURE.search(text):
        return "other" if _NOW.search(text) else "visa_sponsorship_future"
    return "other" if _WILL.search(text) else "visa_sponsorship_now"


def question_kind(text: str) -> str:
    """The AnswerKind of the question. "other" if it is not clear or has two topics."""
    if len(text) > _MAX_LENGTH:
        return "other"
    folded = _fold(text)
    kinds = _permit_kinds(folded)
    if _SALARY.search(folded):
        kinds.append("other" if _PAST_OR_CURRENT.search(folded) else "salary")
    if _NOTICE_PERIOD.search(folded):
        kinds.append("notice_period")
    if _START_DATE.search(folded):
        unclear = _PAST_OR_CURRENT.search(folded) or _EDUCATION.search(folded)
        kinds.append("other" if unclear else "start_date")
    languages = _LANGUAGE.findall(folded)
    if languages and _LEVEL.search(folded):
        one = len(languages) == 1 and not _LANGUAGE_AS_ADJECTIVE.search(folded)
        kinds.append("language_level" if one else "other")
    if not kinds:
        return "fact" if _FACT.search(folded) else "other"
    return kinds[0] if len(kinds) == 1 else "other"


# ── Country ──────────────────────────────────────────────────────────────────
# All countries, not only those of backend/countries.py: a second country in a question
# must never be invisible. Each line is "code:folded names", the names with "|" between them.

_COUNTRY_NAMES = """
AD:andorra
AE:united arab emirates|uae|vereinigten? arabischen? emirate[n]?|vae
AF:afghanistan
AG:antigua
AL:albania|albanien
AM:armenia|armenien
AO:angola
AR:argentina|argentinien
AS:american samoa
AT:austria|oesterreich
AU:australia|australien
AW:aruba
AZ:azerbaijan|aserbaidschan
BA:bosnia|bosnien
BB:barbados
BD:bangladesh|bangladesch
BE:belgium|belgien
BF:burkina faso
BG:bulgaria|bulgarien
BH:bahrain
BI:burundi
BJ:benin
BM:bermuda
BN:brunei
BO:bolivia|bolivien
BR:brazil|brasilien
BS:bahamas
BT:bhutan
BW:botswana
BY:belarus|weissrussland
BZ:belize
CA:canada|kanada
CD:democratic republic of the congo|demokratischen? republik kongo
CF:central african republic|zentralafrikanischen? republik
CG:congo|kongo
CH:switzerland|schweiz
CI:ivory coast|côte d ivoire|elfenbeinkueste
CL:chile
CM:cameroon|kamerun
CN:china
CO:colombia|kolumbien
CR:costa rica
CU:cuba|kuba
CV:cape verde|kap verde
CW:curacao
CY:cyprus|zypern
CZ:czech republic|czechia|tschechien|tschechischen? republik
DE:germany|deutschland|bundesrepublik|brd
DJ:djibouti|dschibuti
DK:denmark|daenemark
DM:dominica
DO:dominican republic|dominikanischen? republik
DZ:algeria|algerien
EC:ecuador
EE:estonia|estland
EG:egypt|aegypten
ER:eritrea
ES:spain|spanien
ET:ethiopia|aethiopien
FI:finland|finnland
FJ:fiji|fidschi
FM:micronesia|mikronesien
FO:faroe islands|faeroeer
FR:france|frankreich
GA:gabon|gabun
GB:united kingdom|uk|great britain|britain|england|scotland|wales|northern ireland|grossbritannien|vereinigten? koenigreich|schottland|nordirland
GD:grenada
GE:georgien
GH:ghana
GI:gibraltar
GL:greenland|groenland
GM:gambia
GN:guinea
GQ:equatorial guinea|aequatorialguinea
GR:greece|griechenland
GT:guatemala
GU:guam
GW:guinea bissau
GY:guyana
HK:hong kong|hongkong
HN:honduras
HR:croatia|kroatien
HT:haiti
HU:hungary|ungarn
ID:indonesia|indonesien
IE:ireland|irland
IL:israel
IN:india|indien
IQ:iraq|irak
IR:iran
IS:iceland
IT:italy|italien
JM:jamaica|jamaika
JO:jordan|jordanien
JP:japan
KE:kenya|kenia
KG:kyrgyzstan|kirgisistan
KH:cambodia|kambodscha
KI:kiribati
KM:comoros|komoren
KN:saint kitts
KP:north korea|nordkorea
KR:south korea|suedkorea
KW:kuwait
KY:cayman islands|kaimaninseln
KZ:kazakhstan|kasachstan
LA:laos
LB:lebanon|libanon
LC:saint lucia
LI:liechtenstein
LK:sri lanka
LR:liberia
LS:lesotho
LT:lithuania|litauen
LU:luxembourg|luxemburg
LV:latvia|lettland
LY:libya|libyen
MA:morocco|marokko
MC:monaco
MD:moldova|moldau|moldawien
ME:montenegro
MG:madagascar|madagaskar
MH:marshall islands|marshallinseln
MK:north macedonia|nordmazedonien|mazedonien
ML:mali
MM:myanmar|burma|birma
MN:mongolia|mongolei
MO:macau|macao
MR:mauritania|mauretanien
MT:malta
MU:mauritius
MV:maldives|malediven
MW:malawi
MX:mexico|mexiko
MY:malaysia
MZ:mozambique|mosambik
NA:namibia
NE:niger
NG:nigeria
NI:nicaragua
NL:netherlands|holland|niederlande[n]?
NO:norway|norwegen
NP:nepal
NR:nauru
NZ:new zealand|neuseeland
OM:oman
PA:panama
PE:peru
PG:papua new guinea|papua neuguinea
PH:philippines|philippinen
PK:pakistan
PL:poland|polen
PR:puerto rico
PS:palestine|palaestina
PT:portugal
PW:palau
PY:paraguay
QA:qatar|katar
RO:romania|rumaenien
RS:serbia|serbien
RU:russia|russland|russian federation
RW:rwanda|ruanda
SA:saudi arabia|saudi arabien
SB:solomon islands|salomonen
SC:seychelles|seychellen
SD:sudan
SE:sweden|schweden
SG:singapore|singapur
SI:slovenia|slowenien
SK:slovakia|slowakei|slovak republic|slowakischen? republik
SL:sierra leone
SM:san marino
SN:senegal
SO:somalia
SR:suriname
SS:south sudan|suedsudan
ST:sao tome
SV:el salvador
SY:syria|syrien
SZ:eswatini|swaziland
TD:chad|tschad
TG:togo
TH:thailand
TJ:tajikistan|tadschikistan
TL:timor leste|east timor|osttimor
TM:turkmenistan
TN:tunisia|tunesien
TO:tonga
TR:turkey|turkiye|tuerkiye|tuerkei
TT:trinidad
TV:tuvalu
TW:taiwan
TZ:tanzania|tansania
UA:ukraine
UG:uganda
US:usa|united states|vereinigten? staaten
UY:uruguay
UZ:uzbekistan|usbekistan
VA:vatican|vatikan\\w*
VC:saint vincent
VE:venezuela
VI:virgin islands
VN:vietnam|viet nam
VU:vanuatu
WS:samoa
XK:kosovo
YE:yemen|jemen
ZA:south africa|suedafrika
ZM:zambia|sambia
ZW:zimbabwe|simbabwe
"""

# An adjective or an unclear name never gives a country. It only shows that there is a second one.
_WEAK_NAMES = """
AT:austrian|oesterreichisch\\w*
AU:australian
CA:canadian|kanadisch\\w*
CH:swiss|schweizer\\w*
CN:chinese
DE:german|deutsch|deutsche[nrs]?
FR:french|franzoesisch\\w*
GB:british|britisch\\w*
IN:indian
IT:italian
KR:korea
NL:dutch|niederlaendisch\\w*
PL:polish|polnisch\\w*
US:american?|amerikanisch\\w*|amerika
"""


def _name_table() -> tuple:
    """((pattern, code, weak), ...), the longest names first, so "south sudan" wins."""
    rows = [(name, code, weak)
            for table, weak in ((_COUNTRY_NAMES, False), (_WEAK_NAMES, True))
            for code, names in (line.split(":") for line in table.split("\n") if line)
            for name in names.split("|")]
    rows.sort(key=lambda row: len(row[0]), reverse=True)
    # A German genitive: "Deutschlands", "Österreichs".
    return tuple((name + ("s?" if name.endswith(("land", "reich")) else ""), code, weak)
                 for name, code, weak in rows)


_NAMES = _name_table()
_NAME = re.compile(r"\b(?:" + "|".join(f"({name})" for name, _, _ in _NAMES) + r")\b"
                   r"(?P<of_company>(?: based)? (?:company|unternehmen|firma|konzern|dollars?)\b)?")

# A region, "outside of", a headquarters or a name with two meanings: no one clear country.
_NO_ONE_COUNTRY = re.compile(
    r"\b(?:eu|eea|ewr|europe\w*|europa\w*|schengen|dach|abroad|ausland|worldwide|weltweit|outside"
    r"|ausserhalb|other than|except|excluding|ausser|another country|andere[nms]? land\w*|elsewhere"
    r"|non|headquarter\w*|hauptsitz|georgia|new mexico|new england|new south wales|new jersey|isle of man|island)\b")
# The German name of Iceland is also an English noun: "Staten Island".
_GERMAN_ICELAND = re.compile(r"\b(in|fuer|nach) island\b")
# Codes in capital letters, "Deutschland/AT/CH". They show a second country and never give one.
_CODES = re.compile(r"\b(?:DE|AT|CH|GB|PL|FR|ES|NL|SE|DK|CZ|LU)\b")
_SENTENCE_END = re.compile(r"(?<=[.?!])\s+")

# "US" is also a pronoun and a part of "u.s.w.", so it counts only in these forms.
_US_DOTTED = re.compile(r"\bu\.\s?s\.(?!\s?w\b)(?:\s?a\b\.?)?", re.IGNORECASE)
_US_AFTER_ARTICLE = re.compile(r"\b(the|den) us\b", re.IGNORECASE)
_US_CAPITALS = re.compile(
    r"(?<=\b[Ii]n )US\b"
    r"|(?<!with )(?<!join )(?<!tell )(?<!about )(?<!for )(?<!contact )(?<!follow )"
    r"\bUS(?= (?:work|visa|employment|citizen))")
_US_OTHER = re.compile(r"\bUS\b(?!\$)")


def _spell_out_us(text: str) -> str:
    plain = _US_AFTER_ARTICLE.sub(r"\1 usa", _US_DOTTED.sub(" usa ", text))
    # In a text with capital letters only, "US" can be the pronoun.
    if not any(c.islower() for c in plain):
        return plain
    return _US_OTHER.sub("american", _US_CAPITALS.sub("usa", plain))  # the rest is only a hint


def _countries(text: str) -> tuple[set, set]:
    """(codes that the folded text names, codes of adjectives and companies)."""
    named, hinted = set(), set()
    for match in _NAME.finditer(text):
        index = next(i for i, name in enumerate(match.groups()) if name)
        _, code, weak = _NAMES[index]
        (hinted if weak or match["of_company"] else named).add(code)
    return named, hinted


def _question_sentences(sentences: list) -> list:
    """The sentences that ask. One sentence alone is always the question."""
    if len(sentences) == 1:
        return sentences
    return [sentence for sentence in sentences if question_kind(sentence) != "other"]


def question_country(text: str) -> str | None:
    """ISO 3166-1 alpha-2 of the one country that the question names, or None."""
    raw = html.unescape(text or "")
    if len(raw) > _MAX_LENGTH:
        return None
    sentences = [_GERMAN_ICELAND.sub(r"\1 iceland", _fold(part))
                 for part in _SENTENCE_END.split(_spell_out_us(raw)) if part.strip()]
    if any(_NO_ONE_COUNTRY.search(sentence) for sentence in sentences):
        return None
    named, hinted = _countries(" ".join(sentences))
    if any(c.islower() for c in raw):
        hinted |= set(_CODES.findall(raw))
    if len(named) != 1 or not hinted <= named:
        return None
    # A country in a sentence about the company is not the country of the question.
    asked = [_countries(sentence)[0] for sentence in _question_sentences(sentences)]
    return next(iter(named)) if any(asked) else None


# ── Answer option ────────────────────────────────────────────────────────────

# Signs that change a value and that the normalization removes: "< 3", "3.5" and "3-5".
_VALUE_SIGNS = re.compile(r"[<>≤≥=%€$£]|(?<=\d)\s?[-–.,]\s?(?=\d)")


_YES_NO = {"yes": "yes", "ja": "yes", "no": "no", "nein": "no"}


def yes_or_no(value: str) -> str | None:
    """"yes" for exactly "Yes" or "Ja", "no" for exactly "No" or "Nein", or None (AC-09)."""
    return _YES_NO.get(normalize_text(value))


def _option_key(value: str) -> tuple:
    signs = _VALUE_SIGNS.findall(html.unescape(value))
    return normalize_text(value), tuple(sign.strip() for sign in signs)


def match_option(value: str, options: list) -> str | None:
    """The one option that is equal to `value` after normalization, or None.

    "Yes" is also equal to "Ja" and "No" to "Nein", if no option has the same word.
    """
    key = _option_key(value)
    if not key[0]:
        return None
    equal = [option for option in options if _option_key(option) == key]
    if not equal and yes_or_no(value):
        equal = [option for option in options if yes_or_no(option) == yes_or_no(value)]
    return equal[0] if len(equal) == 1 else None
