#!/bin/bash
# Provision the offline helper explicitly. Accept an existing model directory.
set -euo pipefail
umask 077
if [ "$#" -gt 1 ]; then
  echo "Usage: bash setup-semantic.sh [MODEL_DIRECTORY]" >&2
  exit 2
fi
prefix="$HOME/.local"
base="$prefix/share/blood-grep"
model="$base/code-model"
env="$base/semantic-env"
mkdir -p "$model/onnx" "$prefix/bin"
if [ ! -x "$env/bin/python" ]; then
  uv venv --python 3.13 "$env"
fi
uv pip install --python "$env/bin/python" numpy==2.5.5 onnxruntime==1.32.0 \
  tokenizers==0.23.3 huggingface-hub==1.33.0

if [ "$#" -eq 1 ]; then
  source_dir=$1
else
  source_dir="$base/downloads"
  HF_HUB_DISABLE_XET=1 HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
    "$env/bin/hf" download jinaai/jina-embeddings-v2-base-code \
    onnx/model_quantized.onnx tokenizer.json \
    --revision 516f4baf13dec4ddddda8631e019b5737c8bc250 --local-dir "$source_dir"
fi
(
  cd "$source_dir"
  "$env/bin/python" -IB - <<'PY'
from hashlib import file_digest

for name, expected in {
    "onnx/model_quantized.onnx": "ed45870251c9f0cf656e78aab0d37a23489066df8a222bb1c8caf8a45f2cb16d",
    "tokenizer.json": "b01c78a902aa4facb2f47f95449f48e2f7bbfea5d2472ee2f6ce92323c6f86e5",
}.items():
    with open(name, "rb") as file:
        if file_digest(file, "sha256").hexdigest() != expected:
            raise SystemExit(f"Checksum mismatch: {name}")
PY
  if [ ! "$PWD" -ef "$model" ]; then
    cp tokenizer.json "$model/tokenizer.json"
    cp onnx/model_quantized.onnx "$model/onnx/model_quantized.onnx"
  fi
)
cp "$(dirname "$0")/semantic.py" "$base/semantic.py"
cat > "$prefix/bin/bgrep-sem" <<'SH'
#!/bin/sh
base="$HOME/.local/share/blood-grep"
exec "$base/semantic-env/bin/python" -IB "$base/semantic.py" "$@"
SH
chmod 700 "$prefix/bin/bgrep-sem"
echo "Installed $prefix/bin/bgrep-sem. Keep $prefix/bin and bgrep on PATH."
