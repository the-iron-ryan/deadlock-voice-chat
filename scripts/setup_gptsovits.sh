#!/usr/bin/env bash
# Install GPT-SoVITS for an AMD GPU (ROCm) under tools/, without conda.
#
#   tools/GPT-SoVITS   upstream checkout, pinned commit
#   tools/gsv-venv     its Python 3.11 environment
#
# Re-runnable: finished steps are skipped, downloads resume.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GSV="$ROOT/tools/GPT-SoVITS"
VENV="$ROOT/tools/gsv-venv"
PY="$VENV/bin/python"

# The project moved here from RVC-Boss/GPT-SoVITS, which is now a fork.
GSV_REPO="https://github.com/bilibili/GPT-SoVITS.git"
GSV_COMMIT="6d51ffceafbf240145619af4c92408a6e54b7924"

# torch 2.8 is the newest release whose torchaudio still decodes audio itself.
# torchaudio 2.9+ delegates torchaudio.load() to torchcodec, which has no ROCm
# build. 2.8 is also inside GPT-SoVITS's tested range.
TORCH_VERSION="2.8.0"
TORCH_INDEX="https://download.pytorch.org/whl/rocm6.4"

if [ ! -d "$GSV/.git" ]; then
    git init -q "$GSV"
    git -C "$GSV" remote add origin "$GSV_REPO"
fi
if [ "$(git -C "$GSV" rev-parse HEAD 2>/dev/null)" != "$GSV_COMMIT" ]; then
    git -C "$GSV" fetch -q --depth 1 origin "$GSV_COMMIT"
    git -C "$GSV" checkout -q FETCH_HEAD
fi

[ -x "$PY" ] || uv venv -q --python 3.11 "$VENV"

echo "== PyTorch $TORCH_VERSION (ROCm)"
uv pip install -q --python "$PY" \
    "torch==$TORCH_VERSION" "torchaudio==$TORCH_VERSION" --index-url "$TORCH_INDEX"

echo "== GPT-SoVITS requirements"
# onnxruntime-gpu is the CUDA build; the CPU build covers the (Chinese-only)
# models that use it. opencc's prebuilt wheel is fine on a current glibc.
reqs="$(mktemp)"
trap 'rm -f "$reqs"' EXIT
grep -vE '^(--no-binary|onnxruntime|gradio)' "$GSV/requirements.txt" > "$reqs"
# resampy is imported by the inference code but missing from requirements.txt.
# Upstream's bare "gradio<5" lets the resolver fall back to gradio 3 with an
# incompatible gradio-client, and gradio is imported even by headless scripts.
# faster-whisper is only used by scripts/gsv_eval.py.
printf 'onnxruntime\nsoundfile\nresampy\ngradio>=4.44,<5\nfaster-whisper\n' >> "$reqs"
uv pip install -q --python "$PY" -r "$reqs"

echo "== Pretrained models (v2ProPlus, about 1.4 GB)"
models="$GSV/GPT_SoVITS/pretrained_models"
hf="https://huggingface.co/lj1995/GPT-SoVITS/resolve/main"
for f in \
    chinese-hubert-base/config.json \
    chinese-hubert-base/preprocessor_config.json \
    chinese-hubert-base/pytorch_model.bin \
    chinese-roberta-wwm-ext-large/config.json \
    chinese-roberta-wwm-ext-large/tokenizer.json \
    chinese-roberta-wwm-ext-large/pytorch_model.bin \
    s1v3.ckpt \
    v2Pro/s2Gv2ProPlus.pth \
    v2Pro/s2Dv2ProPlus.pth \
    sv/pretrained_eres2netv2w24s4ep4.ckpt
do
    mkdir -p "$(dirname "$models/$f")"
    [ -f "$models/$f.done" ] && continue
    curl -fL --retry 3 -C - -o "$models/$f" "$hf/$f"
    touch "$models/$f.done"
done

echo "== NLTK data (English text front end)"
if [ ! -d "$VENV/nltk_data" ]; then
    nltk_zip="$(mktemp --suffix=.zip)"
    curl -fL --retry 3 -o "$nltk_zip" \
        "https://huggingface.co/XXXXRT/GPT-SoVITS-Pretrained/resolve/main/nltk_data.zip"
    unzip -q -o "$nltk_zip" -d "$VENV"
    rm -f "$nltk_zip"
fi

echo "== GPU check"
"$PY" "$ROOT/scripts/gpu_smoke.py"
