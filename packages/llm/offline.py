"""Deterministic offline provider.

Holds reviewed Hindi template adaptations for the public-domain GAD-7 and PHQ-9 so the full pipeline can be
demonstrated and tested without network access or an API key. It does NOT invent translations for unknown
items: those raise ProviderUnsupported so a real LLM or a human expert must supply the adaptation.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from packages.llm.base import (AdaptationRequest, GeneratedCandidate, GenerationResult, LLMProvider,
                               ProviderUnsupported)
from packages.llm.prompts import ADAPTATION_SYSTEM, adaptation_user_prompt

C = GeneratedCandidate

TEMPLATES: List[Tuple[str, List[GeneratedCandidate]]] = [
    ("Feeling nervous, anxious, or on edge", [
        C("घबराहट, बेचैनी या मन अशांत महसूस होना", "Feeling nervousness, restlessness, or an unsettled mind",
          "Uses 'घबराहट' and 'बेचैनी', widely used Hindi expressions for anxious arousal [LEX_HI_ANXIETY]; avoids the "
          "literal 'किनारे पर' for 'on edge'.", ["'घबराहट' can imply palpitations; check it is not read as a physical symptom"],
          ["LEX_HI_ANXIETY", "INST_GAD7_2006"], 0.82),
        C("घबराया हुआ, चिंतित या तनाव में महसूस करना", "Feeling nervous, worried, or under tension",
          "Closer to the source structure; 'तनाव' is natural for students [LEX_HI_TENSION_REST].",
          ["'तनाव' overlaps with perceived stress"], ["LEX_HI_TENSION_REST"], 0.7),
        C("अंदर से बेचैन और हर समय टेंशन में रहना", "Feeling restless inside and being in tension all the time",
          "Uses the loan word 'टेंशन', a common North Indian idiom of distress [LIT_WEAVER_2017].",
          ["'हर समय' adds frequency that conflicts with the response scale", "'टेंशन' broadens the construct"],
          ["LIT_WEAVER_2017"], 0.55),
    ]),
    ("Not being able to stop or control worrying", [
        C("चिंता को रोक न पाना या उस पर काबू न रख पाना", "Not being able to stop worry or keep control over it",
          "'चिंता' is the standard term for worry; 'काबू' is everyday Hindi for control [LEX_HI_WORRY].", [],
          ["LEX_HI_WORRY"], 0.85),
        C("दिमाग में चिंताएँ लगातार चलती रहना, जिन्हें रोकना मुश्किल हो",
          "Worries continuously running in the mind, which are difficult to stop",
          "Captures rumination as described by students ('बहुत ज़्यादा सोचना') [LEX_HI_WORRY].",
          ["Shifts emphasis from control to persistence"], ["LEX_HI_WORRY"], 0.68),
    ]),
    ("Worrying too much about different things", [
        C("अलग-अलग बातों को लेकर बहुत ज़्यादा चिंता करना", "Worrying too much about different matters",
          "Direct equivalent preserving the pervasive, multi-domain nature of worry [LEX_HI_WORRY].", [],
          ["LEX_HI_WORRY", "INST_GAD7_2006"], 0.86),
        C("छोटी-बड़ी कई बातों के बारे में ज़रूरत से ज़्यादा सोचना", "Overthinking about many small and big things",
          "Uses the overthinking framing common among Indian students [LEX_HI_WORRY].",
          ["'सोचना' (thinking) is weaker than 'चिंता' (worry)"], ["LEX_HI_WORRY"], 0.66),
    ]),
    ("Trouble relaxing", [
        C("आराम न कर पाना या सुकून महसूस न होना", "Not being able to relax or not feeling at ease",
          "'आराम' and 'सुकून' are everyday terms for rest and ease [LEX_HI_TENSION_REST].", [],
          ["LEX_HI_TENSION_REST"], 0.83),
        C("रिलैक्स होने में परेशानी होना", "Having trouble relaxing",
          "The loan word 'रिलैक्स' is common in urban student Hindi.",
          ["Loan word may be less clear for rural respondents"], [], 0.65),
    ]),
    ("Being so restless that it is hard to sit still", [
        C("इतनी बेचैनी होना कि एक जगह टिक कर बैठना मुश्किल हो",
          "Being so restless that it is difficult to sit in one place",
          "'एक जगह टिक कर न बैठ पाना' is the idiomatic expression of psychomotor restlessness [LEX_HI_TENSION_REST].",
          [], ["LEX_HI_TENSION_REST"], 0.88),
        C("इतना बेचैन रहना कि चुपचाप बैठा न जा सके", "Being so restless that one cannot sit quietly",
          "Alternative phrasing with 'चुपचाप' (quietly).", ["'चुपचाप' may be read as 'silently'"],
          ["LEX_HI_TENSION_REST"], 0.6),
    ]),
    ("Becoming easily annoyed or irritable", [
        C("आसानी से चिढ़ जाना या चिड़चिड़ापन महसूस होना", "Getting annoyed easily or feeling irritable",
          "'चिड़चिड़ापन' captures irritability and low frustration tolerance [LEX_HI_IRRITABILITY_DREAD].", [],
          ["LEX_HI_IRRITABILITY_DREAD"], 0.87),
        C("छोटी-छोटी बातों पर जल्दी गुस्सा आना", "Getting angry quickly over small matters",
          "Common colloquial phrasing [LEX_HI_IRRITABILITY_DREAD].",
          ["Shifts from irritability toward anger"], ["LEX_HI_IRRITABILITY_DREAD"], 0.6),
    ]),
    ("Feeling afraid, as if something awful might happen", [
        C("ऐसा डर लगना जैसे कुछ बहुत बुरा होने वाला हो", "Feeling afraid as if something very bad is about to happen",
          "Preserves apprehensive dread in everyday Hindi [LEX_HI_IRRITABILITY_DREAD].", [],
          ["LEX_HI_IRRITABILITY_DREAD", "INST_GAD7_2006"], 0.86),
        C("किसी अनहोनी का डर लगा रहना", "A constant fear of some misfortune",
          "'अनहोनी' is an idiomatic term for an untoward event [LEX_HI_IRRITABILITY_DREAD].",
          ["'लगा रहना' implies persistence", "'अनहोनी' can have fatalistic connotations"],
          ["LEX_HI_IRRITABILITY_DREAD"], 0.64),
    ]),
    ("Little interest or pleasure in doing things", [
        C("काम करने में बहुत कम रुचि या खुशी महसूस होना", "Feeling very little interest or happiness in doing things",
          "Direct equivalent of anhedonia [LEX_HI_DEPRESSION].", [], ["LEX_HI_DEPRESSION", "INST_PHQ9_2001"], 0.84),
        C("किसी भी काम में मन न लगना या मज़ा न आना", "Not feeling engaged in any work or not enjoying it",
          "'मन न लगना' is the idiomatic expression of loss of interest [LEX_HI_DEPRESSION].",
          ["'मन न लगना' may also be read as poor concentration"], ["LEX_HI_DEPRESSION"], 0.7),
    ]),
    ("Feeling down, depressed, or hopeless", [
        C("उदास, मायूस या निराश महसूस करना", "Feeling sad, dejected, or hopeless",
          "Avoids the stigmatised word 'डिप्रेशन' [LIT_RAGURAM_1996] and uses common terms for low mood [LEX_HI_DEPRESSION].",
          [], ["LEX_HI_DEPRESSION", "LIT_RAGURAM_1996"], 0.84),
        C("मन भारी रहना, उदासी या नाउम्मीदी महसूस होना", "Heaviness of heart, feeling sadness or hopelessness",
          "'मन भारी होना' is a documented idiom of low mood [LEX_HI_DEPRESSION].",
          ["Three-part item increases length"], ["LEX_HI_DEPRESSION"], 0.7),
    ]),
    ("Trouble falling or staying asleep, or sleeping too much", [
        C("नींद आने या सोए रहने में परेशानी, या बहुत ज़्यादा सोना",
          "Trouble falling asleep or staying asleep, or sleeping too much",
          "Faithful rendering using everyday terms [LEX_HI_SOMATIC].", ["Compound item retained from the original"],
          ["LEX_HI_SOMATIC", "INST_PHQ9_2001"], 0.82),
    ]),
    ("Feeling tired or having little energy", [
        C("थकान महसूस होना या शरीर में ताकत कम लगना", "Feeling tired or feeling little strength in the body",
          "'थकान' and 'ताकत कम लगना' are natural expressions of fatigue [LEX_HI_SOMATIC].", [],
          ["LEX_HI_SOMATIC"], 0.82),
    ]),
    ("Poor appetite or overeating", [
        C("भूख कम लगना या ज़रूरत से ज़्यादा खाना", "Feeling less hungry or eating more than needed",
          "Everyday phrasing [LEX_HI_SOMATIC].", [], ["LEX_HI_SOMATIC"], 0.84),
    ]),
    ("Feeling bad about yourself or that you are a failure or have let yourself or your family down", [
        C("अपने बारे में बुरा महसूस करना, या यह लगना कि आप नाकाम हैं या आपने खुद को या अपने परिवार को निराश किया है",
          "Feeling bad about yourself, or feeling that you are a failure or have disappointed yourself or your family",
          "Faithful rendering; family reference is present in the original item.",
          ["Long item; may need cognitive interviewing"], ["INST_PHQ9_2001"], 0.75),
    ]),
    ("Trouble concentrating on things such as reading the newspaper or watching television", [
        C("चीज़ों पर ध्यान लगाने में परेशानी होना, जैसे पढ़ाई करते या टीवी/मोबाइल देखते समय",
          "Trouble concentrating on things, such as while studying or watching TV/mobile",
          "Replaces 'newspaper' with studying and mobile use, which are more relevant for university students.",
          ["Example change must be approved by experts"], ["INST_PHQ9_2001"], 0.72),
        C("चीज़ों पर ध्यान लगाने में परेशानी होना, जैसे अख़बार पढ़ते या टीवी देखते समय",
          "Trouble concentrating on things, such as while reading the newspaper or watching TV",
          "Literal rendering keeping the original examples.", [], ["INST_PHQ9_2001"], 0.7),
    ]),
    ("Thoughts that you would be better off dead or of hurting yourself in some way", [
        C("ऐसे विचार आना कि मर जाना बेहतर होगा, या किसी तरह खुद को नुकसान पहुँचाने के विचार",
          "Having thoughts that dying would be better, or thoughts of harming yourself in some way",
          "Direct, non-euphemistic wording is required so the item detects risk reliably [INST_PHQ9_2001].",
          ["Self-harm item: any administration requires a clinical safety protocol"], ["INST_PHQ9_2001"], 0.8),
    ]),
]

RESPONSE_OPTIONS_HI = {
    "not at all": "बिल्कुल नहीं", "several days": "कुछ दिन", "more than half the days": "आधे से ज़्यादा दिन",
    "nearly every day": "लगभग हर दिन", "never": "कभी नहीं", "almost never": "लगभग कभी नहीं",
    "sometimes": "कभी-कभी", "fairly often": "काफ़ी बार", "very often": "बहुत बार", "often": "अक्सर",
    "always": "हमेशा", "strongly disagree": "पूरी तरह असहमत", "disagree": "असहमत", "neutral": "तटस्थ",
    "agree": "सहमत", "strongly agree": "पूरी तरह सहमत", "yes": "हाँ", "no": "नहीं",
}


def _norm(text: str) -> set:
    return set(re.findall(r"[a-z]+", text.lower())) - {"or", "a", "the", "in", "of", "to", "that", "as", "if"}


class OfflineProvider(LLMProvider):
    name = "offline"
    model_version = "offline-template-v1"

    def _match(self, text: str) -> Optional[List[GeneratedCandidate]]:
        src = _norm(text)
        best, best_score = None, 0.0
        for key, cands in TEMPLATES:
            k = _norm(key)
            score = len(src & k) / max(1, len(src | k))
            if score > best_score:
                best, best_score = cands, score
        return best if best_score >= 0.6 else None

    def generate_candidates(self, req: AdaptationRequest, evidence: List[Dict[str, Any]]) -> GenerationResult:
        prompt = ADAPTATION_SYSTEM + "\n\n" + adaptation_user_prompt(req, evidence)
        if req.target_language.lower() != "hindi":
            raise ProviderUnsupported(
                f"The offline generator only supports Hindi. Set INDOPSYCHE_LLM_PROVIDER=ollama (free, local) to adapt "
                f"into {req.target_language}, or add an expert translation manually.")
        cands = self._match(req.source_text)
        if not cands:
            raise ProviderUnsupported(
                "The offline generator has no reviewed template for this item. Set INDOPSYCHE_LLM_PROVIDER=ollama "
                "(free, local) for AI generation, or add an expert translation manually.")
        available = {d["id"] for d in evidence}
        out = []
        for c in cands[: req.num_candidates]:
            out.append(GeneratedCandidate(c.adapted_text, c.back_translation, c.cultural_rationale, list(c.risks),
                                          [e for e in c.evidence_ids if e in available] or list(c.evidence_ids),
                                          c.confidence))
        return GenerationResult(out, prompt, self.model_version)

    def translate_options(self, options: List[str], target_language: str) -> List[str]:
        if target_language.lower() != "hindi":
            raise ProviderUnsupported("The offline generator only translates response options into Hindi.")
        result = []
        for opt in options:
            m = re.match(r"^\s*(.*?)\s*(\(\s*\d+\s*\))?\s*$", opt)
            label, score = (m.group(1), m.group(2) or "") if m else (opt, "")
            hi = RESPONSE_OPTIONS_HI.get(label.lower())
            result.append(f"{hi} {score}".strip() if hi else f"{opt} [needs translation]")
        return result
