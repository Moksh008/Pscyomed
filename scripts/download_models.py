"""Pre-download the free models so the first request is fast (and the container can run offline).

    python scripts/download_models.py            # translator + embeddings per current settings
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from apps.api.config import get_settings  # noqa: E402
from packages.embeddings import get_embedder  # noqa: E402
from packages.llm.translator import build_translator  # noqa: E402


def main() -> int:
    s = get_settings()
    ok = True
    if s.embedding_model:
        e = get_embedder(s.embedding_model)
        sim = e.similarity("Feeling nervous", "घबराहट महसूस होना")
        print(f"embeddings {s.embedding_model}: {'OK' if sim is not None else 'FAILED'}")
        ok &= sim is not None
    t = build_translator(s.translator)
    if t.name != "none":
        try:
            hi = t.translate(["Trouble relaxing"], "English", "Hindi")[0]
            back = t.translate([hi], "Hindi", "English")[0]
            print(f"translator {t.name}: OK ({hi} -> {back})")
        except Exception as e:  # noqa: BLE001
            print(f"translator {t.name}: FAILED ({e})")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
