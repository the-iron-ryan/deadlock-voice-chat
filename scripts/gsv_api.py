"""GPT-SoVITS's API server with several voices held in video memory at once.

Runs inside the GPT-SoVITS environment, from its checkout (gsv.GsvServer
starts it), with the same arguments as upstream's api_v2.py:

    cd tools/GPT-SoVITS
    PYTHONPATH=.:GPT_SoVITS ../gsv-venv/bin/python ../../scripts/gsv_api.py \
        -a 127.0.0.1 -p 9880 -c <config.yaml>

It is upstream's server (`/tts` and the rest are untouched) plus what a chat
between a dozen heroes needs to be quick:

    GET  /voice?gpt=&sovits=        speak as these weights from now on. The first
                                    time they are read from disk (about a second);
                                    after that it is a swap of what is already on
                                    the card (a millisecond).
    GET  /voice/drop?gpt=&sovits=   let go of a held voice that is not the current one
    GET  /voices                    what is held, and the video memory PyTorch has taken
    POST /takes                     `/tts` with `takes` (several attempts at one
                                    sentence, made together in about the time of
                                    one and returned separately) and `max_seconds`
                                    (stop an attempt that runs on past this)
    POST /letters                   where each letter of a text is in recordings of
                                    it, for putting a bleep over part of a word

Upstream's own `/set_gpt_weights` reads from disk on every change of speaker
and forgets the last one. It also keeps what it worked out about a single
reference clip; here that is kept for every (voice, reference clip) in use.

Three more things differ, none of which changes the sound (the same request
with the same seed gives the same samples as upstream's server): the model
for Chinese text is kept off the card, a voice is held without the parts
only training uses, and the tidying upstream does at the end of every
request waits until nothing has been asked for a few seconds.

All of this is done by replacing methods on upstream's objects, not by
editing its files. It depends on how those objects are built, which holds
because engine.py pins the commit: when the pin moves, run
`dlv-eval` and read this file against the new api_v2.py and TTS.py.
"""

import asyncio
import base64
import collections
import functools
import math
import os
import re
import time
import warnings
from io import BytesIO

import api_v2  # upstream: reads the arguments, loads the first voice, defines APP
import soundfile
import torch
import torchaudio
import uvicorn
from api_v2 import APP, pack_audio
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

pipeline = api_v2.tts_pipeline
if os.environ.get("DLV_DEVICE") == "cuda" and not torch.cuda.is_available():
    # Upstream has carried on with the processor, many times too slow for a chat.
    raise SystemExit("PyTorch cannot use the graphics card. Is its driver installed and up to date?")
lock = api_v2._tts_pipeline_lock

# Reference clips remembered per voice. A hero has three for its moods and a
# few more for sentences with its own words; each costs a few megabytes.
PROMPTS_PER_VOICE = 12
# The semantic tokens the GPT half writes come at this many a second of speech.
TOKENS_PER_SECOND = 25

_BLANK_PROMPT = dict(pipeline.prompt_cache)


def _blank_prompt() -> dict:
    return {**_BLANK_PROMPT, "refer_spec": [], "aux_ref_audio_paths": []}


# The BERT model (1.2 GiB) is only run for Chinese text; English gets zeros
# in its place. Off the card it goes. It still works from there if asked.
pipeline.bert_model.to("cpu")
pipeline.text_preprocessor.device = "cpu"


def _slim(vits) -> None:
    """Drop what a SoVITS model carries for training only. Its output is unchanged.

    `enc_q` reads the target audio, which only training has. And each
    weight-normalised convolution keeps its weight as two tensors that it
    multiplies out again on every call, leaving a third copy behind: folded
    into one, a voice takes about 270 MiB less.
    """
    if hasattr(vits, "enc_q"):
        del vits.enc_q
    for module in vits.modules():
        if hasattr(module, "weight_g"):
            torch.nn.utils.remove_weight_norm(module)


_slim(pipeline.vits_model)


# AMD's convolution library prepares itself for every length of input it has not
# met since the start, which takes longer than the work: about 0.4 s for a
# sentence, and 0.03 s for the next one of the same length. So the sound half is
# given whole steps of this many frames (50 to a second), each of them met once
# at the start, and what is too much is cut off. Every voice is the same shape.
_STEP = int(os.environ.get("DLV_FRAME_STEP", "32")) if torch.version.hip else 0
_STEPS = 13  # to 8 s; a longer sentence waits


def _in_steps(vits) -> None:
    if not _STEP or hasattr(vits, "in_steps"):
        return
    vits.in_steps = True
    flow, sound = vits.flow.forward, vits.dec.forward
    samples = math.prod(vits.upsample_rates)  # to a frame

    def longer(x):
        return torch.nn.functional.pad(x, (0, -x.size(2) % _STEP))

    def flow_in_steps(x, mask, g=None, reverse=False):
        if not reverse:  # training
            return flow(x, mask, g=g, reverse=reverse)
        return flow(longer(x), longer(mask), g=g, reverse=True)[:, :, :x.size(2)]

    def sound_in_steps(x, g=None):
        return sound(longer(x), g=g)[:, :, :x.size(2) * samples]

    vits.flow.forward, vits.dec.forward = flow_in_steps, sound_in_steps


def _meet_steps(vits) -> None:
    weight = vits.dec.conv_pre.weight
    with torch.inference_mode():
        voice = weight.new_zeros(1, vits.dec.cond.in_channels, 1)
        for step in range(1, _STEPS + 1) if _STEP else ():
            x = weight.new_zeros(1, weight.size(1), step * _STEP)
            vits.dec(vits.flow(x, x[:, :1], g=voice, reverse=True), g=voice)


_in_steps(pipeline.vits_model)
started = time.perf_counter()
_meet_steps(pipeline.vits_model)
print(f"gsv_api: ready for sentences of any length after {time.perf_counter() - started:.1f} s")


class Voice:
    """One hero's two models, as the pipeline holds them while it is that hero's turn."""

    def __init__(self, gpt: str, sovits: str):
        self.files = {path: os.path.getmtime(path) for path in (gpt, sovits)}
        self.prompts: collections.OrderedDict[tuple, dict] = collections.OrderedDict()
        self.take()

    def take(self) -> None:
        """Remember what the pipeline has loaded now as this voice."""
        self.t2s_model, self.vits_model = pipeline.t2s_model, pipeline.vits_model
        self.accel, self.is_v2pro = pipeline.t2s_accel, pipeline.is_v2pro
        self.settings = dict(vars(pipeline.configs))

    def give(self) -> None:
        """Make the pipeline speak as this voice."""
        pipeline.t2s_model, pipeline.vits_model = self.t2s_model, self.vits_model
        pipeline.t2s_accel, pipeline.is_v2pro = self.accel, self.is_v2pro
        vars(pipeline.configs).update(self.settings)

    def stale(self) -> bool:
        """True when a weights file has been replaced since it was read (a retrain, a download)."""
        return any(not os.path.isfile(path) or os.path.getmtime(path) != seen
                   for path, seen in self.files.items())

    def close(self) -> None:
        if self.accel is not None:
            self.accel.close()


_voices: dict[tuple[str, str], Voice] = {}
_current = (pipeline.configs.t2s_weights_path, pipeline.configs.vits_weights_path)
if all(os.path.isfile(path) for path in _current):
    _voices[_current] = Voice(*_current)


def _use(gpt: str, sovits: str) -> bool:
    """Speak as these weights from now on. True if they had to be read from disk."""
    global _current
    key = (gpt, sovits)
    held = _voices.get(key)
    if held is not None and held.stale():
        _drop(key, even_current=True)
        held = None
    if _current in _voices:
        _voices[_current].accel = pipeline.t2s_accel  # made lazily, on first use
    if held is not None:
        held.give()
    else:
        # Upstream closes the accelerator and replaces both models in place;
        # the voice that was current keeps its own through `_voices`.
        pipeline.t2s_accel = None
        try:
            pipeline.init_t2s_weights(gpt)
            pipeline.init_vits_weights(sovits)
        except BaseException:  # no room on the card, say: stay the voice we were, whole
            if _current in _voices:
                _voices[_current].give()
            raise
        _slim(pipeline.vits_model)
        _in_steps(pipeline.vits_model)
        _voices[key] = Voice(gpt, sovits)
        _tidy_later()
    _current = key
    pipeline.prompt_cache = _blank_prompt()
    return held is None


def _drop(key: tuple[str, str], even_current: bool = False) -> bool:
    if key not in _voices or (key == _current and not even_current):
        return False
    _voices.pop(key).close()
    _upstream_tidy()  # now: the point of dropping a voice is to free its memory
    return True


# Upstream ends every request with a full garbage collection and hands
# PyTorch's spare video memory back to the driver, all before the audio is
# returned: a quarter of a second on each sentence. Here that waits until a
# few seconds have passed with nobody asking for anything.
TIDY_AFTER_SECONDS = 4.0
_upstream_tidy = pipeline.empty_cache
_untidy_since: float | None = time.monotonic()  # start-up leaves the BERT model's place to hand back


def _tidy_later() -> None:
    global _untidy_since
    _untidy_since = time.monotonic()


pipeline.empty_cache = _tidy_later


async def _tidy_when_idle() -> None:
    global _untidy_since
    while True:
        await asyncio.sleep(1.0)
        if _untidy_since is not None and time.monotonic() - _untidy_since > TIDY_AFTER_SECONDS and not lock.locked():
            async with lock:
                _untidy_since = None
                await run_in_threadpool(_upstream_tidy)


_tidying: asyncio.Task | None = None  # held here: the event loop itself keeps only a weak reference


@APP.on_event("startup")
async def _start_tidying() -> None:
    global _tidying
    _tidying = asyncio.create_task(_tidy_when_idle())


def _memory() -> dict:
    if not torch.cuda.is_available():
        return {}
    return {"allocated": torch.cuda.memory_allocated(), "reserved": torch.cuda.memory_reserved(),
            "free": torch.cuda.mem_get_info()[0]}


def _status() -> dict:
    return {
        "current": list(_current),
        "held": [list(key) for key in _voices],
        "references": {key[0]: len(voice.prompts) for key, voice in _voices.items()},
        **_memory(),
    }


# What upstream works out about a reference clip (its semantic tokens, its
# spectrogram, its text's phonemes) lives in `pipeline.prompt_cache`, one clip
# at a time. Give each run the cache of its own (voice, clip) instead.
_upstream_run = pipeline.run


def _run(inputs: dict):
    voice = _voices.get(_current)
    if voice is None:
        yield from _upstream_run(inputs)
        return
    key = (inputs.get("ref_audio_path"), inputs.get("prompt_text"))
    cache = voice.prompts.pop(key, None) or _blank_prompt()
    pipeline.prompt_cache = cache
    try:
        yield from _upstream_run(inputs)
    finally:
        # (`finally`, because the caller stops listening after the first result.)
        # Kept only when complete: a run that failed leaves it half filled.
        if cache["ref_audio_path"] == key[0] and cache["phones"] is not None:
            voice.prompts[key] = cache
            while len(voice.prompts) > PROMPTS_PER_VOICE:
                voice.prompts.popitem(last=False)
        if pipeline.vits_model is not voice.vits_model:  # upstream reloads both models after a failure
            _slim(pipeline.vits_model)
            _in_steps(pipeline.vits_model)
            voice.take()


pipeline.run = _run


# A v2Pro voice also takes a speaker embedding of the reference clip, which
# upstream computes afresh for every sentence. It depends only on the clip.
if getattr(pipeline, "sv_model", None) is not None:
    _upstream_embedding = pipeline.sv_model.compute_embedding3

    def _embedding(wav):
        cache = pipeline.prompt_cache
        if cache.get("dlv_embedding_of") is not wav:
            cache["dlv_embedding"], cache["dlv_embedding_of"] = _upstream_embedding(wav), wav
        return cache["dlv_embedding"]

    pipeline.sv_model.compute_embedding3 = _embedding


# Several takes of one sentence: the text is prepared once and handed to the
# GPT half that many times as one batch. Each row is sampled on its own, so
# the takes differ just as separate requests would.
_copies = 1
_fragments: list[int] = []
_upstream_preprocess = pipeline.text_preprocessor.preprocess
_upstream_postprocess = pipeline.audio_postprocess


def _preprocess(*args, **kwargs):
    return _upstream_preprocess(*args, **kwargs) * _copies


def _postprocess(audio, sr, batch_index_list=None, speed_factor=1.0, split_bucket=True,
                 fragment_interval=0.3, super_sampling=False):
    padding = int(pipeline.configs.sampling_rate * fragment_interval) if fragment_interval > 0 else 0
    _fragments[:] = [int(fragment.shape[0]) + padding for batch in audio for fragment in batch]
    return _upstream_postprocess(audio, sr, batch_index_list, speed_factor, split_bucket,
                                 fragment_interval, super_sampling)


pipeline.text_preprocessor.preprocess = _preprocess
pipeline.audio_postprocess = _postprocess


class _EachOnItsOwn(float):
    """A speed that upstream neither takes for exactly 1 nor for anything else.

    Given several sentences at speed 1, upstream's decoder joins their tokens
    and decodes them as one long utterance, then cuts the audio by length.
    Takes of the same sentence should each be decoded alone, exactly as a
    single request is. Upstream does that when `speed_factor == 1.0` is false,
    and then stretches the speech unless `speed != 1` is false too.
    """

    def __eq__(self, other):
        return False

    def __ne__(self, other):
        return False

    __hash__ = float.__hash__


def _several(request: dict, takes: int, max_seconds: float | None) -> tuple[int, list]:
    """Run one request for `takes` attempts; returns (sample rate, [samples of each])."""
    global _copies
    speed = float(request.get("speed_factor") or 1.0)
    if takes > 1 and speed == 1.0:
        request["speed_factor"] = _EachOnItsOwn(1.0)
    request.update(batch_size=takes, split_bucket=False, parallel_infer=True,
                   streaming_mode=False, return_fragment=False)
    usual_limit = pipeline.configs.max_sec
    if max_seconds:
        # Upstream stops at `hz * max_sec` tokens.
        tokens = max(TOKENS_PER_SECOND, max_seconds * speed * TOKENS_PER_SECOND)
        pipeline.configs.max_sec = tokens / pipeline.configs.hz
    _copies = takes
    _fragments.clear()
    try:
        generator = pipeline.run(request)
        try:
            rate, audio = next(generator)
        finally:
            generator.close()
    finally:
        _copies = 1
        pipeline.configs.max_sec = usual_limit
    if len(_fragments) != takes or sum(_fragments) != len(audio):
        raise RuntimeError("synthesis failed (see the GPT-SoVITS log)")
    cut, start = [], 0
    for length in _fragments:
        cut.append(audio[start:start + length])
        start += length
    return rate, cut


class TakesRequest(api_v2.TTS_Request):
    takes: int = 1
    max_seconds: float | None = None


@APP.post("/takes")
async def takes(request: TakesRequest):
    fields = request.dict()
    count = max(1, min(8, fields.pop("takes")))
    max_seconds = fields.pop("max_seconds")
    problem = api_v2.check_params(fields)
    if problem is not None:
        return problem
    try:
        async with lock:
            rate, cut = await run_in_threadpool(_several, fields, count, max_seconds)
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "tts failed", "Exception": str(error)})
    return {"takes": [
        base64.b64encode(pack_audio(BytesIO(), samples, rate, "wav").getvalue()).decode()
        for samples in cut
    ]}


# Finding the letters: a small speech recogniser (360 MB, English, letter by
# letter) that is told what was said and only has to say when. It runs on the
# processor, where a chat line takes it a tenth of a second: the card has no
# room to spare in a match. dlv-setup puts its weights beside the other models.
_RECOGNISER = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
_RECOGNISER_FOLDER = os.path.join("GPT_SoVITS", "pretrained_models")


@functools.cache
def _recogniser():
    return _RECOGNISER.get_model(dl_kwargs={"model_dir": _RECOGNISER_FOLDER, "progress": False}).eval()


@APP.on_event("startup")
async def _load_recogniser() -> None:
    async def load():
        try:
            await run_in_threadpool(_recogniser)
        except Exception as error:  # no weights and no network: asked for again when needed
            print(f"gsv_api: no recogniser for bleeps: {error}")
    global _loading
    _loading = asyncio.create_task(load())


_loading: asyncio.Task | None = None


def _letters(wav: bytes, text: str) -> list[list[tuple[str, float, float]]]:
    """(letter, start, end) for every letter of every word of `text`, spoken in `wav`."""
    # For this thread only. In AMD's builds, which have no MKL, the threads get in
    # each other's way: a line took 1.5 s on eight of them and 0.14 s on one.
    torch.set_num_threads(1)
    samples, rate = soundfile.read(BytesIO(wav), dtype="float32")
    sound = torchaudio.functional.resample(torch.from_numpy(samples), rate, _RECOGNISER.sample_rate)[None]
    number = {letter: n for n, letter in enumerate(_RECOGNISER.get_labels())}
    words = re.findall(r"[a-z']+", text.lower())
    asked = "|".join(words).upper()
    with torch.inference_mode(), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        likely = torch.log_softmax(_recogniser()(sound)[0], -1)
        path, scores = torchaudio.functional.forced_align(likely, torch.tensor([[number[c] for c in asked]]), blank=0)
        spans = torchaudio.functional.merge_tokens(path[0], scores[0], blank=0)
    frame = sound.size(1) / likely.size(1) / _RECOGNISER.sample_rate
    found, at = [], 0
    for word in words:
        found.append([(c, s.start * frame, s.end * frame) for c, s in zip(word, spans[at: at + len(word)])])
        at += len(word) + 1  # and the "|" between two words
    return found


class LettersRequest(BaseModel):
    text: str
    wavs: list[str]


@APP.post("/letters")
async def letters(request: LettersRequest):
    try:
        return {"found": await asyncio.gather(*(
            run_in_threadpool(_letters, base64.b64decode(wav), request.text) for wav in request.wavs))}
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "not found", "Exception": str(error)})


@APP.get("/voice")
async def voice(gpt: str, sovits: str):
    for path in (gpt, sovits):
        if not os.path.isfile(path):
            return JSONResponse(status_code=400, content={"message": f"no such weights: {path}"})
    try:
        async with lock:
            loaded = await run_in_threadpool(_use, gpt, sovits)
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "change of voice failed", "Exception": str(error)})
    return {"loaded": loaded, **_status()}


@APP.get("/voice/drop")
async def voice_drop(gpt: str, sovits: str):
    async with lock:
        dropped = await run_in_threadpool(_drop, (gpt, sovits))
    return {"dropped": dropped, **_status()}


@APP.get("/voices")
async def voices():
    return _status()


if __name__ == "__main__":
    uvicorn.run(app=APP, host=None if api_v2.host == "None" else api_v2.host, port=api_v2.port, workers=1)
