"""Measure how lines are actually delivered: word timings, pauses, pitch, vocal effort.

Runs inside the GPT-SoVITS environment, from its checkout:

    cd tools/GPT-SoVITS
    PYTHONPATH=.:GPT_SoVITS ../gsv-venv/bin/python ../../scripts/gsv_prosody.py in.jsonl out.jsonl

Input: one JSON object per line with `id`, `wav`, `text`.
Output: the same objects plus
    norm_text   text as the TTS front end normalises it (numbers spelled out)
    words       [{w, start, end}] from forced alignment against norm_text
    f0_median, f0_p10, f0_p90   pitch of voiced frames, Hz
    tilt_db     energy above 2 kHz relative to below 1 kHz: rises with vocal effort
    duration    seconds
    align_error why there are no words, where the alignment failed

Used on the game's recordings (to label them) and on synthesised audio (to
check the model does what the punctuation asks).
"""

import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any, TypedDict

import librosa
import numpy as np
import torch
import torchaudio
from text.english import text_normalize

# These numbers define the scale every hero's reference clips were chosen on:
# changing one makes the measurements already stored for the heroes incomparable.
SAMPLE_RATE: int = 16000
HOP_LENGTH: int = 320  # 20 ms
FFT_SIZE: int = 1024
PITCH_RANGE_HZ: tuple[float, float] = (60, 500)
HIGH_BAND_FROM_HZ: float = 2000
LOW_BAND_TO_HZ: float = 1000

ACOUSTIC_WORKERS: int = 12
REPORT_EVERY: int = 200


class Acoustics(TypedDict):
    """What `acoustic` measures in one clip; the pitches are None where no frame is voiced."""

    f0_median: float | None
    f0_p10: float | None
    f0_p90: float | None
    tilt_db: float
    duration: float


def acoustic(path: str) -> Acoustics:
    """Measure the pitch, vocal effort and length of one clip."""
    wav, _ = librosa.load(path, sr=SAMPLE_RATE)
    f0, voiced, _ = librosa.pyin(wav, fmin=PITCH_RANGE_HZ[0], fmax=PITCH_RANGE_HZ[1], sr=SAMPLE_RATE,
                                 hop_length=HOP_LENGTH)
    f0 = f0[voiced & ~np.isnan(f0)]
    spectrum = np.abs(librosa.stft(wav, n_fft=FFT_SIZE, hop_length=HOP_LENGTH)) ** 2
    freqs = librosa.fft_frequencies(sr=SAMPLE_RATE, n_fft=FFT_SIZE)
    # Loudness says little here (game audio is level-normalised); how much of
    # the energy sits in the upper band is what separates shouting from talking.
    loud = spectrum[:, spectrum.sum(0) > np.percentile(spectrum.sum(0), 50)]
    high, low = loud[freqs > HIGH_BAND_FROM_HZ].sum(), loud[freqs < LOW_BAND_TO_HZ].sum()
    return {
        "f0_median": float(np.median(f0)) if len(f0) else None,
        "f0_p10": float(np.percentile(f0, 10)) if len(f0) else None,
        "f0_p90": float(np.percentile(f0, 90)) if len(f0) else None,
        "tilt_db": float(10 * np.log10((high + 1e-12) / (low + 1e-12))),
        "duration": len(wav) / SAMPLE_RATE,
    }


def align(items: list[dict[str, Any]]) -> None:
    """Add `norm_text` and `words`, the time each word starts and ends, to every item.

    An item whose clip cannot be aligned with its text keeps an empty `words`
    and gets the reason as `align_error`.
    """
    bundle = torchaudio.pipelines.MMS_FA
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = bundle.get_model(with_star=False).to(device).eval()
    tokenizer, aligner = bundle.get_tokenizer(), bundle.get_aligner()

    for n, item in enumerate(items, 1):
        item["norm_text"] = text_normalize(item["text"])
        words = re.findall(r"[a-z']+", item["norm_text"].lower())
        words = [w.strip("'") for w in words if w.strip("'")]
        item["words"] = []
        if words:
            wav, _ = librosa.load(item["wav"], sr=SAMPLE_RATE)
            waveform = torch.from_numpy(wav).unsqueeze(0).to(device)
            try:
                with torch.inference_mode():
                    emission, _ = model(waveform)
                spans = aligner(emission[0].cpu(), tokenizer(words))
                seconds_per_frame = waveform.size(1) / emission.size(1) / SAMPLE_RATE
                item["words"] = [
                    {"w": w, "start": round(s[0].start * seconds_per_frame, 3),
                     "end": round(s[-1].end * seconds_per_frame, 3)}
                    for w, s in zip(words, spans)
                ]
            except Exception as error:  # audio shorter than the text needs, etc.
                item["align_error"] = str(error)[:120]
        if n % REPORT_EVERY == 0:
            print(f"aligned {n}/{len(items)}", flush=True)


def main() -> None:
    """Measure every clip listed in the first file and write the results to the second."""
    with open(sys.argv[1], encoding="utf-8") as lines:
        items: list[dict[str, Any]] = [json.loads(line) for line in lines]
    align(items)

    with ProcessPoolExecutor(max_workers=ACOUSTIC_WORKERS) as pool:
        for item, features in zip(items, pool.map(acoustic, [i["wav"] for i in items], chunksize=8)):
            item.update(features)

    with open(sys.argv[2], "w", encoding="utf-8") as out:
        for item in items:
            out.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"wrote {len(items)} items, {sum('align_error' in i for i in items)} alignment failures")


if __name__ == "__main__":
    main()
