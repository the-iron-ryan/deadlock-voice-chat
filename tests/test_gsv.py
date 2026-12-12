"""Which voices are kept on the video card:  uv run python -m unittest discover tests"""
import unittest
from unittest import mock

from deadlock_voice import gsv
from deadlock_voice.gsv import VOICE_BYTES, VRAM_FLOOR, VRAM_HEADROOM, GsvServer

GIB = 2**30


class Answer:
    def __init__(self, status_code=200, loaded=True):
        self.status_code, self.text, self._loaded = status_code, "no room", loaded

    def json(self):
        return {"loaded": self._loaded}


class FakeApi:
    """Stands in for the synthesis server: remembers what was loaded and dropped.

    `free` is the card's free memory in GiB, which a dropped voice adds to.
    `refuse` says, load by load, whether to refuse it.
    """

    def __init__(self, free, refuse=()):
        self.on_card, self.dropped, self.free, self.refuse = [], [], free, list(refuse)

    def get(self, url, params=None):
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
    s._http = FakeApi(free, refuse)
    s._hero, s._held = "a", gsv.collections.OrderedDict(a=("/m/a/gpt.ckpt", "/m/a/sovits.pth"))
    s._http.on_card.append("a")
    s.weights = lambda hero: (f"/m/{hero}/gpt.ckpt", f"/m/{hero}/sovits.pth", True)
    patch = mock.patch.object(gsv, "_vram", lambda: (int((24 - free["gib"]) * GIB), 24 * GIB))
    patch.start()
    return s, free, patch


class Held(unittest.TestCase):
    def test_a_voice_is_read_from_disk_once_and_swapped_to_after_that(self):
        s, _, patch = server()
        self.addCleanup(patch.stop)
        self.assertTrue(s.use("b"))
        self.assertFalse(s.use("a"))
        self.assertFalse(s.use("b"))
        self.assertEqual((s.held, s._http.dropped), (["a", "b"], []))

    def test_past_the_limit_the_voice_used_longest_ago_gives_way(self):
        s, _, patch = server(max_voices=3)
        self.addCleanup(patch.stop)
        for hero in "bca":      # a spoke last
            s.use(hero)
        s.use("d")
        self.assertEqual((s._http.dropped, s.held), (["b"], ["c", "a", "d"]))

    def test_one_voice_at_a_time_still_works(self):
        s, _, patch = server(max_voices=1)
        self.addCleanup(patch.stop)
        s.use("b")
        s.use("c")
        self.assertEqual((s.held, s._http.on_card), (["c"], ["c"]))

    def test_no_voice_is_loaded_into_the_last_of_the_cards_memory(self):
        s, free, patch = server()
        self.addCleanup(patch.stop)
        s.use("b")
        s.use("c")
        free["gib"] = (VOICE_BYTES + VRAM_HEADROOM) / GIB - 0.1
        self.assertFalse(s.has_room())
        s.use("d")              # has to be loaded: the one used longest ago makes room for it
        self.assertEqual((s._http.dropped, s.held), (["a"], ["b", "c", "d"]))

    def test_voices_are_let_go_when_the_game_has_filled_the_card(self):
        s, free, patch = server()
        self.addCleanup(patch.stop)
        for hero in "bcd":
            s.use(hero)
        free["gib"] = VRAM_FLOOR / GIB - 0.1
        s.use("c")              # already held, yet room is made; one voice less was enough
        self.assertEqual((s._http.dropped, s.held), (["a"], ["b", "d", "c"]))

    def test_if_a_voice_will_not_load_the_others_are_let_go_and_it_is_tried_again(self):
        s, _, patch = server(refuse=[False, False, True])
        self.addCleanup(patch.stop)
        s.use("b")
        s.use("c")
        s.use("d")              # refused once
        self.assertEqual((sorted(s._http.dropped), s.held), (["a", "b"], ["c", "d"]))


if __name__ == "__main__":
    unittest.main()
