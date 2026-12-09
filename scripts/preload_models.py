"""Download the default free models into $HF_HOME (used at Docker build time; no app imports)."""
from huggingface_hub import snapshot_download

MODELS = ["sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
          "Helsinki-NLP/opus-mt-en-hi", "Helsinki-NLP/opus-mt-hi-en"]
SKIP = ["*.h5", "*.msgpack", "*.ot", "*.onnx", "onnx/*", "openvino/*", "tf_model*", "flax_model*", "rust_model*"]

for m in MODELS:
    print("downloading", m, flush=True)
    snapshot_download(m, ignore_patterns=SKIP)
