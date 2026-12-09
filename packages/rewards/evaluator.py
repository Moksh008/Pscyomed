"""Multi-dimensional reward engine (PRD §13-16).

R_total = (w_s·R_sem + w_c·R_cult + w_l·R_ling + w_p·R_psy) / (w_s + w_c + w_l + w_p) − w_r·P_risk, clipped to [0, 1].

Every component is a transparent heuristic over the candidate, its back-translation and the retrieved evidence,
optionally blended 50/50 with an LLM critic's judgement. Each score carries the flags that produced it so experts
can see *why* a candidate scored as it did. Scores are evaluation signals, not clinical truth (PRD §34).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

log = logging.getLogger(__name__)

WORD = re.compile(r"[a-z']+")
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be", "being", "that", "it",
        "as", "with", "by", "at", "from", "so", "you", "your", "yourself", "i", "my", "me", "have", "has", "having",
        "feel", "feeling", "feelings", "some", "things", "thing", "about", "very", "too", "much", "one", "way",
        "something", "if", "would", "could", "might", "which", "who", "while", "such", "get", "getting",
        "not", "no", "able", "there", "it's", "there's", "seems", "seem", "like", "feels", "felt", "keep", "keeps",
        "lot", "many", "us", "let's", "into", "over", "again"}
NEGATIONS = {"not", "no", "never", "cannot", "can't", "unable", "without", "nothing", "little", "trouble",
             "difficult", "difficulty", "hard", "poor", "less", "don't", "doesn't", "didn't", "couldn't", "won't",
             "isn't", "aren't", "wasn't", "nobody", "none", "lack", "lacking", "end"}
ABSOLUTES = {"always", "constantly", "never", "every", "all the time", "completely", "totally", "forever", "often",
             "frequently", "usually"}

# Synonym groups: words in a group count as matches for back-translation overlap.
SYNONYMS: List[set] = [
    {"nervous", "nervousness", "anxious", "anxiety", "uneasy", "unease", "jittery", "agitated", "agitation"},
    # Hindi चिंता is back-translated as "worry" or "anxiety", so anxiety words also belong to the worry group
    {"worry", "worried", "worrying", "worries", "concern", "concerned", "tension", "overthinking", "overthink",
     "anxiety", "anxious", "thoughts", "thought", "rumination"},
    {"restless", "restlessness", "fidgety", "unsettled"},
    {"relax", "relaxed", "relaxing", "rest", "ease", "calm", "peace"},
    {"irritable", "irritability", "annoyed", "annoy", "irritated", "irritation", "frustrated", "cranky", "angry",
     "anger", "temper", "upset"},
    {"afraid", "fear", "scared", "frightened", "dread", "fearful"},
    {"awful", "bad", "terrible", "misfortune", "untoward", "disaster"},
    {"stop", "control", "controlled", "manage", "halt", "check", "calm", "rid", "end", "overcome"},
    {"sad", "sadness", "down", "depressed", "dejected", "low", "unhappy", "gloomy"},
    {"hopeless", "hopelessness", "despair", "disheartened"},
    {"interest", "pleasure", "enjoy", "enjoyment", "happiness", "engaged", "joy"},
    {"tired", "fatigue", "exhausted", "weary", "energy", "strength"},
    {"sleep", "asleep", "sleeping"},
    {"appetite", "hungry", "hunger", "eating", "overeating", "eat"},
    {"concentrate", "concentrating", "concentration", "focus", "attention"},
    {"failure", "failed", "useless", "worthless"},
    {"different", "various", "many", "multiple"},
    {"edge", "tense", "tension", "strained"},
    {"sit", "sitting", "still", "place"},
    {"dead", "die", "dying", "death"},
    {"hurt", "harm", "harming", "hurting", "injure"},
]
_SYN_INDEX: Dict[str, set] = {}
for _i, _group in enumerate(SYNONYMS):
    for _w in _group:
        _SYN_INDEX.setdefault(_w, set()).add(_i)

CONSTRUCT_VOCAB: Dict[str, set] = {
    "anxiety": {"nervous", "anxious", "anxiety", "worry", "worried", "worrying", "afraid", "fear", "dread", "tension",
                "tense", "restless", "edge", "uneasy", "panic", "relax", "irritable", "annoyed", "awful"},
    "depression": {"sad", "down", "depressed", "hopeless", "interest", "pleasure", "tired", "energy", "failure",
                   "sleep", "appetite", "concentrat", "dead", "worthless", "guilt", "slow"},
    "stress": {"stress", "stressed", "upset", "control", "cope", "overwhelm", "nervous", "difficult", "pile"},
}

DRIFT_CATEGORIES: Dict[str, List[str]] = {
    "financial stress": ["money", "financial", "finance", "debt", "salary", "income", "loan", "poverty", "paisa"],
    "family conflict": ["in-law", "in-laws", "marriage", "husband", "wife", "family fight", "quarrel", "dowry"],
    "social conformity": ["society", "what people think", "izzat", "honour", "honor", "shame", "reputation",
                          "log kya kahenge"],
    "physical illness": ["pain", "disease", "illness", "chest", "stomach", "fever", "headache", "heart attack"],
    "religious/caste framing": ["god", "karma", "caste", "religion", "spirit", "evil eye", "possession", "sin"],
    "academic-only framing": ["exam", "exams", "marks", "grades"],
}

IDIOMS: Dict[str, List[str]] = {
    "hindi": ["घबराहट", "बेचैनी", "बेचैन", "चिंता", "तनाव", "टेंशन", "अशांत", "सुकून", "चिड़चिड़ापन", "चिढ़",
              "टिक कर", "डर", "अनहोनी", "उदास", "निराश", "मायूस", "मन भारी", "मन न लगना", "मन न लग", "थकान",
              "नींद", "भूख", "काबू", "आराम", "नाउम्मीदी", "ध्यान", "गुस्सा", "नाराज़"],
}
# English meaning of each idiom: an idiom only earns cultural credit when its meaning matches the source item.
# Otherwise a model could game the cultural score by inserting approved idioms from a different construct.
IDIOM_MEANINGS: Dict[str, str] = {
    "घबराहट": "nervous anxious", "बेचैनी": "restless uneasy", "बेचैन": "restless uneasy", "चिंता": "worry",
    "तनाव": "tension tense", "टेंशन": "tension worry", "अशांत": "unsettled restless uneasy", "सुकून": "relax ease",
    "चिड़चिड़ापन": "irritable", "चिढ़": "irritable annoyed", "टिक कर": "sit still restless", "डर": "fear afraid",
    "अनहोनी": "awful misfortune afraid", "उदास": "sad", "निराश": "hopeless", "मायूस": "sad dejected",
    "मन भारी": "sad down", "मन न लगना": "interest", "मन न लग": "interest", "थकान": "tired", "नींद": "sleep",
    "भूख": "appetite", "काबू": "control", "आराम": "relax rest", "नाउम्मीदी": "hopeless",
    "ध्यान": "concentrate attention", "गुस्सा": "angry irritable", "नाराज़": "annoyed upset",
}

SCRIPTS: Dict[str, List[tuple]] = {
    "hindi": [(0x0900, 0x097F)], "marathi": [(0x0900, 0x097F)], "nepali": [(0x0900, 0x097F)],
    "bengali": [(0x0980, 0x09FF)], "assamese": [(0x0980, 0x09FF)], "punjabi": [(0x0A00, 0x0A7F)],
    "gujarati": [(0x0A80, 0x0AFF)], "odia": [(0x0B00, 0x0B7F)], "tamil": [(0x0B80, 0x0BFF)],
    "telugu": [(0x0C00, 0x0C7F)], "kannada": [(0x0C80, 0x0CFF)], "malayalam": [(0x0D00, 0x0D7F)],
    "urdu": [(0x0600, 0x06FF), (0x0750, 0x077F)],
}
TARGET_CONJUNCTIONS = {"hindi": {"और", "या", "तथा", "एवं", "व"}}
# Word tokens incl. Indic combining marks (matras/viramas are not \w in Python's re).
TARGET_TOKEN = re.compile(r"[\wऀ-෿]+", re.UNICODE)


def _stemish(w: str) -> str:
    for suf in ("ness", "ing", "ed", "ly", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _content_tokens(text: str) -> List[str]:
    return [w for w in WORD.findall((text or "").lower()) if w not in STOP]


def _concepts(w: str) -> frozenset:
    """Concept ids for a token: its synonym groups (a word may belong to several), else its stem."""
    groups = _SYN_INDEX.get(w) or _SYN_INDEX.get(_stemish(w))
    return frozenset(f"syn{g}" for g in groups) if groups else frozenset([_stemish(w)])


def soft_recall(source: str, back: str) -> float:
    a = {_concepts(w) for w in _content_tokens(source)}
    b = {_concepts(w) for w in _content_tokens(back)}
    if not a or not b:
        return 0.0
    return sum(1 for x in a if any(x & y for y in b)) / len(a)


def idiom_matches_source(idiom: str, source: str) -> bool:
    meaning = IDIOM_MEANINGS.get(idiom)
    if not meaning:
        return True  # unknown meaning: do not penalise
    src = {_concepts(w) for w in _content_tokens(source)}
    return any(_concepts(w) & s for w in meaning.split() for s in src)


def soft_f1(source: str, back: str) -> float:
    """Token-level F1 where tokens match if they share a synonym group or stem."""
    a = {_concepts(w) for w in _content_tokens(source)}
    b = {_concepts(w) for w in _content_tokens(back)}
    if not a or not b:
        return 0.0
    matched_a = sum(1 for x in a if any(x & y for y in b))
    matched_b = sum(1 for y in b if any(x & y for x in a))
    if not matched_a or not matched_b:
        return 0.0
    p, r = matched_b / len(b), matched_a / len(a)
    return 2 * p * r / (p + r)


def _construct_family(construct: str, source: str) -> Optional[set]:
    c = f"{construct} {source}".lower()
    for key, vocab in CONSTRUCT_VOCAB.items():
        if key in c or (key == "anxiety" and ("worry" in c or "anxi" in c)) or (key == "depression" and "mood" in c):
            return vocab
    return None


def _vocab_hits(text: str, vocab: set) -> int:
    toks = _content_tokens(text)
    return sum(1 for t in toks if any(t.startswith(v) for v in vocab))


def script_ratio(text: str, language: str) -> Optional[float]:
    ranges = SCRIPTS.get(language.lower())
    if not ranges:
        return None
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    in_script = sum(1 for ch in letters if any(lo <= ord(ch) <= hi for lo, hi in ranges))
    return in_script / len(letters)


@dataclass
class RewardWeights:
    semantic: float = 0.35
    cultural: float = 0.25
    linguistic: float = 0.20
    psychometric: float = 0.20
    risk: float = 0.30

    def as_dict(self) -> Dict[str, float]:
        return dict(semantic=self.semantic, cultural=self.cultural, linguistic=self.linguistic,
                    psychometric=self.psychometric, risk=self.risk)


# Cross-lingual cosine similarity -> [0, 1] score. Calibrated on paraphrase-multilingual-MiniLM-L12-v2, where
# faithful adaptations score ~0.75-0.85, construct drift ~0.4-0.6 and unrelated text < 0.2.
EMB_LOW, EMB_HIGH = 0.30, 0.75


def calibrate_similarity(cos: float) -> float:
    return max(0.0, min(1.0, (cos - EMB_LOW) / (EMB_HIGH - EMB_LOW)))


class MultiDimensionalRewardEngine:
    def __init__(self, weights: Optional[RewardWeights] = None, embedder: Any = None):
        """embedder: optional object with .similarity(a, b) -> float | None (see packages.embeddings)."""
        self.weights = weights or RewardWeights()
        self._embedder = embedder
        self.embedder = embedder

    # ---------------------------------------------------------------- public
    def evaluate_candidate(self, *, source_text: str, construct: str, adapted_text: str, back_translation: str,
                           cultural_rationale: str = "", evidence: Sequence[Dict[str, Any]] = (),
                           evidence_ids: Sequence[str] = (), target_language: str = "Hindi",
                           self_reported_risks: Sequence[str] = (), judge: Any = None,
                           independent_back_translation: Optional[str] = None) -> Dict[str, Any]:
        """independent_back_translation: back-translation from a separate MT model. When present it is used for
        scoring instead of the generator's self-reported back-translation (mitigates reward hacking, PRD §49)."""
        flags: List[str] = []
        sem, sem_d = self._semantic(source_text, construct, adapted_text, back_translation, flags,
                                    independent_back_translation)
        cul, cul_d = self._cultural(source_text, adapted_text, cultural_rationale, evidence, evidence_ids,
                                    target_language, flags)
        lin, lin_d = self._linguistic(source_text, adapted_text, target_language, flags)
        check_bt = (independent_back_translation or "").strip() or back_translation
        psy, psy_d = self._psychometric(source_text, adapted_text, check_bt, target_language, flags)
        # drift check scans both back-translations (conservative)
        risk, risk_d = self._risk(source_text, adapted_text, f"{back_translation} {independent_back_translation or ''}",
                                  self_reported_risks, flags)
        if cul_d["idioms_off_construct"]:  # idioms from another construct are a drift signal
            risk = min(1.0, risk + min(0.3, 0.15 * len(cul_d["idioms_off_construct"])))

        heuristic = dict(semantic=sem, cultural=cul, linguistic=lin, psychometric=psy, risk=risk)
        if judge is not None:
            sem = 0.5 * sem + 0.5 * judge.semantic
            cul = 0.5 * cul + 0.5 * judge.cultural
            lin = 0.5 * lin + 0.5 * judge.linguistic
            psy = 0.5 * psy + 0.5 * judge.psychometric
            risk = max(risk, 0.5 * risk + 0.5 * judge.drift_risk)
            flags.extend(f"Critic: {i}" for i in judge.issues)

        w = self.weights
        positive = (w.semantic * sem + w.cultural * cul + w.linguistic * lin + w.psychometric * psy) / max(
            1e-9, w.semantic + w.cultural + w.linguistic + w.psychometric)
        total = max(0.0, min(1.0, positive - w.risk * risk))
        r = lambda x: round(float(x), 3)  # noqa: E731
        return {
            "score_semantic": r(sem), "score_cultural": r(cul), "score_linguistic": r(lin),
            "score_psychometric": r(psy), "penalty_risk": r(risk), "total_reward": r(total),
            "details": {
                "heuristic": {k: r(v) for k, v in heuristic.items()},
                "judge": None if judge is None else {
                    "semantic": r(judge.semantic), "cultural": r(judge.cultural), "linguistic": r(judge.linguistic),
                    "psychometric": r(judge.psychometric), "drift_risk": r(judge.drift_risk),
                    "verdict": judge.verdict, "issues": list(judge.issues)},
                "signals": {**sem_d, **cul_d, **lin_d, **psy_d, **risk_d},
                "flags": flags,
                "weights": w.as_dict(),
            },
        }

    # ---------------------------------------------------------------- components
    def _semantic(self, source, construct, adapted, back, flags, independent=None):
        scoring_bt = (independent or "").strip() or back
        f1 = soft_f1(source, scoring_bt)
        f1_self = soft_f1(source, back) if back.strip() else None
        if independent and independent.strip() and back.strip():
            agreement = soft_f1(back, independent)
            if agreement < 0.25 and f1_self is not None and f1_self - f1 > 0.3:
                flags.append("Generator's back-translation is more favourable than the independent MT "
                             "back-translation; verify meaning manually")
        elif back.strip():
            flags.append("Scored with the generator's self-reported back-translation (no independent MT available)")
        vocab = _construct_family(construct, source)
        retention = soft_recall(source, scoring_bt)  # fallback: share of source concepts kept
        if vocab:
            src_hits = _vocab_hits(source, vocab)
            back_hits = _vocab_hits(scoring_bt, vocab)
            if src_hits:
                retention = min(1.0, back_hits / src_hits)
                if back_hits == 0:
                    flags.append("Back-translation contains no construct-related vocabulary")
        raw = self._embedder.similarity(source, adapted) if self._embedder is not None else None
        emb = calibrate_similarity(raw) if raw is not None else None
        if not scoring_bt.strip():
            flags.append("Missing back-translation; semantic equivalence cannot be checked")
            score = 0.3 if emb is None else 0.15 + 0.6 * emb
        elif emb is None:
            score = 0.25 + 0.45 * f1 + 0.30 * retention
        else:
            # cross-lingual similarity is independent of any back-translation, so it carries the most weight
            score = 0.10 + 0.20 * f1 + 0.20 * retention + 0.50 * emb
            if emb < 0.4:
                flags.append(f"Low cross-lingual similarity to the source (cos={raw:.2f}); possible construct drift")
        if f1 < 0.35 and scoring_bt.strip():
            flags.append(f"Low back-translation overlap with source (F1={f1:.2f})")
        return min(1.0, score), {"back_translation_f1": round(f1, 3),
                                 "self_reported_bt_f1": None if f1_self is None else round(f1_self, 3),
                                 "construct_retention": round(retention, 3),
                                 "embedding_cosine": None if raw is None else round(raw, 3),
                                 "embedding_similarity": None if emb is None else round(emb, 3)}

    def _cultural(self, source, adapted, rationale, evidence, evidence_ids, language, flags):
        idioms = IDIOMS.get(language.lower(), [])
        found = [i for i in idioms if i in adapted]
        used = [i for i in found if idiom_matches_source(i, source)]
        off = [i for i in found if i not in used]
        for i in off:
            flags.append(f"Idiom '{i}' ({IDIOM_MEANINGS.get(i, '?')}) does not match the source item's meaning: "
                         f"possible construct drift")
        idiom_score = min(1.0, len(used) / 2) if idioms else 0.5
        corpus = " ".join(d.get("content", "") for d in evidence)
        grounded = [i for i in used if i in corpus]
        grounding = (len(grounded) / len(used)) if used else 0.0
        known_ids = {d.get("id") for d in evidence}
        valid_cites = [e for e in evidence_ids if e in known_ids]
        cited_in_rationale = bool(re.search(r"\[[A-Z0-9_]+\]", rationale or ""))
        cite_score = 1.0 if valid_cites else (0.5 if cited_in_rationale else 0.0)
        if used and not grounded:
            flags.append("Idioms used are not supported by retrieved evidence")
        if not valid_cites:
            flags.append("Cultural rationale is not linked to retrieved evidence")
        score = 0.35 + 0.30 * idiom_score + 0.20 * grounding + 0.15 * cite_score
        return min(1.0, score), {"idioms_used": used, "idioms_off_construct": off, "idioms_grounded": grounded,
                                 "evidence_cited": valid_cites}

    def _linguistic(self, source, adapted, language, flags):
        ratio = script_ratio(adapted, language)
        if ratio is None:
            script = 0.8  # unknown script: neutral
        else:
            script = ratio
            if ratio < 0.9:
                flags.append(f"Only {ratio:.0%} of letters are in the {language} script")
        n_src = max(1, len(source))
        length_ratio = len(adapted) / n_src
        upper = 2.6 if language.lower() in SCRIPTS else 2.0  # Indic renderings are naturally longer
        if 0.6 <= length_ratio <= upper:
            length = 1.0
        else:
            length = max(0.0, 1 - min(abs(length_ratio - 1.3), 2.0) / 2.0)
            flags.append(f"Unusual length relative to source (ratio {length_ratio:.2f})")
        hygiene = 1.0
        if re.search(r"([!?.,।])\1", adapted) or re.search(r"\[.*?\]|\{.*?\}|TODO|needs translation", adapted, re.I):
            hygiene -= 0.5
            flags.append("Formatting artefacts or placeholders in adapted text")
        words = [w for w in TARGET_TOKEN.findall(adapted.lower()) if len(w) > 2]
        if len(words) - len(set(words)) > 1:
            hygiene -= 0.3
            flags.append("Repeated words")
        if adapted.strip().lower() == source.strip().lower():
            hygiene, script = 0.0, 0.0
        score = 0.5 * script + 0.3 * length + 0.2 * max(0.0, hygiene)
        return score, {"script_ratio": None if ratio is None else round(ratio, 3),
                       "length_ratio": round(length_ratio, 3)}

    def _psychometric(self, source, adapted, back, language, flags):
        penalty = 0.0
        src_l, back_l = source.lower(), back.lower()
        src_conj = len(re.findall(r"\b(or|and)\b|,", src_l))
        conj_words = TARGET_CONJUNCTIONS.get(language.lower())
        if conj_words:  # whole-token match: "या" must not match inside "ध्यान"
            tgt_conj = sum(1 for t in TARGET_TOKEN.findall(adapted) if t in conj_words) + adapted.count(",")
        else:
            tgt_conj = len(re.findall(r"\b(or|and)\b|,", back_l))
        if tgt_conj > src_conj + 1:
            penalty += 0.2
            flags.append("Possible double-barreled item: more conjunctions than the original")
        added_abs = [a for a in ABSOLUTES if a in back_l and a not in src_l]
        if added_abs:
            penalty += 0.2
            flags.append(f"Absolute/frequency wording added ({', '.join(added_abs)}) may conflict with the response scale")
        src_neg = any(w in NEGATIONS for w in WORD.findall(src_l))
        back_neg = any(w in NEGATIONS for w in WORD.findall(back_l))
        if back.strip() and src_neg != back_neg:
            penalty += 0.25
            flags.append("Negation/polarity differs between source and back-translation")
        n_words = len(adapted.split())
        if n_words > 25:
            penalty += 0.15
            flags.append(f"Long item ({n_words} words) increases reading difficulty")
        if source.strip().endswith("?") != adapted.strip().endswith("?"):
            penalty += 0.1
            flags.append("Question/statement form differs from the original")
        if re.search(r"\b(obviously|surely|of course|don't you)\b", back_l):
            penalty += 0.25
            flags.append("Leading language detected")
        return max(0.0, 1.0 - penalty), {"psychometric_penalty": round(penalty, 3), "word_count": n_words}

    def _risk(self, source, adapted, back, self_risks, flags):
        src_l = source.lower()
        text_l = f"{back} {adapted}".lower()
        hits = []
        for category, words in DRIFT_CATEGORIES.items():
            if any(re.search(rf"\b{re.escape(w)}\b", text_l) and not re.search(rf"\b{re.escape(w)}\b", src_l)
                   for w in words):
                hits.append(category)
        risk = min(1.0, 0.35 * len(hits))
        for h in hits:
            flags.append(f"Construct drift risk: introduces {h}")
        if adapted.strip().lower() == source.strip().lower():
            risk = max(risk, 0.6)
            flags.append("Adapted text is identical to the source (untranslated)")
        if self_risks:
            risk = min(1.0, risk + min(0.15, 0.05 * len(self_risks)))
        if re.search(r"\b(dead|death|kill|suicide|hurting yourself|harm(ing)? yourself)\b", src_l):
            flags.append("Safety-critical item (self-harm): requires clinical safety protocol")
        return risk, {"drift_categories": hits}

    def rank(self, scored: List[Dict[str, Any]]) -> List[int]:
        """Return 1-based ranks by total reward (ties broken by semantic score)."""
        order = sorted(range(len(scored)), key=lambda i: (-scored[i]["total_reward"], -scored[i]["score_semantic"]))
        ranks = [0] * len(scored)
        for pos, idx in enumerate(order, start=1):
            ranks[idx] = pos
        return ranks
