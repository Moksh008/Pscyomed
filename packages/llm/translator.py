"""Free, local machine translation (no paid APIs).

Backends, tried in order when INDOPSYCHE_TRANSLATOR=auto:
  1. IndicTrans2 (AI4Bharat, MIT) — best quality, 22 Indian languages. Gated on Hugging Face: accept the terms at
     https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M (and -indic-en-) and run `hf auth login` once.
  2. Opus-MT (Helsinki-NLP, Apache-2.0) — ungated; Hindi and a few other pairs. Literal; used as Baseline A.
Machine translation is used for (a) the literal-MT baseline candidate (PRD §26 Baseline A), (b) INDEPENDENT
back-translation of every candidate, so the reward never trusts the generator's self-reported back-translation,
and (c) response-option translation when no LLM is configured.
"""
from __future__ import annotations

import logging
import threading
from functools import lru_cache
from typing import Dict, List, Optional

log = logging.getLogger(__name__)

# FLORES-200 codes used by IndicTrans2
FLORES: Dict[str, str] = {
    "english": "eng_Latn", "hindi": "hin_Deva", "marathi": "mar_Deva", "bengali": "ben_Beng", "tamil": "tam_Taml",
    "telugu": "tel_Telu", "gujarati": "guj_Gujr", "kannada": "kan_Knda", "malayalam": "mal_Mlym",
    "punjabi": "pan_Guru", "odia": "ory_Orya", "assamese": "asm_Beng", "urdu": "urd_Arab", "nepali": "npi_Deva",
    "sanskrit": "san_Deva", "konkani": "gom_Deva", "maithili": "mai_Deva", "sindhi": "snd_Arab",
    "kashmiri": "kas_Arab", "manipuri": "mni_Beng", "bodo": "brx_Deva", "dogri": "doi_Deva", "santali": "sat_Olck",
}
# Opus-MT pairs that exist as ungated Helsinki-NLP models
OPUS: Dict[tuple, str] = {
    ("english", "hindi"): "Helsinki-NLP/opus-mt-en-hi", ("hindi", "english"): "Helsinki-NLP/opus-mt-hi-en",
    ("english", "marathi"): "Helsinki-NLP/opus-mt-en-mr", ("marathi", "english"): "Helsinki-NLP/opus-mt-mr-en",
    ("english", "urdu"): "Helsinki-NLP/opus-mt-en-ur", ("urdu", "english"): "Helsinki-NLP/opus-mt-ur-en",
    ("bengali", "english"): "Helsinki-NLP/opus-mt-bn-en", ("malayalam", "english"): "Helsinki-NLP/opus-mt-ml-en",
}


class TranslationUnavailable(RuntimeError):
    pass


class Translator:
    name = "none"

    def supports(self, src: str, tgt: str) -> bool:
        return False

    def translate(self, texts: List[str], src: str, tgt: str) -> List[str]:
        raise TranslationUnavailable("No translator configured")


class _HFTranslator(Translator):
    """Shared lazy loader; models are loaded on first use and kept in memory."""

    def __init__(self):
        self._models: Dict[str, tuple] = {}
        self._failed: set = set()
        self._lock = threading.Lock()

    def _load(self, model_id: str, **kwargs):
        if model_id in self._failed:
            raise TranslationUnavailable(f"{model_id} unavailable")
        with self._lock:
            if model_id not in self._models:
                try:
                    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
                    tok = AutoTokenizer.from_pretrained(model_id, **kwargs)
                    model = AutoModelForSeq2SeqLM.from_pretrained(model_id, **kwargs)
                    model.eval()
                    self._models[model_id] = (tok, model)
                    log.info("Loaded translation model %s", model_id)
                except Exception as e:
                    self._failed.add(model_id)
                    log.warning("Translation model %s could not be loaded: %s", model_id, str(e)[:200])
                    raise TranslationUnavailable(f"{model_id}: {e}") from e
        return self._models[model_id]

    @staticmethod
    def _generate(tok, model, texts: List[str], max_new_tokens: int = 256, **gen) -> List[str]:
        import torch
        out: List[str] = []
        for i in range(0, len(texts), 8):
            batch = tok(texts[i:i + 8], return_tensors="pt", padding=True, truncation=True, max_length=256)
            with torch.inference_mode():
                ids = model.generate(**batch, max_new_tokens=max_new_tokens, num_beams=4, **gen)
            out.extend(t.strip() for t in tok.batch_decode(ids, skip_special_tokens=True))
        return out


class OpusMTTranslator(_HFTranslator):
    name = "opus-mt"

    def supports(self, src: str, tgt: str) -> bool:
        return (src.lower(), tgt.lower()) in OPUS and OPUS[(src.lower(), tgt.lower())] not in self._failed

    def translate(self, texts: List[str], src: str, tgt: str) -> List[str]:
        key = (src.lower(), tgt.lower())
        if key not in OPUS:
            raise TranslationUnavailable(f"Opus-MT has no {src}→{tgt} model")
        tok, model = self._load(OPUS[key])
        return self._generate(tok, model, texts)


class IndicTrans2Translator(_HFTranslator):
    name = "indictrans2"
    EN_INDIC = "ai4bharat/indictrans2-en-indic-dist-200M"
    INDIC_EN = "ai4bharat/indictrans2-indic-en-dist-200M"

    def supports(self, src: str, tgt: str) -> bool:
        s, t = src.lower(), tgt.lower()
        if s not in FLORES or t not in FLORES or (s == "english") == (t == "english"):
            return False
        return (self.EN_INDIC if s == "english" else self.INDIC_EN) not in self._failed

    def translate(self, texts: List[str], src: str, tgt: str) -> List[str]:
        if not self.supports(src, tgt):
            raise TranslationUnavailable(f"IndicTrans2 does not support {src}→{tgt}")
        model_id = self.EN_INDIC if src.lower() == "english" else self.INDIC_EN
        tok, model = self._load(model_id, trust_remote_code=True)
        s, t = FLORES[src.lower()], FLORES[tgt.lower()]
        try:  # official pre/post-processing if the toolkit is installed
            from IndicTransToolkit.processor import IndicProcessor
            ip = IndicProcessor(inference=True)
            batch = ip.preprocess_batch(texts, src_lang=s, tgt_lang=t)
            return ip.postprocess_batch(self._generate(tok, model, batch), lang=t)
        except ImportError:
            return self._generate(tok, model, [f"{s} {t} {x}" for x in texts])


class ChainTranslator(Translator):
    def __init__(self, backends: List[Translator]):
        self.backends = backends

    @property
    def name(self) -> str:  # type: ignore[override]
        return "+".join(b.name for b in self.backends) or "none"

    def supports(self, src: str, tgt: str) -> bool:
        return any(b.supports(src, tgt) for b in self.backends)

    def backend_for(self, src: str, tgt: str) -> Optional[Translator]:
        return next((b for b in self.backends if b.supports(src, tgt)), None)

    def translate(self, texts: List[str], src: str, tgt: str) -> List[str]:
        errors = []
        for b in self.backends:
            if not b.supports(src, tgt):
                continue
            try:
                return b.translate(texts, src, tgt)
            except TranslationUnavailable as e:
                errors.append(str(e))
        raise TranslationUnavailable("; ".join(errors) or f"No translator for {src}→{tgt}")


@lru_cache(maxsize=4)
def build_translator(kind: str) -> Translator:
    kind = (kind or "none").lower()
    if kind == "none":
        return Translator()
    if kind == "opus":
        return ChainTranslator([OpusMTTranslator()])
    if kind == "indictrans2":
        return ChainTranslator([IndicTrans2Translator()])
    if kind == "auto":
        return ChainTranslator([IndicTrans2Translator(), OpusMTTranslator()])
    raise ValueError(f"Unknown translator: {kind}")
