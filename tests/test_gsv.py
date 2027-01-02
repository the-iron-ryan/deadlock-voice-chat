"""Which voices are kept on the video card, and where trained weights are kept and loaded from:
    uv run python -m unittest discover tests"""
import contextlib
import io
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import deadlock_voice
from deadlock_voice import gsv
from deadlock_voice.gsv import VOICE_BYTES, VRAM_FLOOR, VRAM_HEADROOM, GsvServer

GIB = 2**30


class Answer:
    def __init__(self, status_code=200, loaded=True, **more):
        self.status_code, self.text, self.loaded, self.more = status_code, "no room", loaded, more

    def json(self):
        return {"loaded": self.loaded, **self.more}


class FakeApi:
    """Stands in for the synthesis server: remembers what was loaded and dropped.

    `free` is the card's free memory in GiB, which a dropped voice adds to.
    `refuse` says, load by load, whether to refuse it.
    """

    def __init__(self, free, refuse=()):
        self.on_card, self.dropped, self.free, self.refuse = [], [], free, list(refuse)
        self.parks = False  # whether it says that it parks voices in memory

    def get(self, url, params=None):
        if url.endswith("/voices"):
            return Answer(parks=self.parks)
        hero = params["gpt"].split("/")[-2]
        if url.endswith("/voice/drop"):
            self.dropped.append(hero)
            self.on_card.remove(hero)
            self.free["gib"] += VOICE_BYTES / GIB
            return Answer()
        if self.refuse and self.refuse.pop(0):
            return Answer(400)
        loaded = hero not in self.on_card
        if loaded:
            self.on_card.append(hero)
        return Answer(loaded=loaded)


def server(max_voices=12, free_gib=20.0, refuse=()):
    """A server already speaking as hero "a", on a 24 GiB card with `free_gib` free."""
    free = {"gib": free_gib}
    s = GsvServer(max_voices=max_voices)
    s.http = FakeApi(free, refuse)
    s.speaker, s.held_weights = "a", gsv.collections.OrderedDict(a=("/m/a/gpt.ckpt", "/m/a/sovits.pth"))
    s.http.on_card.append("a")
    s.weights = lambda hero: (f"/m/{hero}/gpt.ckpt", f"/m/{hero}/sovits.pth", True)
    patch = mock.patch.object(gsv, "vram_use", lambda: (int((24 - free["gib"]) * GIB), 24 * GIB))
    patch.start()
    return s, free, patch


class Held(unittest.TestCase):
    def test_a_voice_is_read_from_disk_once_and_swapped_to_after_that(self):
        s, _, patch = server()
        self.addCleanup(patch.stop)
        self.assertTrue(s.use("b"))
        self.assertFalse(s.use("a"))
        self.assertFalse(s.use("b"))
        self.assertEqual((s.held, s.http.dropped), (["a", "b"], []))

    def test_past_the_limit_the_voice_used_longest_ago_gives_way(self):
        s, _, patch = server(max_voices=3)
        self.addCleanup(patch.stop)
        for hero in "bca":      # a spoke last
            s.use(hero)
        s.use("d")
        self.assertEqual((s.http.dropped, s.held), (["b"], ["c", "a", "d"]))

    def test_one_voice_at_a_time_still_works(self):
        s, _, patch = server(max_voices=1)
        self.addCleanup(patch.stop)
        s.use("b")
        s.use("c")
        self.assertEqual((s.held, s.http.on_card), (["c"], ["c"]))

    def test_no_voice_is_loaded_into_the_last_of_the_cards_memory(self):
        s, free, patch = server()
        self.addCleanup(patch.stop)
        s.use("b")
        s.use("c")
        free["gib"] = (VOICE_BYTES + VRAM_HEADROOM) / GIB - 0.1
        self.assertFalse(s.has_room())
        s.use("d")              # has to be loaded: the one used longest ago makes room for it
        self.assertEqual((s.http.dropped, s.held), (["a"], ["b", "c", "d"]))

    def test_voices_are_let_go_when_the_game_has_filled_the_card(self):
        s, free, patch = server()
        self.addCleanup(patch.stop)
        for hero in "bcd":
            s.use(hero)
        free["gib"] = VRAM_FLOOR / GIB - 0.1
        s.use("c")              # already held, yet room is made; one voice less was enough
        self.assertEqual((s.http.dropped, s.held), (["a"], ["b", "d", "c"]))

    def test_if_a_voice_will_not_load_the_others_are_let_go_and_it_is_tried_again(self):
        s, _, patch = server(refuse=[False, False, True])
        self.addCleanup(patch.stop)
        s.use("b")
        s.use("c")
        s.use("d")              # refused once
        self.assertEqual((sorted(s.http.dropped), s.held), (["a", "b"], ["c", "d"]))


class Parked(unittest.TestCase):
    def test_the_server_says_whether_a_voice_that_leaves_the_card_is_parked(self):
        s, _, patch = server()
        self.addCleanup(patch.stop)
        self.assertFalse(s.parks())
        s.http.parks = True
        self.assertTrue(s.parks())

    def test_a_full_card_takes_another_voice_only_if_one_can_be_parked_for_it(self):
        s, free, patch = server(max_voices=2, free_gib=10.0)
        self.addCleanup(patch.stop)
        s.use("b")
        self.assertFalse(s.takes_another())
        s.http.parks = True
        self.assertTrue(s.takes_another())
        free["gib"] = (VRAM_HEADROOM - 1) / GIB  # the game has filled the card: parking one would not be enough
        self.assertFalse(s.takes_another())

    def test_beside_a_lone_speaker_the_new_voice_needs_room_of_its_own(self):
        s, free, patch = server(max_voices=1, free_gib=10.0)
        self.addCleanup(patch.stop)
        s.http.parks = True
        self.assertTrue(s.takes_another())
        free["gib"] = (VOICE_BYTES + VRAM_FLOOR - 1) / GIB
        self.assertFalse(s.takes_another())

    def test_a_server_that_does_not_answer_parks_nothing(self):
        s, _, patch = server()
        self.addCleanup(patch.stop)
        s.http.get = mock.Mock(side_effect=gsv.httpx.ConnectError("gone"))
        self.assertFalse(s.parks())


class Kept(unittest.TestCase):
    """models/<hero>/gpt.ckpt is the prosody half as the trainer left it, and is what a voice is loaded from."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.models = Path(folder.name) / "models"
        self.hero = self.models / "hero"
        self.trained = Path(folder.name) / "hero-e15.ckpt"
        self.trained.write_text("trained")
        patch = mock.patch.object(gsv, "MODELS_DIR", self.models)
        patch.start()
        self.addCleanup(patch.stop)

    def train(self, **options):
        """Run gsv.train with the engine and the labelling stood in for; gives what was called, in order."""
        called = []

        def stand_in(name, result=None):
            return lambda *args, **kwargs: (called.append(name), result)[1]

        def train_sovits(hero, epochs, batch_size):
            called.append("sovits")
            weights = self.trained.with_name("hero_e8_s100.pth")
            weights.write_text("timbre")
            return weights

        def train_gpt_fitting(hero, epochs, batch_size):
            # The long half is kept before this one starts, so that --gpt-only can finish a failed job.
            called.append("gpt after sovits.pth" if (self.hero / "sovits.pth").is_file() else "gpt")
            return self.trained

        prosody = types.SimpleNamespace(measure=stand_in("measure"), build_labels=stand_in("labels"))
        with tempfile.TemporaryDirectory() as dataset, \
                mock.patch.object(gsv, "dataset_dir", lambda hero: Path(dataset)), \
                mock.patch.object(deadlock_voice, "prosody", prosody, create=True), \
                mock.patch.object(gsv, "prepare", lambda hero, text_only=False: called.append(
                    "phonemes" if text_only else "prepare")), \
                mock.patch.object(gsv, "train_sovits", train_sovits), \
                mock.patch.object(gsv, "train_gpt_fitting", train_gpt_fitting), \
                mock.patch.object(gsv, "discard_checkpoints", lambda hero, half: called.append(f"discard {half}")), \
                mock.patch("builtins.print"):
            self.assertEqual(gsv.train("hero", **options), self.hero)
        return called

    def test_training_leaves_both_halves_in_the_heros_folder(self):
        called = self.train()
        self.assertEqual((self.hero / "gpt.ckpt").read_text(), "trained")
        self.assertEqual((self.hero / "sovits.pth").read_text(), "timbre")
        self.assertEqual(sorted(path.name for path in self.hero.iterdir()), ["gpt.ckpt", "sovits.pth"])
        self.assertEqual(called, ["measure", "labels", "prepare", "sovits", "discard s2", "gpt after sovits.pth",
                                  "discard s1"])

    def test_retraining_the_prosody_half_alone_replaces_it_and_keeps_the_other_half(self):
        self.hero.mkdir(parents=True)
        (self.hero / "gpt.ckpt").write_text("from last time")
        (self.hero / "sovits.pth").write_text("timbre from last time")
        called = self.train(gpt_only=True)
        self.assertEqual((self.hero / "gpt.ckpt").read_text(), "trained")
        self.assertEqual((self.hero / "sovits.pth").read_text(), "timbre from last time")
        self.assertEqual(called, ["measure", "labels", "phonemes", "gpt after sovits.pth", "discard s1"])

    def test_the_prosody_half_alone_needs_the_other_half_to_be_there(self):
        with self.assertRaises(SystemExit):
            self.train(gpt_only=True)
        self.assertFalse((self.hero / "gpt.ckpt").exists())

    def test_a_voice_from_before_keeps_loading_with_the_copy_that_was_kept_beside_it(self):
        self.hero.mkdir(parents=True)
        for name in ("gpt.ckpt", "gpt-trained.ckpt", "sovits.pth"):
            (self.hero / name).write_text(name)
        self.assertEqual(GsvServer.weights("hero"),
                         (str(self.hero / "gpt.ckpt"), str(self.hero / "sovits.pth"), True))
        self.assertEqual({path.name: path.read_text() for path in self.hero.iterdir()},
                         {name: name for name in ("gpt.ckpt", "gpt-trained.ckpt", "sovits.pth")})

    def test_a_hero_with_half_a_voice_speaks_with_the_base_model(self):
        self.hero.mkdir(parents=True)
        (self.hero / "sovits.pth").write_text("timbre")
        self.assertEqual(GsvServer.weights("hero"), (gsv.GPT_BASE, gsv.SOVITS_BASE, False))


class Settings(unittest.TestCase):
    def test_a_checkpoint_is_always_saved_at_the_last_epoch(self):
        self.assertEqual([gsv.save_every(epochs, 4) for epochs in (8, 12, 6, 3)], [4, 4, 6, 3])

    def test_sizes_in_the_settings_file_are_whole_bytes(self):
        self.assertEqual((VOICE_BYTES, VRAM_HEADROOM, VRAM_FLOOR, gsv.VRAM_RESERVE),
                         (858993459, 1610612736, 805306368, 2147483648))
        self.assertEqual(gsv.VRAM_FRACTION, "0.75")  # as the engine's processes read it

    def test_a_server_keeps_nothing_under_a_private_name(self):
        s, _, patch = server()
        self.addCleanup(patch.stop)
        s.use("b")
        self.assertEqual([name for name in vars(s) if name.startswith("_")], [])
        self.assertEqual((s.held, list(s.held_weights)), (["a", "b"], ["a", "b"]))

    def test_the_help_names_the_file_the_hero_table_is_in(self):
        with mock.patch("sys.argv", ["dlv-train", "--help"]), \
                contextlib.redirect_stdout(io.StringIO()) as printed, self.assertRaises(SystemExit):
            gsv.main()
        self.assertIn("config/heroes.yaml", printed.getvalue())
        self.assertNotIn("heroes.py", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
