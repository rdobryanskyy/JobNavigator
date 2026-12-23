// extension/lib/autofill_match.js — pure, no DOM. Loaded before content_autofill_fill.js.
(function () {
  function normalizeLabel(s) {
    return (s || '')
      .toLowerCase()
      .replace(/['']/g, "'")
      .replace(/[^a-z0-9]+/g, ' ')
      .trim();
  }

  // True only when the normalized phrase is in the normalized text as whole words.
  function hasWords(text, phrase) {
    return !!phrase && (' ' + text + ' ').includes(' ' + phrase + ' ');
  }

  // Examine the raw text: normalizeLabel removes the case that separates "US" from "us".
  // "u.s.w." is German for "and so on". "WORK FOR US" in capitals has the pronoun.
  const COUNTRY_PATTERNS = {
    US: [/\bunited states\b|\bvereinigten? staaten\b|\busa\b|\bu\.\s?s\b(?!\.?\s?w\b)|\bthe us\b/gi,
         /(?<!\b(?:FOR|WITH|JOIN|ABOUT|CONTACT|TO|LET|TELL|GIVE|HELP)\s)\bUS\b/g],
  };
  const EXCLUDED_BEFORE = /\b(?:outside|not|other than|except|excluding|außerhalb|ausserhalb|nicht|außer)\b[^.?!]{0,30}$/i;
  // The common other countries of a job form, in English and German. \b does not know umlauts.
  const OTHER_COUNTRY = new RegExp('(?<![a-zà-ÿ])(?:' + [
    'germany|deutschland|austria|österreich|switzerland|schweiz|france|frankreich|italy|italien',
    'spain|spanien|portugal|netherlands|niederlande|belgium|belgien|luxembourg|luxemburg',
    'ireland|irland|poland|polen|czech republic|czechia|tschechien|hungary|ungarn|romania|rumänien',
    'bulgaria|bulgarien|greece|griechenland|croatia|kroatien|ukraine|denmark|dänemark',
    'sweden|schweden|norway|norwegen|finland|finnland|uk|u\\.k|united kingdom|great britain|england',
    'großbritannien|vereinigtes königreich|europe|europa|european union|europäischen? union|eu|eea|ewr',
    'canada|kanada|(?<!new )mexico|mexiko|brazil|brasilien|india|indien|china|japan|singapore|singapur',
    'australia|australien|new zealand|neuseeland|israel|turkey|türkei|south africa|südafrika',
  ].join('|') + ')(?![a-zà-ÿ])', 'i');

  // True only when the text is about this country and no other one. If that is not clear,
  // or the country code is unknown, the answer is not used.
  function namesCountry(signature, country) {
    const text = signature || '';
    const found = (COUNTRY_PATTERNS[country] || []).flatMap(re => Array.from(text.matchAll(re)));
    return found.length > 0
      && !OTHER_COUNTRY.test(text)
      && !found.some(m => EXCLUDED_BEFORE.test(text.slice(0, m.index)));
  }

  function matchFieldKey(signature, fieldPatterns) {
    const sig = normalizeLabel(signature);
    if (!sig) return null;
    let best = null, bestLen = 0;
    for (const key in fieldPatterns) {
      for (const syn of fieldPatterns[key]) {
        const n = normalizeLabel(syn);
        if (hasWords(sig, n) && n.length > bestLen) {
          best = key; bestLen = n.length;
        }
      }
    }
    return best;
  }

  // Inside a longer option these words say nothing: "Yes, with no restrictions".
  const ANSWER_WORDS = ['yes', 'no', 'true', 'false', 'ja', 'nein'];

  // 3: the option is the phrase. 2: it starts with it. 1: it has it as whole words. 0: no match.
  function matchRank(option, phrase) {
    if (!phrase) return 0;
    if (option === phrase) return 3;
    if (option.startsWith(phrase + ' ')) return 2;
    if (ANSWER_WORDS.includes(phrase) || !hasWords(option, phrase)) return 0;
    const before = (' ' + option + ' ').split(' ' + phrase + ' ')[0];
    return /(^| )(not|no|non|nicht|kein|keine)$/.test(before) ? 0 : 1;
  }

  // The option with the best rank, then with the longest phrase, then the first one.
  function matchPhrases(phrases, optionTexts) {
    let best = null, bestRank = 0, bestLen = 0;
    optionTexts.forEach((text, index) => {
      const option = normalizeLabel(text);
      phrases.map(normalizeLabel).forEach(phrase => {
        const rank = matchRank(option, phrase);
        if (rank > bestRank || (rank > 0 && rank === bestRank && phrase.length > bestLen)) {
          best = { index, text }; bestRank = rank; bestLen = phrase.length;
        }
      });
    });
    return best;
  }

  function matchOption(canonicalValue, optionTexts, synonymsForKey) {
    if (!canonicalValue || !synonymsForKey) return null;
    return matchPhrases(synonymsForKey[canonicalValue] || [], optionTexts);
  }

  function boolToOption(boolValue, optionTexts, boolSynonyms) {
    const key = boolValue ? 'true' : 'false';
    return matchOption(key, optionTexts, boolSynonyms);
  }

  window.__autofillMatch = { normalizeLabel, matchPhrases, namesCountry, matchFieldKey, matchOption, boolToOption };
})();
