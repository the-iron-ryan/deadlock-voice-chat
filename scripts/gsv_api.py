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

More things differ, none of which can be heard. The model for Chinese text is
kept off the card, a voice is held without the parts only training uses, and
the tidying upstream does at the end of every request waits until nothing has
been asked for a few seconds. All work for the card is on one thread, most of
the sound of several takes is made at once, and on cards where that was tried
the waveform is made in half precision (49 dB under the speech is all that
changes; see docs/research.md, section 14).

All of this is done by replacing methods on upstream's objects, not by
editing its files. It depends on how those objects are built, which holds
because engine.py pins the commit: when the pin moves, run
`dlv-eval` and read this file against the new api_v2.py and TTS.py.
"""

import asyncio
import base64
import collections
import concurrent.futures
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
# after the start, and what is too much is cut off. Every voice is the same shape.
# The library remembers for each thread apart, so one thread does all the work.
_STEP = int(os.environ.get("DLV_FRAME_STEP", "32")) if torch.version.hip else 0
_STEPS = 13  # to 8 s; a longer sentence waits
_card = concurrent.futures.ThreadPoolExecutor(1)


async def _on_card(work, *args):
    return await asyncio.get_running_loop().run_in_executor(_card, functools.partial(work, *args))


def _card_takes_half() -> bool:
    """True if convolutions may run in half precision, three times as fast.

    Only where it has been tried: the RX 7000 series. With PyTorch 2.8 it
    crashed even there, and NVIDIA's GTX 16 series is known for wrong results.
    """
    if not torch.version.hip or not torch.cuda.is_available():
        return False
    return getattr(torch.cuda.get_device_properties(0), "gcnArchName", "").startswith("gfx11")


_HALF = os.environ.get("DLV_HALF", "1") != "0" and _card_takes_half()


def _in_steps(vits) -> None:
    if not _STEP or hasattr(vits, "in_steps"):
        return
    vits.in_steps = True
    if _HALF:
        vits.dec.half()
    flow, sound = vits.flow.forward, vits.dec.forward
    samples = math.prod(vits.upsample_rates)  # to a frame

    def longer(x):
        return torch.nn.functional.pad(x, (0, -x.size(2) % _STEP))

    def flow_in_steps(x, mask, g=None, reverse=False):
        if not reverse:  # training
            return flow(x, mask, g=g, reverse=reverse)
        return flow(longer(x), longer(mask), g=g, reverse=True)[:, :, :x.size(2)]

    def sound_in_steps(x, g=None):
        kind = vits.dec.conv_pre.weight.dtype
        return sound(longer(x).to(kind), g=g.to(kind))[:, :, :x.size(2) * samples].float()

    vits.flow.forward, vits.dec.forward = flow_in_steps, sound_in_steps


_in_steps(pipeline.vits_model)


def _meet(step: int, takes: int) -> None:
    """Make `takes` takes of nothing, `step` steps long."""
    vits = pipeline.vits_model
    device = vits.dec.conv_pre.weight.device
    with torch.inference_mode():
        tokens = [torch.zeros(step * _STEP // 2, dtype=torch.long, device=device)] * takes
        _decode_all(vits, tokens, torch.zeros(1, _PHONES, dtype=torch.long, device=device),
                    torch.zeros(1, pipeline.configs.filter_length // 2 + 1, 100, device=device), 0.5, 1,
                    torch.zeros(1, 20480, device=device))
    torch.cuda.synchronize()


async def _meet_steps() -> None:
    """Meet every length, the likeliest first. A message that comes meanwhile waits for one of them at most."""
    started = time.perf_counter()
    for step in range(1, _STEPS + 1):
        await _on_card(_meet, step, 1)
    for step in range(1, 9):  # to 5 s; 3 takes are made of a sentence with commas, 4 of one with a bleep
        for takes in (4, 3):
            await _on_card(_meet, step, takes)
    print(f"gsv_api: has met every length after {time.perf_counter() - started:.1f} s", flush=True)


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
                await _on_card(_upstream_tidy)


_meeting: asyncio.Task | None = None
_tidying: asyncio.Task | None = None  # held here: the event loop itself keeps only a weak reference


@APP.on_event("startup")
async def _start_tidying() -> None:
    global _tidying
    _tidying = asyncio.create_task(_tidy_when_idle())
    if _STEP:
        global _meeting
        _meeting = asyncio.create_task(_meet_steps())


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
    _written.clear()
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


# Upstream makes the sound of one take after another. Only the last part of that,
# the waveform, keeps the card busy; the parts before it are many small jobs that
# take as long for one take as for four. Those are done for all takes at once.
_PHONES = 16  # the text too is made up to a multiple of this, for fewer lengths
_written: list[torch.Tensor] = []  # the tokens of each take, as the GPT half wrote them
_spoken: list[torch.Tensor] = []
_decoder = type(pipeline.t2s_model.model)
_upstream_write = _decoder.infer_panel_batch_infer


def _write(self, *args, **kwargs):
    tokens, counts = _upstream_write(self, *args, **kwargs)
    _written[:] = [t[-n:] for t, n in zip(tokens, counts)]
    _spoken.clear()
    return tokens, counts


_decoder.infer_panel_batch_infer = _write
_generator = type(pipeline.vits_model)
_upstream_decode = _generator.decode


@torch.no_grad()
def _decode(self, codes, text, refer, noise_scale=0.5, speed=1, sv_emb=None):
    if len(_written) != _copies or len(refer) != 1 or not self.is_v2pro:
        return _upstream_decode(self, codes, text, refer, noise_scale, speed, sv_emb)
    if not _spoken:
        _spoken.extend(_decode_all(self, _written, text, refer[0], noise_scale, speed, sv_emb[0]))
    return _spoken.pop(0)


def _decode_all(vits, written, text, refer, noise_scale, speed, sv_emb):
    """Upstream's `decode` for several takes of one text and one reference clip."""
    pad, speed, device, phones = torch.nn.functional.pad, float(speed), text.device, text.size(1)
    text = pad(text, (0, -phones % _PHONES))
    ge = vits.ref_enc(refer[:, :704], torch.ones_like(refer[:, :1]))
    ge = vits.prelu(ge + vits.sv_emb(sv_emb).unsqueeze(-1))
    counts = [len(tokens) for tokens in written]
    takes, longest = len(written), max(counts)
    longest += -longest % 16  # few lengths, for the reason given at _STEP
    codes = torch.stack([pad(tokens, (0, longest - len(tokens))) for tokens in written])
    quantized = torch.nn.functional.interpolate(vits.quantizer.decode(codes[None]), size=longest * 2, mode="nearest")
    encoded = vits.enc_p(
        quantized, torch.tensor(counts, device=device) * 2,
        text.expand(takes, -1), torch.full((takes,), phones, device=device),
        vits.ge_to512(ge.transpose(2, 1)).transpose(2, 1).expand(takes, -1, -1))[0]
    each = [encoded[take: take + 1, :, :2 * n] for take, n in enumerate(counts)]
    if speed != 1:
        each = [torch.nn.functional.interpolate(y, size=int(y.size(2) / speed) + 1, mode="linear") for y in each]
    frames = [y.size(2) for y in each]
    longest = max(frames)
    longest += -longest % 32
    mean, spread = vits.enc_p.proj(torch.cat([pad(y, (0, longest - y.size(2))) for y in each])).chunk(2, dim=1)
    # Chance is drawn for each take as upstream would draw it, so a seed still gives the same speech.
    hidden, mask = torch.zeros_like(mean), torch.zeros_like(mean[:, :1])
    for take, n in enumerate(frames):
        chance = torch.randn_like(mean[take: take + 1, :, :n])
        hidden[take, :, :n] = mean[take, :, :n] + chance[0] * torch.exp(spread[take, :, :n]) * noise_scale
        mask[take, :, :n] = 1
    hidden = vits.flow(hidden, mask, g=ge.expand(takes, -1, -1), reverse=True) * mask
    return [vits.dec(hidden[take: take + 1, :, :n], g=ge) for take, n in enumerate(frames)]


_generator.decode = _decode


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
            rate, cut = await _on_card(_several, fields, count, max_seconds)
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "tts failed", "Exception": str(error)})
    return {"takes": [
        base64.b64encode(pack_audio(BytesIO(), samples, rate, "wav").getvalue()).decode()
        for samples in cut
    ]}


# Finding the letters: a small speech recogniser (360 MB, English, letter by
# letter) that is told what was said and only has to say when. dlv-setup puts its
# weights beside the other models. On the card it takes a hundredth of a second,
# and 200 MB (400 in full precision). On the processor, where it runs if the card
# is small, a take of a chat line costs it a tenth of a second and more.
_RECOGNISER = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
_RECOGNISER_FOLDER = os.path.join("GPT_SoVITS", "pretrained_models")
_LETTERS = {letter: n for n, letter in enumerate(_RECOGNISER.get_labels())}
# With less video memory than this a card has none to spare for it.
_ROOM_FOR_RECOGNISER = 10 * 2**30
_HALF_SECOND = _RECOGNISER.sample_rate // 2
# Takes are made up to a whole number of half seconds, and to this many, so that
# the card meets few shapes (see _STEP).
_AT_ONCE = 4


class _OwnLoudness(torch.nn.Module):
    """The recogniser's first normalisation, which is over a whole recording, for recordings of unequal length.

    Upstream's would count the silence that makes them equal, and the letters
    would be found in other places: one in four by 20 ms or more.
    """

    def __init__(self, norm):
        super().__init__()
        self.norm, self.lengths = norm, None  # in samples

    def forward(self, x):
        y, frames = x.float(), (self.lengths[:, None, None] - 10) // 5 + 1  # its first layer takes 10 samples, every 5
        real = (torch.arange(x.size(2), device=x.device) < frames).float()
        mean = (y * real).sum(2, keepdim=True) / frames
        spread = (((y - mean) * real) ** 2).sum(2, keepdim=True) / frames
        weight, bias = self.norm.weight.float()[:, None], self.norm.bias.float()[:, None]
        return ((y - mean) / (spread + self.norm.eps).sqrt() * weight + bias).to(x.dtype)


class _Recogniser:
    def __init__(self):
        self.model = _RECOGNISER.get_model(dl_kwargs={"model_dir": _RECOGNISER_FOLDER, "progress": False}).eval()
        self.on_card = (torch.cuda.is_available()
                        and torch.cuda.get_device_properties(0).total_memory > _ROOM_FOR_RECOGNISER)
        self.kind = torch.float16 if _HALF else torch.float32
        if not self.on_card:
            return
        first = self.model.feature_extractor.conv_layers[0]
        first.layer_norm = self.loudness = _OwnLoudness(first.layer_norm)
        self.model.to(self.kind).cuda()
        for halves in range(1, 2 * 5 + 1):  # to 5 s; a longer sentence waits
            self._on_card([torch.zeros(halves * _HALF_SECOND)])

    def __call__(self, sounds: list[torch.Tensor]) -> list[torch.Tensor]:
        """For each recording, how likely each letter is in each 20 ms of it."""
        with torch.inference_mode(), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if self.on_card and len(sounds) <= _AT_ONCE:
                return self._on_card(sounds)
            if self.on_card:
                return [found for sound in sounds for found in self._on_card([sound])]
            return list(_side_by_side.map(self._on_processor, sounds))

    def _on_card(self, sounds):
        length = max(map(len, sounds))
        length += -length % _HALF_SECOND
        batch = torch.zeros(_AT_ONCE, length)
        for row, sound in zip(batch, sounds):
            row[: len(sound)] = sound
        lengths = torch.tensor([len(sound) for sound in sounds] + [length] * (_AT_ONCE - len(sounds))).cuda()
        with torch.inference_mode():
            self.loudness.lengths = lengths
            likely, frames = self.model(batch.cuda().to(self.kind), lengths)
        likely, frames = torch.log_softmax(likely.float(), -1).cpu(), frames.tolist()
        return [one[:n] for one, n, _ in zip(likely, frames, sounds)]

    def _on_processor(self, sound):
        # For this thread only. In AMD's builds, which have no MKL, the threads get in
        # each other's way: a line took 1.5 s on eight of them and 0.14 s on one.
        torch.set_num_threads(1)
        with torch.inference_mode():
            return torch.log_softmax(self.model(sound[None])[0][0], -1)


_recogniser = functools.cache(_Recogniser)
_finder = concurrent.futures.ThreadPoolExecutor(1)  # one thread, as for _card
_side_by_side = concurrent.futures.ThreadPoolExecutor(8)


@APP.on_event("startup")
async def _load_recogniser() -> None:
    async def load():
        try:
            await asyncio.get_running_loop().run_in_executor(_finder, _recogniser)
        except Exception as error:  # no weights and no network: asked for again when needed
            print(f"gsv_api: no recogniser for bleeps: {error}")
    global _loading
    _loading = asyncio.create_task(load())


_loading: asyncio.Task | None = None


def _letters(wavs: list[bytes], text: str) -> list[list[list[tuple[str, float, float]]]]:
    """(letter, start, end) for every letter of every word of `text`, spoken in each of `wavs`."""
    sounds = []
    for wav in wavs:
        samples, rate = soundfile.read(BytesIO(wav), dtype="float32")
        sounds.append(torchaudio.functional.resample(torch.from_numpy(samples), rate, _RECOGNISER.sample_rate))
    words = re.findall(r"[a-z']+", text.lower())
    asked = torch.tensor([[_LETTERS[c] for c in "|".join(words).upper()]])
    return [_places(likely, asked, words, len(sound)) for likely, sound in zip(_recogniser()(sounds), sounds)]


def _places(likely, asked, words, samples):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        path, scores = torchaudio.functional.forced_align(likely[None], asked, blank=0)
        spans = torchaudio.functional.merge_tokens(path[0], scores[0], blank=0)
    frame = samples / len(likely) / _RECOGNISER.sample_rate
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
        wavs = [base64.b64decode(wav) for wav in request.wavs]
        return {"found": await asyncio.get_running_loop().run_in_executor(_finder, _letters, wavs, request.text)}
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "not found", "Exception": str(error)})


@APP.get("/voice")
async def voice(gpt: str, sovits: str):
    for path in (gpt, sovits):
        if not os.path.isfile(path):
            return JSONResponse(status_code=400, content={"message": f"no such weights: {path}"})
    try:
        async with lock:
            loaded = await _on_card(_use, gpt, sovits)
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "change of voice failed", "Exception": str(error)})
    return {"loaded": loaded, **_status()}


@APP.get("/voice/drop")
async def voice_drop(gpt: str, sovits: str):
    async with lock:
        dropped = await _on_card(_drop, (gpt, sovits))
    return {"dropped": dropped, **_status()}


@APP.get("/voices")
async def voices():
    return _status()


if __name__ == "__main__":
    uvicorn.run(app=APP, host=None if api_v2.host == "None" else api_v2.host, port=api_v2.port, workers=1)
