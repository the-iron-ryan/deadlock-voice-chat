"""Reading a hero's dataset when a file is missing or damaged:  uv run python -m unittest discover -s tests"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from deadlock_voice import dataset, prosody

ROW = {"id": "c1", "wav": "c1.wav", "text": "Get out, now!", "category": "x", "duration_s": 1.0}
MEASUREMENT = {"id": "c1", "norm_text": "get out now", "words": []}
LABELS = {"c1": {"text": "Get out now!", "arousal": 1.2}}
DELIVERY = {"c1": {"marks": None, "arousal": 0.5}}
CUT_SHORT = '{"c1": {"te'


class MadeUpDataset(unittest.TestCase):
    """Every file is written to a scratch folder that stands in for data/ and models/."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name, value in (("DATA_DIR", self.root / "data"), ("MODELS_DIR", self.root / "models"),
                            ("GAME_TERMS_FILE", self.root / "data" / "game_terms.json")):
            patched = mock.patch.object(dataset, name, value)
            patched.start()
            self.addCleanup(patched.stop)
        self.clips = dataset.dataset_dir("haze")
        self.clips.mkdir(parents=True)
        self.delivery = self.root / "models" / "haze" / "delivery.json"
        self.delivery.parent.mkdir(parents=True)
        (self.clips / "manifest.jsonl").write_text(json.dumps(ROW) + "\n", encoding="utf-8")


class Manifest(MadeUpDataset):
    def loaded(self):
        return [(clip["tts_text"], clip["arousal"]) for clip in dataset.load_manifest("haze")]

    def test_a_hero_with_no_measurements_keeps_the_subtitle(self):
        self.assertEqual(self.loaded(), [("Get out, now!", None)])

    def test_labels_made_here_win_over_the_delivery_that_came_with_a_download(self):
        self.delivery.write_text(json.dumps(DELIVERY), encoding="utf-8")
        self.assertEqual(self.loaded(), [("Get out, now!", 0.5)])
        (self.clips / "labels.json").write_text(json.dumps(LABELS), encoding="utf-8")
        self.assertEqual(self.loaded(), [("Get out now!", 1.2)])

    def test_damaged_labels_are_an_error_and_not_unlabelled_text(self):
        (self.clips / "labels.json").write_text(CUT_SHORT, encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            dataset.load_manifest("haze")

    def test_a_damaged_delivery_is_an_error_and_not_unlabelled_text(self):
        self.delivery.write_text(CUT_SHORT, encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            dataset.load_manifest("haze")

    def test_a_missing_manifest_says_what_to_run(self):
        (self.clips / "manifest.jsonl").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "dlv-extract --hero haze"):
            dataset.load_manifest("haze")


class Sounds(MadeUpDataset):
    def test_a_hero_with_no_wordless_clips_has_none(self):
        self.assertEqual(dataset.load_sounds("haze"), {})

    def test_sounds_are_read_by_id_with_their_wav_in_the_dataset(self):
        row = {"id": "s1", "wav": "s1.wav", "sound": "laughs"}
        (self.clips / "sounds.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        self.assertEqual(dataset.load_sounds("haze"), {"s1": {**row, "wav": self.clips / "s1.wav"}})

    def test_a_damaged_list_of_sounds_is_an_error(self):
        (self.clips / "sounds.jsonl").write_text('{"id": "s1", "wa', encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            dataset.load_sounds("haze")


class GameTerms(MadeUpDataset):
    def test_no_file_means_no_terms(self):
        self.assertEqual((dataset.load_game_terms(), dataset.load_cast_counts()), (set(), {}))

    def test_a_damaged_file_is_an_error(self):
        dataset.GAME_TERMS_FILE.write_text('{"heroes": {"a"', encoding="utf-8")
        for load in (dataset.load_game_terms, dataset.load_cast_counts):
            with self.assertRaises(json.JSONDecodeError):
                load()


class Delivery(MadeUpDataset):
    """`weights.refresh_delivery` writes what `build_delivery` returns over a voice's delivery.json."""

    def write(self, labels: str | None, measurements: str | None):
        if labels is not None:
            (self.clips / "labels.json").write_text(labels, encoding="utf-8")
        if measurements is not None:
            (self.clips / "prosody.jsonl").write_text(measurements, encoding="utf-8")

    def test_it_is_the_labels_without_their_words(self):
        self.write(json.dumps(LABELS), json.dumps(MEASUREMENT) + "\n")
        self.assertEqual(prosody.build_delivery("haze"), {"c1": {"marks": None, "arousal": 1.2}})

    def test_missing_measurements_are_an_error(self):
        self.write(json.dumps(LABELS), None)
        with self.assertRaises(FileNotFoundError):
            prosody.build_delivery("haze")
        with self.assertRaises(FileNotFoundError):
            prosody.profile("haze")

    def test_missing_labels_are_an_error(self):
        self.write(None, json.dumps(MEASUREMENT) + "\n")
        with self.assertRaises(FileNotFoundError):
            prosody.load_labels("haze")
        with self.assertRaises(FileNotFoundError):
            prosody.build_delivery("haze")

    def test_damaged_labels_are_an_error(self):
        self.write(CUT_SHORT, json.dumps(MEASUREMENT) + "\n")
        with self.assertRaises(json.JSONDecodeError):
            prosody.build_delivery("haze")

    def test_damaged_measurements_are_an_error(self):
        self.write(json.dumps(LABELS), '{"id": "c1", "no')
        with self.assertRaises(json.JSONDecodeError):
            prosody.build_delivery("haze")


if __name__ == "__main__":
    unittest.main()
