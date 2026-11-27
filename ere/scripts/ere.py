#!/usr/bin/env python3
"""
ERE — Editorial Refinement Engine
Helper script for quantitative text analysis.

Usage:
  ere.py analyze <file> [lang|auto]  — readability + structure metrics (JSON)
  ere.py detect <file>               — language probe (pt-BR | es | en)
  ere.py diff <original> <refined>   — diff between original and refined (JSON)
  ere.py score <metrics.json>        — compute quality score from metrics
  ere.py profile <name>              — dump editorial profile as JSON
"""

import sys
import json
import re
import math
from pathlib import Path
from difflib import unified_diff, SequenceMatcher

SKILL_DIR = Path(__file__).resolve().parent.parent
PROFILES_DIR = SKILL_DIR / "profiles"

# ── Language normalisation ─────────────────────────────────────

LANGUAGE_ALIASES = {
    "pt": "pt-BR", "pt-br": "pt-BR", "pt-pt": "pt-BR", "portuguese": "pt-BR",
    "português": "pt-BR", "portugues": "pt-BR",
    "en": "en", "en-us": "en", "en-gb": "en", "english": "en", "inglês": "en",
    "es": "es", "es-es": "es", "es-mx": "es", "es-ar": "es", "es-419": "es",
    "es-co": "es", "es-cl": "es", "es-pe": "es", "spanish": "es", "español": "es",
    "espanhol": "es", "castellano": "es", "latam": "es",
}


def normalize_language(language: str) -> str:
    """Map any language tag/alias to one of the three supported codes."""
    key = (language or "").strip().lower().replace("_", "-")
    if key in LANGUAGE_ALIASES:
        return LANGUAGE_ALIASES[key]
    if key.startswith("es"):
        return "es"
    if key.startswith("en"):
        return "en"
    return "pt-BR"


# ── Language detection ─────────────────────────────────────────

# Function words that are frequent in one language and rare/absent in the
# others. The overlap between Portuguese and Spanish is the hard part, so the
# lists keep only forms that actually discriminate.
_PT_MARKERS = {
    "não", "uma", "com", "dos", "das", "mais", "mas", "foi", "ao", "ele",
    "ela", "tem", "seu", "sua", "ou", "quando", "muito", "há", "nos", "já",
    "está", "eu", "também", "só", "pelo", "pela", "até", "isso", "depois",
    "sem", "mesmo", "aos", "ter", "seus", "quem", "nas", "me", "esse",
    "eles", "estão", "você", "vocês", "foram", "essa", "nem", "suas", "meu",
    "às", "minha", "têm", "numa", "pelos", "elas", "havia", "será", "nós",
    "tenho", "lhe", "deles", "essas", "esses", "pelas", "fosse", "dele",
    "pois", "então", "ainda", "todos", "outro", "outra", "onde", "assim",
    "bem", "isto", "aquele", "aquela", "num", "nunca", "sempre", "agora",
    "hoje", "trabalho", "empresa", "governo", "reunião", "relatório",
    # unaccented forms: people type fast, detection must not depend on the tilde
    "nao", "entao", "tambem", "voce", "voces", "relatorio", "reuniao",
    "informacao", "gestao", "configuracao", "versao", "operacao", "equipe",
    "diretoria", "conselho",
}

_ES_MARKERS = {
    "el", "la", "los", "las", "del", "una", "uno", "unos", "unas", "es",
    "son", "fue", "fueron", "está", "están", "hay", "muy", "más", "pero",
    "sus", "le", "les", "ya", "este", "esta", "estos", "estas", "eso",
    "esa", "esos", "esas", "cuando", "donde", "quien", "quienes", "todo",
    "todos", "otro", "otra", "otros", "otras", "también", "sin", "sobre",
    "entre", "hasta", "desde", "durante", "contra", "según", "ante", "tras",
    "mí", "ti", "nosotros", "usted", "ustedes", "así", "aunque", "sino",
    "debe", "puede", "tiene", "tienen", "hacer", "sido", "había", "han",
    "he", "has", "hemos", "nada", "algo", "alguien", "reunión", "informe",
    "empresa", "gobierno", "trabajo", "consejo", "propuesta", "junta",
}

_EN_MARKERS = {
    "the", "of", "and", "to", "in", "is", "that", "for", "it", "with", "as",
    "was", "on", "be", "at", "by", "this", "which", "from", "or", "have",
    "not", "are", "but", "they", "you", "we", "will", "can", "has", "had",
    "their", "there", "what", "when", "were", "been", "would", "should",
}

# Orthographic fingerprints: characters and endings that betray the language
# even when the function words are few (titles, lists, short paragraphs).
_PT_ORTHO = ("ã", "õ", "ç", "lh", "nh", "ão", "ões")
_ES_ORTHO = ("ñ", "¿", "¡", "ión", "iones", "más", "también", "usted")

# Verb endings are the cheapest way to separate the two Iberian languages:
# pt-BR marks 3rd person past with -ou/-aram, Spanish with -ó/-aron.
_PT_PATTERNS = ((r"\b\w{3,}ou\b", 1.0), (r"\b\w{3,}aram\b", 1.0),
                (r"\b\w{3,}ava\b", 0.5))
_ES_PATTERNS = ((r"\b\w{3,}ó\b", 1.5), (r"\b\w{3,}aron\b", 1.0))


def detect_language(text: str) -> dict:
    """Detect pt-BR / es / en from function words and orthography.

    Returns {'language': 'pt-BR'|'es'|'en'|None, 'confidence': float,
    'scores': {...}}. Never raises: an empty or ultra-short text simply comes
    back inconclusive (language=None).
    """
    words = _split_words(text)
    if not words:
        return {"language": None, "confidence": 0.0, "scores": {}}

    scores = {"pt-BR": 0, "es": 0, "en": 0}
    for w in words:
        if w in _PT_MARKERS:
            scores["pt-BR"] += 1
        if w in _ES_MARKERS:
            scores["es"] += 1
        if w in _EN_MARKERS:
            scores["en"] += 1

    lowered = text.lower()
    for token in _PT_ORTHO:
        scores["pt-BR"] += 1.5 * lowered.count(token)
    for token in _ES_ORTHO:
        scores["es"] += 1.5 * lowered.count(token)
    for pattern, weight in _PT_PATTERNS:
        scores["pt-BR"] += weight * len(re.findall(pattern, lowered))
    for pattern, weight in _ES_PATTERNS:
        scores["es"] += weight * len(re.findall(pattern, lowered))

    ranked = sorted(scores.values(), reverse=True)
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    confidence = round(scores[best] / total, 2) if total else 0.0

    # Inconclusive: too little evidence or two languages too close. The caller
    # then keeps the profile language instead of guessing.
    if ranked[0] < 1.5 or (ranked[0] - ranked[1]) < 1.0:
        return {"language": None, "confidence": confidence,
                "scores": {k: round(v, 1) for k, v in scores.items()}}
    return {"language": best, "confidence": confidence,
            "scores": {k: round(v, 1) for k, v in scores.items()}}


# ── Profile Loader ──────────────────────────────────────────────

def load_profile(name: str = "default") -> dict:
    """Load editorial profile from YAML (simple subset parser)."""
    profile_file = PROFILES_DIR / f"{name}.yaml"
    if not profile_file.exists():
        profile_file = PROFILES_DIR / "default.yaml"

    if not profile_file.exists():
        return _default_profile()

    # Simple YAML subset parser (no PyYAML dependency)
    profile = {}
    current_section = profile
    section_stack = []
    indent_level = 0

    for line in profile_file.read_text().splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue

        # Count leading spaces
        stripped = line.lstrip()
        current_indent = len(line) - len(stripped)

        if current_indent == 0 and stripped.endswith(":"):
            # Top-level key
            key = stripped[:-1].strip()
            current_section = {}
            profile[key] = current_section
        elif current_indent > 0 and stripped.endswith(":"):
            # Nested key
            key = stripped[:-1].strip()
            new_section = {}
            current_section[key] = new_section
            section_stack.append((indent_level, current_section))
            indent_level = current_indent
            current_section = new_section
        elif ":" in stripped:
            key, _, value = stripped.partition(":")
            key = key.strip()
            value = value.strip()

            # Strip inline comments from value
            if "#" in value:
                value = value.split("#")[0].strip()

            # Parse value types
            if value.lower() in ("true", "yes"):
                parsed = True
            elif value.lower() in ("false", "no"):
                parsed = False
            elif value.isdigit():
                parsed = int(value)
            elif value.replace(".", "").isdigit():
                parsed = float(value)
            else:
                parsed = value.strip('"\'')
            current_section[key] = parsed

    return profile.get(name, profile.get("default", profile))


def _default_profile() -> dict:
    return {
        "style": "journalistic",
        "tone": "neutral",
        "refinement_level": 60,
        "language": "pt-BR",
        "engines": {
            "style": True, "structure": True, "rhythm": True,
            "lexical": True, "connectors": True, "context": False, "intro": True
        },
        "fact_preservation": {
            "entity_lock": True, "quote_protect": True, "claim_extract": False
        }
    }


# ── Readability Metrics ─────────────────────────────────────────

def analyze_text(text: str, language: str = "pt-BR", fallback: str | None = None) -> dict:
    """Compute readability and structure metrics.

    `language` accepts a tag ('es-MX'), an alias ('espanhol') or 'auto'.
    With 'auto' the text is probed; if the probe is inconclusive the
    `fallback` language (usually the profile's) is used.
    """
    auto = (language or "").strip().lower() in ("", "auto", "detect")
    detection = detect_language(text)
    notes = []

    if auto:
        if detection.get("language"):
            language = detection["language"]
            source = "detected"
        else:
            language = fallback or "pt-BR"
            source = "profile"
            notes.append(
                f"Language probe inconclusive; measured as the profile language "
                f"({language}). If the text is not {language}, ask the operator "
                f"instead of assuming."
            )
    else:
        source = "explicit"

    language = normalize_language(language)

    if detection.get("language") and detection["language"] != language:
        notes.append(
            f"Probe suggests {detection['language']} "
            f"(confidence {detection['confidence']}); measured as {language} "
            f"because the language was forced. Confirm the target on doubt."
        )
    sentences = _split_sentences(text)
    words = _split_words(text)
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    if not sentences or not words:
        return {"error": "Empty text"}

    # Basic counts
    num_sentences = len(sentences)
    num_words = len(words)
    num_paragraphs = len(paragraphs)
    num_chars = len(text)

    # Sentence metrics
    sentence_lengths = [len(_split_words(s)) for s in sentences]
    avg_sentence_len = sum(sentence_lengths) / num_sentences
    max_sentence_len = max(sentence_lengths)

    # Paragraph metrics
    paragraph_lengths = [len(p) for p in paragraphs]
    avg_paragraph_len = sum(paragraph_lengths) / num_paragraphs if num_paragraphs else 0

    # Word metrics
    avg_word_len = sum(len(w) for w in words) / num_words

    # Syllable estimation (language-specific heuristic)
    if language == "es":
        syllables = sum(_count_syllables_es(w) for w in words)
    elif language == "en":
        syllables = sum(_count_syllables_en(w) for w in words)
    else:
        syllables = sum(_count_syllables_pt(w) for w in words)

    # Flesch Reading Ease (language-specific formula)
    if language == "es":
        flesch = _flesch_es(num_words, num_sentences, syllables)
    elif language == "en":
        flesch = _flesch_en(num_words, num_sentences, syllables)
    else:
        flesch = _flesch_pt(num_words, num_sentences, syllables)

    # Lexical diversity (type-token ratio)
    unique_words = len(set(w.lower() for w in words))
    ttr = unique_words / num_words if num_words else 0

    # Passive voice detection (heuristic)
    passive_count = _count_passive_voice(text, language)

    # Connector density
    connector_count = _count_connectors(words, language)
    if language == "es":
        connector_count += _count_connector_phrases(text)
    connector_density = connector_count / num_sentences if num_sentences else 0

    # Sentence length variance (rhythm indicator)
    variance = sum((l - avg_sentence_len) ** 2 for l in sentence_lengths) / num_sentences
    std_dev = math.sqrt(variance)

    return {
        "counts": {
            "characters": num_chars,
            "words": num_words,
            "sentences": num_sentences,
            "paragraphs": num_paragraphs,
            "unique_words": unique_words
        },
        "readability": {
            "flesch_score": round(flesch, 1),
            "flesch_level": _flesch_level(flesch, language),
            "avg_sentence_length": round(avg_sentence_len, 1),
            "max_sentence_length": max_sentence_len,
            "avg_word_length": round(avg_word_len, 1),
            "avg_paragraph_length": round(avg_paragraph_len, 0)
        },
        "diversity": {
            "ttr": round(ttr, 3),
            "connector_density": round(connector_density, 2)
        },
        "rhythm": {
            "sentence_std_dev": round(std_dev, 1),
            "passive_voice_count": passive_count
        },
        "language": language,
        "language_source": source,
        "language_detection": detection,
        "language_notes": notes
    }


def _split_sentences(text: str) -> list:
    """Split text into sentences, keeping common abbreviations intact."""
    protected = text
    originals = {}
    for i, abbr in enumerate(_ABBREVIATIONS):
        token = f"\u0001{i}\u0001"

        def _stash(match, _token=token):
            originals[_token] = match.group(0)
            return _token

        protected = re.sub(r"\b" + re.escape(abbr), _stash, protected, flags=re.IGNORECASE)

    # Naive split by punctuation followed by space+capital or newline
    raw = re.split(r'(?<=[.!?])\s+(?=[A-ZÀ-Ú¿¡])', protected)
    # Also split on explicit newlines between sentences
    result = []
    for segment in raw:
        sub = re.split(r'(?<=[.!?])\n+', segment)
        result.extend(s.strip() for s in sub if s.strip())

    def _restore(fragment: str) -> str:
        for token, original in originals.items():
            fragment = fragment.replace(token, original)
        return fragment

    return [_restore(s) for s in result] or [text.strip()]


# Abbreviations whose period must never end a sentence (pt-BR / es / en)
_ABBREVIATIONS = sorted({
    "sr.", "sra.", "srta.", "dr.", "dra.", "ud.", "uds.", "vd.",
    "etc.", "pág.", "págs.", "núm.", "art.", "arts.", "cap.", "vol.",
    "fig.", "p.ej.", "ej.", "a.c.", "d.c.", "ee.uu.", "ee. uu.",
    "s.a.", "ltda.", "mr.", "mrs.", "ms.", "vs.", "aprox.", "tel.",
    "av.", "avda.", "exmo.", "exma.", "ilmo.", "ilma.", "prof.", "profa.",
}, key=len, reverse=True)


def _split_words(text: str) -> list:
    """Split text into words."""
    return [w for w in re.findall(r'\b\w+\b', text.lower()) if len(w) > 0]


def _count_syllables_pt(word: str) -> int:
    """Simple Portuguese syllable counter (heuristic)."""
    word = word.lower()
    # Count vowel groups as syllables
    vowels = 'aeiouáéíóúâêôãõàèìòù'
    count = 0
    prev_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel
    return max(count, 1)


def _count_syllables_en(word: str) -> int:
    """Simple English syllable counter (heuristic)."""
    word = word.lower()
    vowels = 'aeiouy'
    count = 0
    prev_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel
    if word.endswith('e') and count > 1:
        count -= 1
    return max(count, 1)


def _flesch_pt(words: int, sentences: int, syllables: int) -> float:
    """Flesch Reading Ease for Portuguese (Martins et al. adaptation)."""
    if sentences == 0 or words == 0:
        return 0
    return 248.835 - (1.015 * (words / sentences)) - (84.6 * (syllables / words))


def _flesch_en(words: int, sentences: int, syllables: int) -> float:
    """Flesch Reading Ease for English."""
    if sentences == 0 or words == 0:
        return 0
    return 206.835 - (1.015 * (words / sentences)) - (84.6 * (syllables / words))


def _count_syllables_es(word: str) -> int:
    """Spanish syllable counter (heuristic: diphthongs, triphthongs, hiatus)."""
    word = word.lower()
    strong = set("aeoáéó")
    weak = set("iuüíú")
    vowels = strong | weak

    count = 0
    i, n = 0, len(word)
    while i < n:
        if word[i] not in vowels:
            i += 1
            continue

        # Collect the vowel run
        run = []
        while i < n and word[i] in vowels:
            run.append(word[i])
            i += 1

        # Split the run into syllables
        j = 0
        while j < len(run):
            # Triphthong: weak + strong + weak, no accented weak vowel
            if j + 2 < len(run):
                a, b, c = run[j], run[j + 1], run[j + 2]
                if a in weak and b in strong and c in weak and a not in "íú" and c not in "íú":
                    count += 1
                    j += 3
                    continue
            # Diphthong: strong + weak, or weak + weak, unaccented weak
            if j + 1 < len(run):
                a, b = run[j], run[j + 1]
                both_strong = a in strong and b in strong
                accented_weak = a in "íú" or b in "íú"
                if not both_strong and not accented_weak:
                    count += 1
                    j += 2
                    continue
            # Hiatus / single vowel
            count += 1
            j += 1

    return max(count, 1)


def _flesch_es(words: int, sentences: int, syllables: int) -> float:
    """Fernández-Huerta readability index (Spanish Flesch adaptation)."""
    if sentences == 0 or words == 0:
        return 0
    return 206.84 - (60 * syllables / words) - (1.02 * words / sentences)


def _flesch_level(score: float, language: str = "pt-BR") -> str:
    """Map Flesch score to readability level."""
    if language == "es":
        if score >= 90: return "Muy fácil"
        if score >= 80: return "Fácil"
        if score >= 70: return "Bastante fácil"
        if score >= 60: return "Normal"
        if score >= 50: return "Bastante difícil"
        if score >= 30: return "Difícil"
        return "Muy difícil"
    if language == "pt-BR":
        if score >= 75: return "Muito Fácil"
        if score >= 50: return "Fácil"
        if score >= 25: return "Difícil"
        return "Muito Difícil"
    else:
        if score >= 90: return "Very Easy"
        if score >= 80: return "Easy"
        if score >= 70: return "Fairly Easy"
        if score >= 60: return "Standard"
        if score >= 50: return "Fairly Difficult"
        if score >= 30: return "Difficult"
        return "Very Confusing"


def _count_passive_voice(text: str, language: str) -> int:
    """Heuristic passive voice detection."""
    if language == "es":
        aux = (r'(?:es|son|fue|fueron|era|eran|será|serán|sería|serían|sea|sean|'
               r'fuera|fueran|fuese|fuesen|ha\s+sido|han\s+sido|había\s+sido|'
               r'habían\s+sido|he\s+sido|hemos\s+sido|está|están|estaba|estaban)')
        part = (r'(?:\w{2,}(?:ado|ada|ados|adas|ido|ida|idos|idas)|hecho|hecha|hechos|hechas|'
                r'dicho|dicha|dichos|dichas|visto|vista|vistos|vistas|puesto|puesta|'
                r'puestos|puestas|escrito|escrita|escritos|escritas|abierto|abierta|'
                r'abiertos|abiertas|muerto|muerta|muertos|muertas|roto|rota|rotos|rotas|'
                r'vuelto|vuelta|vueltos|vueltas|resuelto|resuelta|resueltos|resueltas)')
        # Only adverbs may sit between auxiliary and participle: an article or a
        # noun there ("fue una pérdida", "es el resultado") is not a passive.
        gap = r'(?:(?:sido|ya|también|tambien|no|nunca|siempre|luego|después|despues)\s+)?'
        nouns = (r'(?!resultado\b|resultados\b|estado\b|estados\b|mercado\b|lado\b|'
                 r'grado\b|dado\b|dados\b|cuidado\b|partido\b|vestido\b|sentido\b|'
                 r'contenido\b|pérdida\b|pérdidas\b|salida\b|entrada\b|medida\b|'
                 r'medidas\b|subida\b|bajada\b|comida\b|bebida\b|período\b|periodo\b)')
        patterns = [
            rf'\b{aux}\s+{gap}{nouns}{part}\b',
            rf'\b{nouns}{part}\s+por\b',
        ]
    elif language == "pt-BR":
        patterns = [
            r'\b(é|são|foi|foram|era|eram|será|serão|está|estão|estava|estavam)\s+\w+(?:ad[oa]|id[oa])\b',
            r'\b\w+(?:ad[oa]|id[oa])\s+(?:por|pelo|pela|pelos|pelas)\b',
        ]
    else:
        patterns = [
            r'\b(?:is|are|was|were|been|being)\s+\w+ed\b',
            r'\b\w+ed\s+by\b',
        ]
    # Count each construction once: "fueron revisados por" would otherwise hit
    # both the auxiliary pattern and the agent pattern.
    spans = []
    for p in patterns:
        for m in re.finditer(p, text, re.IGNORECASE):
            if any(m.start() < end and start < m.end() for start, end in spans):
                continue
            spans.append((m.start(), m.end()))
    return len(spans)


def _count_connectors(words: list, language: str) -> int:
    """Count discourse connectors."""
    pt_connectors = {
        'portanto', 'contudo', 'entretanto', 'ademais', 'além', 'assim',
        'consequentemente', 'todavia', 'embora', 'enquanto', 'pois',
        'porém', 'assim', 'dessa', 'desse', 'nesse', 'nessa',
        'primeiramente', 'segundamente', 'finalmente', 'outrossim',
        'não', 'apenas', 'mas', 'também', 'ainda', 'já', 'assim',
        'logo', 'então', 'depois', 'antes', 'agora', 'sempre',
    }
    en_connectors = {
        'therefore', 'however', 'moreover', 'furthermore', 'nevertheless',
        'although', 'while', 'because', 'thus', 'hence', 'consequently',
        'additionally', 'first', 'second', 'finally', 'indeed',
    }
    es_connectors = {
        'además', 'asimismo', 'entonces', 'luego', 'aunque', 'porque', 'pues',
        'mientras', 'empero', 'incluso', 'también', 'tampoco', 'finalmente',
        'primero', 'después', 'antes', 'ahora', 'siempre', 'nunca', 'sino',
        'pero', 'cuando', 'consecuentemente', 'consiguientemente', 'encima',
    }
    by_language = {"pt-BR": pt_connectors, "es": es_connectors, "en": en_connectors}
    connectors = by_language.get(language, pt_connectors)
    return sum(1 for w in words if w.lower() in connectors)


# Multi-word Spanish connectors (counted on raw text, not on tokens)
_ES_CONNECTOR_PHRASES = (
    "sin embargo", "no obstante", "por lo tanto", "por consiguiente",
    "en consecuencia", "en cambio", "por el contrario", "a pesar de",
    "en efecto", "en definitiva", "en resumen", "en síntesis", "es decir",
    "o sea", "por ejemplo", "en primer lugar", "en segundo lugar",
    "por último", "al mismo tiempo", "así pues", "de ahí que", "ya que",
    "puesto que", "a fin de", "con el fin de", "si bien", "salvo que",
    "siempre que", "aunque", "mientras que", "en tanto que", "de modo que",
)


def _count_connector_phrases(text: str) -> int:
    """Count multi-word Spanish discourse markers."""
    lowered = text.lower()
    return sum(lowered.count(p) for p in _ES_CONNECTOR_PHRASES if " " in p)


# ── Diff Generator ──────────────────────────────────────────────

def generate_diff(original: str, refined: str, context_lines: int = 2) -> dict:
    """Generate structured diff between original and refined text."""
    orig_lines = original.splitlines(keepends=True)
    ref_lines = refined.splitlines(keepends=True)

    # Unified diff
    diff_lines = list(unified_diff(
        orig_lines, ref_lines,
        fromfile="original", tofile="refined",
        n=context_lines
    ))

    # Similarity ratio
    similarity = SequenceMatcher(None, original, refined).ratio()

    # Classify changes
    additions = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    deletions = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))
    change_count = max(additions, deletions)  # a pair of +/- counts as 1 change

    # Word count change
    orig_words = len(_split_words(original))
    ref_words = len(_split_words(refined))
    word_delta = ref_words - orig_words
    word_delta_pct = round((word_delta / orig_words * 100), 1) if orig_words else 0

    return {
        "similarity": round(similarity, 3),
        "changes": change_count,
        "word_count": {
            "original": orig_words,
            "refined": ref_words,
            "delta": word_delta,
            "delta_pct": word_delta_pct
        },
        "unified_diff": "".join(diff_lines) if diff_lines else "(no changes)"
    }


# ── Quality Score ───────────────────────────────────────────────

def compute_score(original_metrics: dict, refined_metrics: dict, diff: dict) -> dict:
    """
    Compute composite quality score.
    Formula: Q = 0.30*F + 0.20*N + 0.15*R + 0.20*S + 0.10*E + 0.05*V
    """
    # Factual Fidelity (F) — estimated from similarity + entity preservation
    similarity = diff.get("similarity", 0)
    factual_fidelity = min(100, max(0, similarity * 100 + 10))

    # Editorial Naturalness (N) — lower connector density = more natural
    r = refined_metrics
    connector_density = r.get("diversity", {}).get("connector_density", 0)
    naturalness = min(100, max(0, 100 - (connector_density * 30)))

    # Readability (R) — from Flesch score
    flesch = r.get("readability", {}).get("flesch_score", 0)
    readability = min(100, max(0, flesch))

    # Style Adherence (S) — estimated from sentence length variance
    std_dev = r.get("rhythm", {}).get("sentence_std_dev", 10)
    style = min(100, max(0, 100 - abs(std_dev - 8) * 5))

    # SEO Utility (E) — placeholder (expanded in Phase 2)
    seo = 85

    # Reviewability (V) — from diff change count
    changes = diff.get("changes", 0)
    reviewability = min(100, max(0, 100 - changes * 2))

    composite = (
        0.30 * factual_fidelity +
        0.20 * naturalness +
        0.15 * readability +
        0.20 * style +
        0.10 * seo +
        0.05 * reviewability
    )

    return {
        "composite": round(composite, 1),
        "subscores": {
            "factual_fidelity": round(factual_fidelity, 1),
            "editorial_naturalness": round(naturalness, 1),
            "readability": round(readability, 1),
            "style_adherence": round(style, 1),
            "seo_utility": round(seo, 1),
            "reviewability": round(reviewability, 1)
        },
        "formula": "0.30F + 0.20N + 0.15R + 0.20S + 0.10E + 0.05V"
    }


# ── CLI ─────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: ere.py <analyze|diff|score|profile> [args...]", file=sys.stderr)
        sys.exit(1)

    command = sys.argv[1]

    if command == "profile":
        name = sys.argv[2] if len(sys.argv) > 2 else "default"
        profile = load_profile(name)
        print(json.dumps(profile, indent=2, ensure_ascii=False))

    elif command == "analyze":
        if len(sys.argv) < 3:
            print("Usage: ere.py analyze <file> [language|auto]", file=sys.stderr)
            sys.exit(1)
        text = Path(sys.argv[2]).read_text()
        # Default: detect the language, falling back to the profile's
        lang = sys.argv[3] if len(sys.argv) > 3 else "auto"
        fallback = str(load_profile("default").get("language", "pt-BR"))
        metrics = analyze_text(text, lang, fallback=fallback)
        print(json.dumps(metrics, indent=2, ensure_ascii=False))

    elif command == "detect":
        if len(sys.argv) < 3:
            print("Usage: ere.py detect <file>", file=sys.stderr)
            sys.exit(1)
        text = Path(sys.argv[2]).read_text()
        print(json.dumps(detect_language(text), indent=2, ensure_ascii=False))

    elif command == "diff":
        if len(sys.argv) < 4:
            print("Usage: ere.py diff <orig_file> <refined_file>", file=sys.stderr)
            sys.exit(1)
        orig = Path(sys.argv[2]).read_text()
        ref = Path(sys.argv[3]).read_text()
        diff = generate_diff(orig, ref)
        print(json.dumps(diff, indent=2, ensure_ascii=False))

    elif command == "score":
        # Read original and refined metrics from stdin
        data = json.load(sys.stdin)
        orig_m = data.get("original_metrics", {})
        ref_m = data.get("refined_metrics", {})
        diff = data.get("diff", {})
        score = compute_score(orig_m, ref_m, diff)
        print(json.dumps(score, indent=2, ensure_ascii=False))

    else:
        print(f"Unknown command: {command}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
