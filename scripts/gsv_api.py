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

The other differences cannot be heard and are explained where they are made:
the model for Chinese text is kept off the card, a voice is held without the
parts only training uses, upstream's tidying waits until the server is idle,
all work for the card is on one thread, most of the sound of several takes is
made at once, and on cards where that was tried the waveform is made in half
precision, or the whole voice is held in it where that is asked for
(docs/research.md, section 14).

All of this is done by replacing methods on upstream's objects as this file
is read from top to bottom, not by editing upstream's files, so the order of
the statements matters. It depends on how those objects are built, which
holds because engine.py pins the commit: when the pin moves, run `dlv-eval`
and read this file against the new api_v2.py and TTS.py.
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
from collections.abc import Callable, Iterator
from io import BytesIO
from typing import Any, TypeVar

import api_v2  # upstream: reads the arguments, loads the first voice, defines APP
import numpy as np
import psutil
import soundfile
import torch
import torchaudio
import uvicorn
from api_v2 import APP, pack_audio
from fastapi.responses import JSONResponse
from pydantic import BaseModel

Result = TypeVar("Result")
VoiceKey = tuple[str, str]  # the files of a voice's GPT weights and of its SoVITS weights
PromptCache = dict[str, Any]  # what upstream has worked out about one reference clip
LetterSpan = tuple[str, float, float]  # a letter, and the seconds at which it starts and ends

pipeline = api_v2.tts_pipeline
if os.environ.get("DLV_DEVICE") == "cuda" and not torch.cuda.is_available():
    # Upstream has carried on with the processor, many times too slow for a chat.
    raise SystemExit("PyTorch cannot use the graphics card. Is its driver installed and up to date?")
lock: asyncio.Lock = api_v2._tts_pipeline_lock

# Reference clips remembered per voice. A hero has three for its moods and a
# few more for sentences with its own words; each costs a few megabytes.
PROMPTS_PER_VOICE: int = 12
# The semantic tokens the GPT half writes come at this many a second of speech.
TOKENS_PER_SECOND: int = 25

EMPTY_PROMPT_CACHE: PromptCache = dict(pipeline.prompt_cache)


def blank_prompt() -> PromptCache:
    """Make a prompt cache that holds nothing about any reference clip yet."""
    return {**EMPTY_PROMPT_CACHE, "refer_spec": [], "aux_ref_audio_paths": []}


# The BERT model (1.2 GiB) is only run for Chinese text; English gets zeros
# in its place. Off the card it goes. It still works from there if asked.
pipeline.bert_model.to("cpu")
pipeline.text_preprocessor.device = "cpu"


def slim(vits: torch.nn.Module) -> None:
    """Drop what a SoVITS model carries for training only, leaving its output unchanged.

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


# AMD's convolution library prepares itself for every length of input it has not
# met since the start, which takes longer than the work: about 0.4 s for a
# sentence, and 0.03 s for the next one of the same length. So the sound half is
# given whole steps of this many frames (50 to a second), each of them met once
# after the start, and what is too much is cut off. Every voice is the same shape.
# The library remembers for each thread apart, so one thread does all the work.
FRAME_STEP: int = int(os.environ.get("DLV_FRAME_STEP", "32")) if torch.version.hip else 0
FRAME_STEPS: int = 13  # to 8 s; a longer sentence waits
card_thread = concurrent.futures.ThreadPoolExecutor(1)


async def run_on_card(work: Callable[..., Result], *args: Any) -> Result:
    """Run `work(*args)` on the one thread that does everything for the card."""
    return await asyncio.get_running_loop().run_in_executor(card_thread, functools.partial(work, *args))


def card_takes_half() -> bool:
    """Say whether convolutions may run in half precision, which is three times as fast.

    Only where it has been tried: the RX 7000 series.
    With PyTorch 2.8 it crashed even there, and NVIDIA's GTX 16 series is
    known for wrong results.
    """
    if not torch.version.hip or not torch.cuda.is_available():
        return False
    return getattr(torch.cuda.get_device_properties(0), "gcnArchName", "").startswith("gfx11")


HALF_PRECISION: bool = os.environ.get("DLV_HALF", "1") != "0" and card_takes_half()
# Whether a voice's two models are held whole in half precision, and not only the
# part that makes the waveform: a little over half the video memory for each voice,
# and other takes than full precision writes for the same seed.
HALF_VOICES: bool = HALF_PRECISION and os.environ.get("DLV_HALF_VOICES", "0") == "1"
if HALF_VOICES:
    # What upstream hands a voice's models (the text's features, the reference clip's
    # spectrogram) comes in this. Upstream's own `is_half` stays off: it would also
    # halve the models that listen to the reference clip, and the clip itself, which
    # moves the speaker embedding by 4% where this moves nothing (section 14).
    pipeline.precision = torch.float16
    pipeline.t2s_model.half()
    upstream_gpt: Callable[[str], None] = pipeline.init_t2s_weights

    def gpt_in_half(weights_path: str) -> None:
        """Load a GPT model as upstream does, then put it in half precision."""
        upstream_gpt(weights_path)
        pipeline.t2s_model.half()

    pipeline.init_t2s_weights = gpt_in_half


def hold_in_half(vits: torch.nn.Module) -> None:
    """Put a SoVITS model that upstream has just loaded in half precision where that is wanted.

    It is still handed full precision by the model that listens to the
    reference clip, and takes that too.
    """
    if not HALF_VOICES or hasattr(vits, "in_half"):
        return
    vits.half()
    latent = vits.extract_latent
    vits.extract_latent = lambda heard: latent(heard.half())
    vits.in_half = True


def work_in_steps(vits: torch.nn.Module) -> None:
    """Make a SoVITS model's sound half work on whole steps of `FRAME_STEP` frames, once for each model.

    Its flow and its decoder are given input made up to a whole number of
    steps and what they return is cut back to the length asked for, in full
    precision whatever the decoder runs in.
    """
    if not FRAME_STEP or hasattr(vits, "in_steps"):
        return
    vits.in_steps = True
    if HALF_PRECISION:
        vits.dec.half()
    flow, sound = vits.flow.forward, vits.dec.forward
    samples = math.prod(vits.upsample_rates)  # to a frame

    def longer(x: torch.Tensor) -> torch.Tensor:
        return torch.nn.functional.pad(x, (0, -x.size(2) % FRAME_STEP))

    def flow_in_steps(x: torch.Tensor, mask: torch.Tensor, g: torch.Tensor | None = None,
                      reverse: bool = False) -> Any:
        if not reverse:  # training
            return flow(x, mask, g=g, reverse=reverse)
        return flow(longer(x), longer(mask), g=g, reverse=True)[:, :, :x.size(2)]

    def sound_in_steps(x: torch.Tensor, g: torch.Tensor | None = None) -> torch.Tensor:
        kind = vits.dec.conv_pre.weight.dtype
        return sound(longer(x).to(kind), g=g.to(kind))[:, :, :x.size(2) * samples].float()

    vits.flow.forward, vits.dec.forward = flow_in_steps, sound_in_steps


def prepare(vits: torch.nn.Module) -> None:
    """Make a SoVITS model that upstream has just loaded as small and as quick as this server holds them."""
    slim(vits)
    hold_in_half(vits)
    work_in_steps(vits)


prepare(pipeline.vits_model)


def meet(step: int, takes: int) -> None:
    """Make `takes` takes of nothing, `step` steps long, so that the card has met that shape."""
    vits = pipeline.vits_model
    device = vits.dec.conv_pre.weight.device
    with torch.inference_mode():
        tokens = [torch.zeros(step * FRAME_STEP // 2, dtype=torch.long, device=device)] * takes
        kind = vits.dec.conv_pre.weight.dtype
        decode_all(vits, tokens, torch.zeros(1, PHONE_STEP, dtype=torch.long, device=device),
                   torch.zeros(1, pipeline.configs.filter_length // 2 + 1, 100, device=device, dtype=kind), 0.5, 1,
                   torch.zeros(1, 20480, device=device, dtype=kind))
    torch.cuda.synchronize()


async def meet_steps() -> None:
    """Meet every length, the likeliest first. A message that comes meanwhile waits for one of them at most."""
    started = time.perf_counter()
    for step in range(1, FRAME_STEPS + 1):
        await run_on_card(meet, step, 1)
    for step in range(1, 9):  # to 5 s; 3 takes are made of a sentence with commas, 4 of one with a bleep
        for takes in (4, 3):
            await run_on_card(meet, step, takes)
    print(f"gsv_api: has met every length after {time.perf_counter() - started:.1f} s", flush=True)


def moved(value: Any, place: Callable[[torch.Tensor], torch.Tensor], seen: dict[int, Any]) -> Any:
    """Give `value` with every tensor inside it put through `place`; a tensor met twice stays one tensor."""
    if id(value) in seen:
        return seen[id(value)]
    if isinstance(value, torch.Tensor):
        new = place(value)
    elif isinstance(value, (list, tuple)):
        new = type(value)(moved(item, place, seen) for item in value)
    elif isinstance(value, dict):
        new = {key: moved(item, place, seen) for key, item in value.items()}
    else:
        return value
    seen[id(value)] = new
    return new


class Voice:
    """One hero's two models, as the pipeline holds them while it is that hero's turn.

    Parameters
    ----------
    gpt, sovits : str
        The weights files the pipeline has just loaded.

    Attributes
    ----------
    files : dict[str, float]
        When each weights file was last changed, as it was when the file was read.
    prompts : collections.OrderedDict[tuple, PromptCache]
        What was worked out about each (reference clip, its text) used with
        this voice, the one used longest ago first.
    """

    def __init__(self, gpt: str, sovits: str) -> None:
        self.files: dict[str, float] = {path: os.path.getmtime(path) for path in (gpt, sovits)}
        self.prompts: collections.OrderedDict[tuple, PromptCache] = collections.OrderedDict()
        self.take()

    def take(self) -> None:
        """Remember what the pipeline has loaded now as this voice."""
        self.t2s_model, self.vits_model = pipeline.t2s_model, pipeline.vits_model
        self.accel, self.is_v2pro = pipeline.t2s_accel, pipeline.is_v2pro
        self.settings: dict[str, Any] = dict(vars(pipeline.configs))

    def give(self) -> None:
        """Make the pipeline speak as this voice."""
        pipeline.t2s_model, pipeline.vits_model = self.t2s_model, self.vits_model
        pipeline.t2s_accel, pipeline.is_v2pro = self.accel, self.is_v2pro
        vars(pipeline.configs).update(self.settings)

    def stale(self) -> bool:
        """Say whether a weights file has been replaced since it was read (a retrain, a download)."""
        return any(not os.path.isfile(path) or os.path.getmtime(path) != seen
                   for path, seen in self.files.items())

    def close(self) -> None:
        """Let go of the accelerator upstream made for this voice, if it made one."""
        if self.accel is not None:
            self.accel.close()
            self.accel = None

    def move(self, device: Any, place: Callable[[torch.Tensor], torch.Tensor]) -> None:
        """Move both models to `device`, and put what is known about each reference clip through `place`."""
        self.t2s_model.to(device)
        self.vits_model.to(device)
        seen: dict[int, Any] = {}
        self.prompts = collections.OrderedDict((key, moved(cache, place, seen))
                                               for key, cache in self.prompts.items())

    def park(self) -> None:
        """Take this voice off the card and keep it in the computer's own memory."""
        off_card: set[int] = set()  # what to put back: a clip's text features were never on the card

        def off(tensor: torch.Tensor) -> torch.Tensor:
            if not tensor.is_cuda:
                return tensor
            tensor = tensor.cpu()
            off_card.add(id(tensor))
            return tensor

        self.move("cpu", off)
        self.off_card = off_card

    def unpark(self) -> None:
        """Put this voice back on the card, or leave it parked, whole, if the card has no room."""
        device = pipeline.configs.device
        try:
            self.move(device, lambda tensor: tensor.to(device) if id(tensor) in self.off_card else tensor)
        except BaseException:
            self.park()
            raise


# A voice that leaves the card is parked in the computer's own memory, where
# it is whole and ready: putting it back is a copy, not a second or more of
# reading and unpacking two files. At most DLV_RAM_VOICES are parked (none
# unless that is set), and none that would leave the computer less than
# DLV_RAM_FLOOR_GIB of memory free: the game comes first.
RAM_VOICES: int = int(os.environ.get("DLV_RAM_VOICES", "0"))
RAM_FLOOR: int = int(float(os.environ.get("DLV_RAM_FLOOR_GIB", "4")) * 2**30)
PARKED_BYTES: int = int(0.6 * 2**30)  # what one parked voice takes, about

held_voices: dict[VoiceKey, Voice] = {}
parked_voices: collections.OrderedDict[VoiceKey, Voice] = collections.OrderedDict()  # parked longest ago first
current_voice: VoiceKey = (pipeline.configs.t2s_weights_path, pipeline.configs.vits_weights_path)
if all(os.path.isfile(path) for path in current_voice):
    held_voices[current_voice] = Voice(*current_voice)


def use_voice(gpt: str, sovits: str) -> bool:
    """Speak as these weights from now on.

    Returns
    -------
    bool
        True if the weights had to be read from disk.
    """
    global current_voice
    key = (gpt, sovits)
    if key in parked_voices and parked_voices[key].stale():
        del parked_voices[key]
    held = held_voices.get(key)
    if held is not None and held.stale():
        drop_voice(key, even_current=True, park=False)
        held = None
    if current_voice in held_voices:
        held_voices[current_voice].accel = pipeline.t2s_accel  # made lazily, on first use
    if held is None and key in parked_voices:
        started = time.perf_counter()
        parked_voices[key].unpark()
        held = held_voices[key] = parked_voices.pop(key)
        print(f"gsv_api: a parked voice is back on the card after {time.perf_counter() - started:.2f} s", flush=True)
        read = False
    else:
        read = held is None
    if held is not None:
        held.give()
    else:
        # Upstream closes the accelerator and replaces both models in place;
        # the voice that was current keeps its own through `held_voices`.
        pipeline.t2s_accel = None
        try:
            pipeline.init_t2s_weights(gpt)
            pipeline.init_vits_weights(sovits)
            prepare(pipeline.vits_model)
        except BaseException:  # no room on the card, say: stay the voice we were, whole
            if current_voice in held_voices:
                held_voices[current_voice].give()
            raise
        held_voices[key] = Voice(gpt, sovits)
        tidy_later()
    current_voice = key
    pipeline.prompt_cache = blank_prompt()
    return read


def ram_free() -> int:
    """Give the bytes of the computer's own memory that are free to use."""
    return psutil.virtual_memory().available


def can_park() -> bool:
    """Say whether the computer has the memory for one more parked voice."""
    return RAM_VOICES > 0 and ram_free() >= RAM_FLOOR + PARKED_BYTES


def drop_voice(key: VoiceKey, even_current: bool = False, park: bool = True) -> bool:
    """Take a held voice off the card and free its video memory, parking it if that is wanted and allowed.

    Returns
    -------
    bool
        False if the voice was not held, or is the current one and
        `even_current` was not given.
    """
    if key not in held_voices or (key == current_voice and not even_current):
        return False
    voice = held_voices.pop(key)
    voice.close()
    if park and key != current_voice and can_park():
        try:
            voice.park()
            parked_voices[key] = voice
        except Exception as error:  # no memory for it after all: forgotten, as without parking
            print(f"gsv_api: a voice could not be parked: {error}", flush=True)
    del voice  # or the tidying below would not free it
    # One at a time: memory a forgotten voice gives back does not show as free at once.
    if parked_voices and (len(parked_voices) > RAM_VOICES or ram_free() < RAM_FLOOR):
        parked_voices.popitem(last=False)
    upstream_tidy()  # now: the point of dropping a voice is to free its memory
    return True


# Upstream ends every request with a full garbage collection and hands
# PyTorch's spare video memory back to the driver, all before the audio is
# returned: a quarter of a second on each sentence. Here that waits until a
# few seconds have passed with nobody asking for anything.
TIDY_AFTER_SECONDS: float = 4.0
upstream_tidy: Callable[[], None] = pipeline.empty_cache
untidy_since: float | None = time.monotonic()  # start-up leaves the BERT model's place to hand back


def tidy_later() -> None:
    """Note that there is something to tidy, in place of upstream's tidying at once."""
    global untidy_since
    untidy_since = time.monotonic()


pipeline.empty_cache = tidy_later


async def tidy_when_idle() -> None:
    """Do upstream's tidying whenever nothing has been asked for in `TIDY_AFTER_SECONDS`."""
    global untidy_since
    while True:
        await asyncio.sleep(1.0)
        if untidy_since is not None and time.monotonic() - untidy_since > TIDY_AFTER_SECONDS and not lock.locked():
            async with lock:
                untidy_since = None
                await run_on_card(upstream_tidy)


meeting_task: asyncio.Task | None = None
tidying_task: asyncio.Task | None = None  # held here: the event loop itself keeps only a weak reference


@APP.on_event("startup")
async def start_tidying() -> None:
    """Start the tidying and, on an AMD card, the meeting of every length, behind the server."""
    global tidying_task
    tidying_task = asyncio.create_task(tidy_when_idle())
    if FRAME_STEP:
        global meeting_task
        meeting_task = asyncio.create_task(meet_steps())


def video_memory() -> dict[str, int]:
    """Give the bytes of video memory PyTorch uses, has taken, and the card has free; nothing without a card."""
    if not torch.cuda.is_available():
        return {}
    return {"allocated": torch.cuda.memory_allocated(), "reserved": torch.cuda.memory_reserved(),
            "free": torch.cuda.mem_get_info()[0]}


def status() -> dict[str, Any]:
    """Give what `/voices` answers: the current voice, the held and the parked ones, their clips, the memory."""
    return {
        "current": list(current_voice),
        "held": [list(key) for key in held_voices],
        "parked": [list(key) for key in parked_voices],
        "ram_free": ram_free(),
        "half_voices": HALF_VOICES,
        "parks": can_park() and len(parked_voices) < RAM_VOICES,  # without another being forgotten for it
        "references": {key[0]: len(voice.prompts) for key, voice in held_voices.items()},
        **video_memory(),
    }


# What upstream works out about a reference clip (its semantic tokens, its
# spectrogram, its text's phonemes) lives in `pipeline.prompt_cache`, one clip
# at a time. Give each run the cache of its own (voice, clip) instead.
upstream_run: Callable[[dict[str, Any]], Iterator[tuple[int, np.ndarray]]] = pipeline.run


def run_with_own_prompt(inputs: dict[str, Any]) -> Iterator[tuple[int, np.ndarray]]:
    """Run upstream's synthesis with the prompt cache of the current voice and this reference clip."""
    written_tokens.clear()
    voice = held_voices.get(current_voice)
    if voice is None:
        yield from upstream_run(inputs)
        return
    key = (inputs.get("ref_audio_path"), inputs.get("prompt_text"))
    cache = voice.prompts.pop(key, None) or blank_prompt()
    pipeline.prompt_cache = cache
    try:
        yield from upstream_run(inputs)
    finally:
        # (`finally`, because the caller stops listening after the first result.)
        # Kept only when complete: a run that failed leaves it half filled.
        if cache["ref_audio_path"] == key[0] and cache["phones"] is not None:
            voice.prompts[key] = cache
            while len(voice.prompts) > PROMPTS_PER_VOICE:
                voice.prompts.popitem(last=False)
        if pipeline.vits_model is not voice.vits_model:  # upstream reloads both models after a failure
            prepare(pipeline.vits_model)
            voice.take()


pipeline.run = run_with_own_prompt


# A v2Pro voice also takes a speaker embedding of the reference clip, which
# upstream computes afresh for every sentence. It depends only on the clip.
if getattr(pipeline, "sv_model", None) is not None:
    upstream_embedding: Callable[[torch.Tensor], torch.Tensor] = pipeline.sv_model.compute_embedding3

    def clip_embedding(wav: torch.Tensor) -> torch.Tensor:
        """Give the speaker embedding of the reference clip, worked out once for each clip.

        It is worked out in full precision and handed on in the voice's own.
        """
        cache = pipeline.prompt_cache
        if cache.get("dlv_embedding_of") is not wav:
            cache["dlv_embedding"], cache["dlv_embedding_of"] = upstream_embedding(wav).to(pipeline.precision), wav
        return cache["dlv_embedding"]

    pipeline.sv_model.compute_embedding3 = clip_embedding


# Several takes of one sentence: the text is prepared once and handed to the
# GPT half that many times as one batch. Each row is sampled on its own, so
# the takes differ just as separate requests would.
copies: int = 1
fragment_lengths: list[int] = []  # the samples of each take in what upstream returns, the pause after it included
upstream_preprocess: Callable[..., list] = pipeline.text_preprocessor.preprocess
upstream_postprocess: Callable[..., tuple[int, np.ndarray]] = pipeline.audio_postprocess


def preprocess_copies(*args: Any, **kwargs: Any) -> list:
    """Prepare the text as upstream does, and give it `copies` times over."""
    return upstream_preprocess(*args, **kwargs) * copies


def postprocess_noting_lengths(audio: list[list[torch.Tensor]], sr: int, batch_index_list: list | None = None,
                               speed_factor: float = 1.0, split_bucket: bool = True,
                               fragment_interval: float = 0.3,
                               super_sampling: bool = False) -> tuple[int, np.ndarray]:
    """Join the fragments as upstream does, noting how long each is so that the takes can be cut apart again."""
    padding = int(pipeline.configs.sampling_rate * fragment_interval) if fragment_interval > 0 else 0
    fragment_lengths[:] = [int(fragment.shape[0]) + padding for batch in audio for fragment in batch]
    return upstream_postprocess(audio, sr, batch_index_list, speed_factor, split_bucket,
                                fragment_interval, super_sampling)


pipeline.text_preprocessor.preprocess = preprocess_copies
pipeline.audio_postprocess = postprocess_noting_lengths


class EachOnItsOwn(float):
    """A speed that upstream neither takes for exactly 1 nor for anything else.

    Given several sentences at speed 1, upstream's decoder joins their tokens
    and decodes them as one long utterance, then cuts the audio by length.
    Takes of the same sentence should each be decoded alone, exactly as a
    single request is. Upstream does that when `speed_factor == 1.0` is false,
    and then stretches the speech unless `speed != 1` is false too.
    """

    def __eq__(self, other: object) -> bool:
        return False

    def __ne__(self, other: object) -> bool:
        return False

    __hash__ = float.__hash__


# Upstream makes the sound of one take after another. Only the last part of that,
# the waveform, keeps the card busy; the parts before it are many small jobs that
# take as long for one take as for four. Those are done for all takes at once.
PHONE_STEP: int = 16  # the text too is made up to a multiple of this, for fewer lengths
written_tokens: list[torch.Tensor] = []  # the tokens of each take, as the GPT half wrote them
spoken_takes: list[torch.Tensor] = []  # the sound of each take that has not been handed to upstream yet
t2s_class: type = type(pipeline.t2s_model.model)
upstream_write: Callable[..., tuple[list[torch.Tensor], list[int]]] = t2s_class.infer_panel_batch_infer


def write_noting_tokens(self: Any, *args: Any, **kwargs: Any) -> tuple[list[torch.Tensor], list[int]]:
    """Write the tokens as upstream's GPT half does, keeping those of each take for `decode`."""
    tokens, counts = upstream_write(self, *args, **kwargs)
    written_tokens[:] = [t[-n:] for t, n in zip(tokens, counts)]
    spoken_takes.clear()
    return tokens, counts


t2s_class.infer_panel_batch_infer = write_noting_tokens
vits_class: type = type(pipeline.vits_model)
upstream_decode: Callable[..., torch.Tensor] = vits_class.decode


@torch.no_grad()
def decode(self: Any, codes: torch.Tensor, text: torch.Tensor, refer: list[torch.Tensor],
           noise_scale: float = 0.5, speed: float = 1, sv_emb: list[torch.Tensor] | None = None) -> torch.Tensor:
    """Give the sound of the next take, having made the sound of all takes when asked for the first.

    Anything but the takes of a v2Pro voice with one reference clip is left to upstream's own `decode`.
    """
    if len(written_tokens) != copies or len(refer) != 1 or not self.is_v2pro:
        return upstream_decode(self, codes, text, refer, noise_scale, speed, sv_emb)
    if not spoken_takes:
        spoken_takes.extend(decode_all(self, written_tokens, text, refer[0], noise_scale, speed, sv_emb[0]))
    return spoken_takes.pop(0)


def decode_all(vits: Any, written: list[torch.Tensor], text: torch.Tensor, refer: torch.Tensor,
               noise_scale: float, speed: float, sv_emb: torch.Tensor) -> list[torch.Tensor]:
    """Do what upstream's `decode` does, for several takes of one text and one reference clip."""
    pad, speed, device, phones = torch.nn.functional.pad, float(speed), text.device, text.size(1)
    text = pad(text, (0, -phones % PHONE_STEP))
    ge = vits.ref_enc(refer[:, :704], torch.ones_like(refer[:, :1]))
    ge = vits.prelu(ge + vits.sv_emb(sv_emb).unsqueeze(-1))
    counts = [len(tokens) for tokens in written]
    takes, longest = len(written), max(counts)
    longest += -longest % 16  # few lengths, for the reason given at FRAME_STEP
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


vits_class.decode = decode


def several_takes(request: dict[str, Any], takes: int, max_seconds: float | None) -> tuple[int, list[np.ndarray]]:
    """Run one request for `takes` attempts at its sentence.

    Returns
    -------
    tuple[int, list[np.ndarray]]
        The sample rate and the samples of each take.

    Raises
    ------
    RuntimeError
        If upstream did not return the sound of that many takes.
    """
    global copies
    speed = float(request.get("speed_factor") or 1.0)
    if takes > 1 and speed == 1.0:
        request["speed_factor"] = EachOnItsOwn(1.0)
    request.update(batch_size=takes, split_bucket=False, parallel_infer=True,
                   streaming_mode=False, return_fragment=False)
    usual_limit = pipeline.configs.max_sec
    if max_seconds:
        # Upstream stops at `hz * max_sec` tokens.
        tokens = max(TOKENS_PER_SECOND, max_seconds * speed * TOKENS_PER_SECOND)
        pipeline.configs.max_sec = tokens / pipeline.configs.hz
    copies = takes
    fragment_lengths.clear()
    try:
        generator = pipeline.run(request)
        try:
            rate, audio = next(generator)
        finally:
            generator.close()
    finally:
        copies = 1
        pipeline.configs.max_sec = usual_limit
    if len(fragment_lengths) != takes or sum(fragment_lengths) != len(audio):
        raise RuntimeError("synthesis failed (see the GPT-SoVITS log)")
    cut, start = [], 0
    for length in fragment_lengths:
        cut.append(audio[start:start + length])
        start += length
    return rate, cut


class TakesRequest(api_v2.TTS_Request):
    """A `/tts` request with the number of takes wanted and the longest a take may run."""

    takes: int = 1
    max_seconds: float | None = None


# `response_model=None` on every route keeps FastAPI from reading the return types as a model to check answers by.
@APP.post("/takes", response_model=None)
async def takes(request: TakesRequest) -> JSONResponse | dict[str, list[str]]:
    """Answer with one to eight takes of a sentence, each a wav file in base64."""
    fields = request.dict()
    count = max(1, min(8, fields.pop("takes")))
    max_seconds = fields.pop("max_seconds")
    problem = api_v2.check_params(fields)
    if problem is not None:
        return problem
    try:
        async with lock:
            rate, cut = await run_on_card(several_takes, fields, count, max_seconds)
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
RECOGNISER_BUNDLE = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
RECOGNISER_FOLDER: str = os.path.join("GPT_SoVITS", "pretrained_models")
LETTER_IDS: dict[str, int] = {letter: n for n, letter in enumerate(RECOGNISER_BUNDLE.get_labels())}
# With less video memory than this a card has none to spare for it.
RECOGNISER_MIN_VRAM_BYTES: int = 10 * 2**30
HALF_SECOND_SAMPLES: int = RECOGNISER_BUNDLE.sample_rate // 2
# Takes are made up to a whole number of half seconds, and to this many, so that
# the card meets few shapes (see FRAME_STEP).
TAKES_AT_ONCE: int = 4


class OwnLoudness(torch.nn.Module):
    """The recogniser's first normalisation, which is over a whole recording, for recordings of unequal length.

    Upstream's would count the silence that makes them equal, and the letters
    would be found in other places: one in four by 20 ms or more.

    Attributes
    ----------
    norm : torch.nn.Module
        The normalisation this one stands in for, whose weights it uses.
    lengths : torch.Tensor or None
        The samples in each recording of the next batch, set before each call.
    """

    def __init__(self, norm: torch.nn.Module) -> None:
        super().__init__()
        self.norm = norm
        self.lengths: torch.Tensor | None = None

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Normalise each recording over its own frames only."""
        y, frames = x.float(), (self.lengths[:, None, None] - 10) // 5 + 1  # its first layer takes 10 samples, every 5
        real = (torch.arange(x.size(2), device=x.device) < frames).float()
        mean = (y * real).sum(2, keepdim=True) / frames
        spread = (((y - mean) * real) ** 2).sum(2, keepdim=True) / frames
        weight, bias = self.norm.weight.float()[:, None], self.norm.bias.float()[:, None]
        return ((y - mean) / (spread + self.norm.eps).sqrt() * weight + bias).to(x.dtype)


class Recogniser:
    """The speech recogniser that finds the letters, on the card where it has room and on the processor otherwise.

    Attributes
    ----------
    on_card : bool
        Whether the model is on the graphics card.
    kind : torch.dtype
        The precision it runs in there.
    """

    def __init__(self) -> None:
        self.model = RECOGNISER_BUNDLE.get_model(
            dl_kwargs={"model_dir": RECOGNISER_FOLDER, "progress": False}).eval()
        self.on_card: bool = (torch.cuda.is_available()
                              and torch.cuda.get_device_properties(0).total_memory > RECOGNISER_MIN_VRAM_BYTES)
        self.kind: torch.dtype = torch.float16 if HALF_PRECISION else torch.float32
        if not self.on_card:
            return
        first = self.model.feature_extractor.conv_layers[0]
        first.layer_norm = self.loudness = OwnLoudness(first.layer_norm)
        self.model.to(self.kind).cuda()
        for halves in range(1, 2 * 5 + 1):  # to 5 s; a longer sentence waits
            self.heard_on_card([torch.zeros(halves * HALF_SECOND_SAMPLES)])

    def __call__(self, sounds: list[torch.Tensor]) -> list[torch.Tensor]:
        """For each recording, how likely each letter is in each 20 ms of it."""
        with torch.inference_mode(), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if self.on_card and len(sounds) <= TAKES_AT_ONCE:
                return self.heard_on_card(sounds)
            if self.on_card:
                return [found for sound in sounds for found in self.heard_on_card([sound])]
            return list(processor_threads.map(self.heard_on_processor, sounds))

    def heard_on_card(self, sounds: list[torch.Tensor]) -> list[torch.Tensor]:
        """Hear up to `TAKES_AT_ONCE` recordings as one batch on the card."""
        length = max(map(len, sounds))
        length += -length % HALF_SECOND_SAMPLES
        batch = torch.zeros(TAKES_AT_ONCE, length)
        for row, sound in zip(batch, sounds):
            row[: len(sound)] = sound
        lengths = torch.tensor([len(sound) for sound in sounds] + [length] * (TAKES_AT_ONCE - len(sounds))).cuda()
        with torch.inference_mode():
            self.loudness.lengths = lengths
            likely, frames = self.model(batch.cuda().to(self.kind), lengths)
        likely, frames = torch.log_softmax(likely.float(), -1).cpu(), frames.tolist()
        return [one[:n] for one, n, _ in zip(likely, frames, sounds)]

    def heard_on_processor(self, sound: torch.Tensor) -> torch.Tensor:
        """Hear one recording on the processor."""
        # For this thread only. In AMD's builds, which have no MKL, the threads get in
        # each other's way: a line took 1.5 s on eight of them and 0.14 s on one.
        torch.set_num_threads(1)
        with torch.inference_mode():
            return torch.log_softmax(self.model(sound[None])[0][0], -1)


shared_recogniser: Callable[[], Recogniser] = functools.cache(Recogniser)
finder_thread = concurrent.futures.ThreadPoolExecutor(1)  # one thread, as for card_thread
processor_threads = concurrent.futures.ThreadPoolExecutor(8)


@APP.on_event("startup")
async def load_recogniser() -> None:
    """Load the recogniser behind the server, so that the first bleep does not wait for it."""
    async def load() -> None:
        try:
            await asyncio.get_running_loop().run_in_executor(finder_thread, shared_recogniser)
        except Exception as error:  # no weights and no network: asked for again when needed
            print(f"gsv_api: no recogniser for bleeps: {error}")
    global loading_task
    loading_task = asyncio.create_task(load())


loading_task: asyncio.Task | None = None


def find_letters(wavs: list[bytes], text: str) -> list[list[list[LetterSpan]]]:
    """Find every letter of every word of `text` in each of `wavs`, recordings of it being spoken.

    Returns
    -------
    list[list[list[LetterSpan]]]
        For each recording, for each word, the (letter, start, end) of each
        of its letters, in seconds.
    """
    sounds = []
    for wav in wavs:
        samples, rate = soundfile.read(BytesIO(wav), dtype="float32")
        sounds.append(torchaudio.functional.resample(torch.from_numpy(samples), rate, RECOGNISER_BUNDLE.sample_rate))
    words = re.findall(r"[a-z']+", text.lower())
    asked = torch.tensor([[LETTER_IDS[c] for c in "|".join(words).upper()]])
    return [letter_places(likely, asked, words, len(sound))
            for likely, sound in zip(shared_recogniser()(sounds), sounds)]


def letter_places(likely: torch.Tensor, asked: torch.Tensor, words: list[str],
                  samples: int) -> list[list[LetterSpan]]:
    """Lay the letters asked for along one recording, where the recogniser finds each likeliest."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        path, scores = torchaudio.functional.forced_align(likely[None], asked, blank=0)
        spans = torchaudio.functional.merge_tokens(path[0], scores[0], blank=0)
    frame = samples / len(likely) / RECOGNISER_BUNDLE.sample_rate
    found, at = [], 0
    for word in words:
        found.append([(c, s.start * frame, s.end * frame) for c, s in zip(word, spans[at: at + len(word)])])
        at += len(word) + 1  # and the "|" between two words
    return found


class LettersRequest(BaseModel):
    """A text and recordings of it, each a wav file in base64."""

    text: str
    wavs: list[str]


@APP.post("/letters", response_model=None)
async def letters(request: LettersRequest) -> JSONResponse | dict[str, list[list[list[LetterSpan]]]]:
    """Answer with where each letter of the text is in each recording."""
    try:
        wavs = [base64.b64decode(wav) for wav in request.wavs]
        found = await asyncio.get_running_loop().run_in_executor(finder_thread, find_letters, wavs, request.text)
        return {"found": found}
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "not found", "Exception": str(error)})


@APP.get("/voice", response_model=None)
async def voice(gpt: str, sovits: str) -> JSONResponse | dict[str, Any]:
    """Speak as these weights from now on, and answer with whether they had to be read from disk."""
    for path in (gpt, sovits):
        if not os.path.isfile(path):
            return JSONResponse(status_code=400, content={"message": f"no such weights: {path}"})
    try:
        async with lock:
            loaded = await run_on_card(use_voice, gpt, sovits)
    except Exception as error:
        return JSONResponse(status_code=400, content={"message": "change of voice failed", "Exception": str(error)})
    return {"loaded": loaded, **status()}


@APP.get("/voice/drop", response_model=None)
async def voice_drop(gpt: str, sovits: str) -> dict[str, Any]:
    """Let go of a held voice that is not the current one."""
    async with lock:
        dropped = await run_on_card(drop_voice, (gpt, sovits))
    return {"dropped": dropped, **status()}


@APP.get("/voices", response_model=None)
async def voices() -> dict[str, Any]:
    """Answer with what is held and the video memory PyTorch has taken."""
    return status()


if __name__ == "__main__":
    uvicorn.run(app=APP, host=None if api_v2.host == "None" else api_v2.host, port=api_v2.port, workers=1)
