"""Free, local LLM layer. No paid APIs: offline templates, Ollama, or Hugging Face transformers."""
from packages.llm.base import (AdaptationRequest, CriticJudgement, GeneratedCandidate, GenerationResult,
                               LLMProvider, ProviderError, ProviderUnsupported)
from packages.llm.offline import OfflineProvider


def build_provider(name: str, **kwargs) -> LLMProvider:
    if name == "offline":
        return OfflineProvider()
    if name == "auto":
        from packages.llm.local_providers import AutoProvider, OllamaProvider
        return AutoProvider(OllamaProvider(**kwargs), OfflineProvider())
    if name == "ollama":
        from packages.llm.local_providers import OllamaProvider
        return OllamaProvider(**kwargs)
    if name == "transformers":
        from packages.llm.local_providers import TransformersProvider
        return TransformersProvider(**kwargs)
    raise ValueError(f"Unknown LLM provider: {name} (expected auto, offline, ollama or transformers)")


__all__ = ["AdaptationRequest", "CriticJudgement", "GeneratedCandidate", "GenerationResult", "LLMProvider",
           "ProviderError", "ProviderUnsupported", "OfflineProvider", "build_provider"]
