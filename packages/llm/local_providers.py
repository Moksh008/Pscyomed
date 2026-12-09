"""Free local LLM providers: Ollama (recommended) and Hugging Face transformers (for fine-tuned LoRA models).

No paid API is used. Any open-weight model with reasonable Indic-language ability works, e.g. gemma3:4b,
qwen3:8b, llama3.1:8b via Ollama, or a LoRA adapter trained with training/ on top of a HF base model.
"""
from __future__ import annotations

import json
import logging
import threading
from typing import Any, Dict, List, Optional

from packages.llm.base import (AdaptationRequest, CriticJudgement, GeneratedCandidate, GenerationResult,
                               LLMProvider, ProviderError)
from packages.llm.prompts import ADAPTATION_SYSTEM, CRITIC_SYSTEM, adaptation_user_prompt, critic_user_prompt
from packages.llm.structured import (CANDIDATES_LITE_SCHEMA, CANDIDATES_SCHEMA, CRITIC_SCHEMA, JSON_INSTRUCTION,
                                     OPTIONS_SCHEMA, extract_json, parse_candidates, parse_judgements,
                                     regex_candidates)

log = logging.getLogger(__name__)
OPTIONS_SYSTEM = "You translate psychometric response scales faithfully and naturally."


def _options_prompt(options: List[str], target_language: str) -> str:
    return (f"Translate these questionnaire response options into {target_language} (native script). Preserve "
            f"their order, ordinal meaning and any number in parentheses. Return exactly {len(options)} options.\n"
            + "\n".join(f"- {o}" for o in options))


class _ChatProvider(LLMProvider):
    """Agents implemented on top of a `chat(system, user, schema) -> dict` primitive."""

    critic_enabled = True

    def chat_text(self, system: str, user: str, schema: Dict[str, Any], temperature: float) -> str:
        raise NotImplementedError

    def chat(self, system: str, user: str, schema: Dict[str, Any], temperature: float) -> Dict[str, Any]:
        return extract_json(self.chat_text(system, user, schema, temperature))

    # (schema, temperature) per attempt: full schema, a warmer retry, then a minimal schema
    ATTEMPTS = ((CANDIDATES_SCHEMA, 0.5), (CANDIDATES_SCHEMA, 0.7), (CANDIDATES_LITE_SCHEMA, 0.3))

    def generate_candidates(self, req: AdaptationRequest, evidence: List[Dict[str, Any]]) -> GenerationResult:
        user = adaptation_user_prompt(req, evidence)
        last_err: Optional[Exception] = None
        for attempt, (schema, temperature) in enumerate(self.ATTEMPTS, start=1):
            try:
                text = self.chat_text(ADAPTATION_SYSTEM, user, schema, temperature)
                try:
                    data = extract_json(text)
                except ProviderError:
                    data = regex_candidates(text)
                    if data is None:
                        raise
                    log.warning("Recovered %d candidate(s) by field extraction", len(data["candidates"]))
                cands = parse_candidates(data, req, evidence)
                return GenerationResult(cands, ADAPTATION_SYSTEM + "\n\n" + user, self.model_version, raw=data)
            except ProviderError as e:
                last_err = e
                log.warning("Generation attempt %d/%d failed: %s", attempt, len(self.ATTEMPTS), e)
        raise ProviderError(f"Local model failed to produce candidates: {last_err}")

    def critique(self, req: AdaptationRequest, candidates: List[GeneratedCandidate],
                 evidence: List[Dict[str, Any]]) -> Optional[List[CriticJudgement]]:
        if not self.critic_enabled:
            return None
        try:
            data = self.chat(CRITIC_SYSTEM, critic_user_prompt(req, candidates, evidence), CRITIC_SCHEMA, 0.1)
            return parse_judgements(data, len(candidates))
        except ProviderError as e:
            log.warning("Critic agent failed; using heuristic scores only: %s", e)
            return None

    def translate_options(self, options: List[str], target_language: str) -> List[str]:
        data = self.chat(OPTIONS_SYSTEM, _options_prompt(options, target_language), OPTIONS_SCHEMA, 0.1)
        result = [str(o).strip() for o in data.get("options") or []]
        if len(result) != len(options) or not all(result):
            raise ProviderError("Model returned the wrong number of response options")
        return result


class OllamaProvider(_ChatProvider):
    name = "ollama"

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "gemma3:4b", timeout: float = 300.0,
                 critic_enabled: bool = True, client: Any = None, num_ctx: int = 4096, max_tokens: int = 1500):
        import httpx
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.model_version = f"ollama:{model}"
        self.critic_enabled = critic_enabled
        self.num_ctx = num_ctx  # 4096 fits prompts here and leaves VRAM headroom on 6 GB GPUs
        self.max_tokens = max_tokens
        self.client = client or httpx.Client(timeout=timeout)

    def chat_text(self, system: str, user: str, schema: Dict[str, Any], temperature: float) -> str:
        import httpx
        payload = {
            "model": self.model, "stream": False, "format": schema, "think": False,
            # num_predict caps runaway generations (small models sometimes loop on whitespace in JSON mode)
            "options": {"temperature": temperature, "num_ctx": self.num_ctx, "num_predict": self.max_tokens,
                        "repeat_penalty": 1.15},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            r = self.client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.HTTPError as e:
            raise ProviderError(f"Cannot reach Ollama at {self.base_url} ({type(e).__name__}). Is `ollama serve` "
                                f"running?") from e
        if r.status_code == 404:
            raise ProviderError(f"Ollama model '{self.model}' not found; run `ollama pull {self.model}`")
        if r.status_code >= 400:
            raise ProviderError(f"Ollama error {r.status_code}: {r.text[:300]}")
        return (r.json().get("message") or {}).get("content", "")

    def health(self) -> Dict[str, Any]:
        try:
            # short timeout: a dropped connection must not stall health checks or the auto-provider for minutes
            tags = self.client.get(f"{self.base_url}/api/tags", timeout=3.0).json().get("models", [])
            names = {m.get("name") for m in tags} | {m.get("model") for m in tags}
            available = self.model in names or f"{self.model}:latest" in names
            return {"reachable": True, "model_available": available}
        except Exception as e:  # noqa: BLE001
            return {"reachable": False, "error": type(e).__name__}


class TransformersProvider(_ChatProvider):
    """Runs a Hugging Face causal LM locally, optionally with a PEFT/LoRA adapter from training/."""
    name = "transformers"

    def __init__(self, model_id: str = "Qwen/Qwen2.5-1.5B-Instruct", adapter_path: Optional[str] = None,
                 max_new_tokens: int = 1024, critic_enabled: bool = False):
        self.model_id = model_id
        self.adapter_path = adapter_path
        self.max_new_tokens = max_new_tokens
        self.critic_enabled = critic_enabled
        self.model_version = f"hf:{model_id}" + (f"+lora:{adapter_path}" if adapter_path else "")
        self._model = None
        self._tok = None
        self._lock = threading.Lock()

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    import torch
                    from transformers import AutoModelForCausalLM, AutoTokenizer
                    tok = AutoTokenizer.from_pretrained(self.model_id)
                    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
                    model = AutoModelForCausalLM.from_pretrained(self.model_id, dtype=dtype)
                    if self.adapter_path:
                        from peft import PeftModel
                        model = PeftModel.from_pretrained(model, self.adapter_path)
                    if torch.cuda.is_available():
                        model = model.to("cuda")
                    model.eval()
                    self._tok, self._model = tok, model
        return self._tok, self._model

    def chat_text(self, system: str, user: str, schema: Dict[str, Any], temperature: float) -> str:
        import torch
        try:
            tok, model = self._load()
        except Exception as e:
            raise ProviderError(f"Could not load local model {self.model_id}: {e}") from e
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": user + JSON_INSTRUCTION + json.dumps(schema)}]
        prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tok(prompt, return_tensors="pt").to(model.device)
        with torch.inference_mode():
            ids = model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=temperature > 0.05,
                                 temperature=max(temperature, 0.05), top_p=0.9,
                                 pad_token_id=tok.pad_token_id or tok.eos_token_id)
        return tok.decode(ids[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)


class AutoProvider(LLMProvider):
    """Uses Ollama when it is reachable with the configured model, otherwise the offline templates.

    Availability is re-checked every `recheck_seconds`, so starting Ollama later needs no restart.
    """
    name = "auto"

    def __init__(self, ollama: "OllamaProvider", fallback: LLMProvider, recheck_seconds: float = 30.0):
        self.ollama = ollama
        self.fallback = fallback
        self.recheck_seconds = recheck_seconds
        self._checked_at = -1e9
        self._ollama_ok = False

    def _active(self) -> LLMProvider:
        import time
        now = time.monotonic()
        if now - self._checked_at > self.recheck_seconds:
            h = self.ollama.health()
            self._ollama_ok = bool(h.get("reachable") and h.get("model_available"))
            self._checked_at = now
            if not self._ollama_ok:
                log.info("Ollama unavailable (%s); using offline templates", h)
        return self.ollama if self._ollama_ok else self.fallback

    @property
    def model_version(self) -> str:  # type: ignore[override]
        return self._active().model_version

    def generate_candidates(self, req, evidence):
        return self._active().generate_candidates(req, evidence)

    def critique(self, req, candidates, evidence):
        return self._active().critique(req, candidates, evidence)

    def translate_options(self, options, target_language):
        return self._active().translate_options(options, target_language)
