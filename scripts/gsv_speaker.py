"""Speaker embeddings of clips, shared by gsv_eval.py and gsv_similarity.py.

Both scripts are started by path, which puts this folder first on Python's
import path, so they import this module by its plain name. It needs the
GPT-SoVITS environment (`sv` comes from the checkout) and runs on the
processor, so it can share the machine with a training job.

The embedding model is the one GPT-SoVITS v2Pro conditions on, so treat a
similarity as a way of comparing sets of clips with each other, not as proof.
"""

import functools
from pathlib import Path

import librosa
import torch
from sv import SV

SAMPLE_RATE: int = 16000
# Very short clips give unstable embeddings. evaluate.py mirrors this number.
SHORTEST_CLIP_SECONDS: float = 1.5
MOST_REAL_CLIPS: int = 40


@functools.cache
def speaker_model() -> SV:
    """Load the speaker-verification model once, on the processor."""
    return SV("cpu", False)


def embed(path: str | Path) -> torch.Tensor:
    """Give the speaker embedding of one clip, scaled to length one."""
    wav, _ = librosa.load(path, sr=SAMPLE_RATE)
    embedding = speaker_model().compute_embedding3(torch.from_numpy(wav).unsqueeze(0))[0]
    return embedding / embedding.norm()


def embed_all(paths: list[Path]) -> torch.Tensor:
    """Give the embeddings of several clips, one row for each."""
    return torch.stack([embed(path) for path in paths])


def real_clips(directory: Path, limit: int = MOST_REAL_CLIPS) -> list[Path]:
    """Choose up to `limit` wavs of a folder that are long enough, spread evenly over its sorted names."""
    paths = [path for path in sorted(directory.glob("*.wav"))
             if librosa.get_duration(path=path) >= SHORTEST_CLIP_SECONDS]
    return paths[:: max(1, len(paths) // limit)][:limit]


def centre(embeddings: torch.Tensor) -> torch.Tensor:
    """Give the average of some embeddings, scaled to length one."""
    return torch.nn.functional.normalize(embeddings.mean(0), dim=0)


def ceiling(real: torch.Tensor) -> float:
    """Score the real clips against each other, which is the most a synthesised clip can be expected to reach.

    Each clip is compared with the centre of all the others (leave-one-out),
    so that it is not compared with itself.
    """
    return float(torch.stack([
        real[i] @ centre(torch.cat([real[:i], real[i + 1:]])) for i in range(len(real))
    ]).mean())
