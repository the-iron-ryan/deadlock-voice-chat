"""The add-on's build steps that need no game:  uv run python -m unittest discover tests"""
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

from deadlock_voice import addon

# The settings menu, cut down to what the slider is hung on.
MENU = """<root>
	<styles>
		<include src="s2r://panorama/styles/popups/popup_settings.vcss" />
	</styles>
	<snippets>
		<snippet name="SettingsSectionNavigationButton"><Panel /></snippet>
	</snippets>
	<PopupSettings>
		<PopupSettingsSettingsSubsection id="citadel_settings_volume">
			<PopupSettingsSettingsRow onmouseover="UIShowTextTooltipStyled( #music, SettingsMenuTooltip )">
				<CitadelSettingsSlider id="SoundMusicVolume" convar="snd_musicvolume" />
			</PopupSettingsSettingsRow>
			<PopupSettingsSettingsRow onmouseover="UIShowTextTooltipStyled( #voice, SettingsMenuTooltip )">
				<CitadelSettingsSlider id="SoundVoiceVolume" convar="snd_voipvolume" />
			</PopupSettingsSettingsRow>
		</PopupSettingsSettingsSubsection>
		<PopupSettingsSettingsSubsection id="citadel_settings_audio_output" />
	</PopupSettings>
</root>"""


class SettingsMenu(unittest.TestCase):
    def test_the_slider_is_the_last_row_of_the_volume_group_and_nothing_else_changes(self):
        hooked = addon.hook_settings(MENU)
        rows = ElementTree.fromstring(hooked).find(".//*[@id='citadel_settings_volume']")
        self.assertEqual([row[0].get("id") for row in rows], ["SoundMusicVolume", "SoundVoiceVolume", addon.SLIDER_ID])
        ours = rows[-1][0]
        self.assertEqual(ours.tag, "CitadelSettingsSlider")
        self.assertIsNone(ours.get("convar"))            # none of the game's settings is tied to it
        self.assertIn("dlv_settings.vts", hooked)
        # Taking out what was added gives the game's own layout back.
        plain = hooked.replace(addon.SETTINGS_SCRIPTS + "\n\t", "").replace("\n\t\t\t" + addon.VOLUME_SLIDER, "")
        self.assertEqual(plain, MENU)

    def test_the_tooltip_is_one_argument_of_its_event(self):
        tooltip = addon.VOLUME_SLIDER.split("UIShowTextTooltipStyled(")[1].split(", SettingsMenuTooltip")[0]
        self.assertNotRegex(tooltip, r"[,()'\"]")

    def test_what_is_added_goes_in_as_single_lines(self):
        # The files they are read from are laid out over several lines, with comments.
        for markup in (addon.CHAT_SCRIPTS, addon.SETTINGS_SCRIPTS, addon.VOLUME_SLIDER):
            self.assertNotRegex(markup, r"[\n\t]|<!--|> <|^\s|\s$")
            ElementTree.fromstring(markup)
        self.assertEqual(addon.hook_settings(MENU).count("\n"), MENU.count("\n") + 2)

    def test_a_menu_that_has_changed_is_refused(self):
        for changed in (MENU.replace('id="SoundVoiceVolume"', 'id="VoipVolume"'),
                        MENU.replace("<snippets>", "<scripts />\n\t<snippets>"),
                        addon.hook_settings(MENU)):
            with self.assertRaises(ValueError):
                addon.hook_settings(changed)


class Loudness(unittest.TestCase):
    def test_it_is_remembered_and_held_between_0_and_100(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(addon, "ADDON_DIR", Path(tmp)):
            self.assertEqual(addon.volume(), 50)         # never set: the default
            self.assertEqual(addon.set_volume(60), 60)
            self.assertEqual(addon.volume(), 60)
            self.assertEqual(addon.set_volume(250), 100)
            self.assertEqual(addon.set_volume(-5), 0)
            self.assertEqual(addon.volume(), 0)
            (Path(tmp) / "volume").write_text("loud")
            self.assertEqual(addon.volume(), 50)         # unreadable: the default


class Answer(unittest.TestCase):
    def test_the_picture_sent_back_is_as_wide_as_the_loudness_says(self):
        # dlv_settings.vts reads it back as (width - 16) / 4; tests/addon_settings.test.js has the other end.
        from deadlock_voice import server

        self.assertEqual([server.volume_width(v) for v in (0, 1, 40, 100)], [16, 20, 176, 416])
        picture = server.transparent_png(server.volume_width(40), 4)
        self.assertEqual(picture[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", picture[16:24]), (176, 4))
        rows = zlib.decompress(picture[picture.index(b"IDAT") + 4:picture.index(b"IEND") - 8])
        self.assertEqual(rows, (b"\0" + bytes(4 * 176)) * 4)      # every pixel clear: nothing of it shows


GAMEINFO = """"GameInfo"
{
\tFileSystem
\t{
\t\tSearchPaths
\t\t{
\t\t\tGame\t\t\t\tcitadel
\t\t\tGame\t\t\t\tcore
\t\t}
\t}
}
"""


class InTheGamesFolder(unittest.TestCase):
    """Installing and removing, in a stand-in for the game's folder: nothing of the real one is touched."""

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.game = self.folder / "citadel"
        self.game.mkdir()
        self.ours = self.folder / "ours"
        self.ours.mkdir()
        (self.ours / "dlv_chat.vpk").write_bytes(b"vpk")
        for name, value in (("ADDON_DIR", self.ours), ("VPK", self.ours / "dlv_chat.vpk"),
                            ("RECORD_FILE", self.ours / "installed.json")):
            self.enterContext(mock.patch.object(addon, name, value))
        self.enterContext(mock.patch.object(addon, "game_is_running", return_value=False))
        self.enterContext(mock.patch.object(addon, "game_build", return_value="1"))
        self.printed = self.enterContext(mock.patch("builtins.print"))

    def test_removing_after_the_addons_folder_was_deleted_by_hand(self):
        (self.game / "gameinfo.gi").write_text(GAMEINFO)
        addon.install(self.game)
        self.assertTrue((self.game / "addons/pak01_dir.vpk").is_file())
        (self.game / "addons/pak01_dir.vpk").unlink()
        (self.game / "addons").rmdir()
        addon.remove(self.game)
        self.assertFalse((self.ours / "installed.json").exists())
        self.assertEqual((self.game / "gameinfo.gi").read_text(), GAMEINFO)

    def stray(self, name: str, content: bytes) -> Path:
        (self.game / "addons").mkdir(exist_ok=True)
        path = self.game / "addons" / name
        path.write_bytes(content)
        return path

    def test_a_copy_left_by_another_install_of_the_mod_is_replaced_and_not_added_to(self):
        # As after the mod was installed anew in another folder: the old copy's token is not this install's.
        (self.game / "gameinfo.gi").write_text(GAMEINFO)
        self.stray("pak01_dir.vpk", b'..' + addon.BOOT_START.encode() + b'{"token": "old"};..')
        addon.install(self.game)
        self.assertEqual([vpk.name for vpk in (self.game / "addons").glob("*.vpk")], ["pak01_dir.vpk"])
        self.assertEqual((self.game / "addons/pak01_dir.vpk").read_bytes(), b"vpk")
        self.assertTrue(addon.read_record()["vpk"].endswith("pak01_dir.vpk"))

    def test_a_copy_left_beside_this_installs_own_is_removed(self):
        # As it stands after an install that did not know of the old copy yet.
        (self.game / "gameinfo.gi").write_text(GAMEINFO)
        someone = self.stray("pak01_dir.vpk", b"another mod")
        addon.install(self.game)                         # takes pak02
        someone.write_bytes(addon.BOOT_START.encode() + b'{"token": "old"};')
        self.stray("pak07_dir.vpk", addon.BOOT_START.encode() + b'{"token": "older"};')
        addon.install(self.game)
        self.assertEqual([vpk.name for vpk in (self.game / "addons").glob("*.vpk")], ["pak02_dir.vpk"])
        said = " ".join(str(call.args[0]) for call in self.printed.call_args_list)
        self.assertIn("Removed pak01_dir.vpk", said)
        self.assertIn("Removed pak07_dir.vpk", said)

    def test_another_mods_addon_is_left_alone_and_said(self):
        (self.game / "gameinfo.gi").write_text(GAMEINFO)
        self.stray("pak01_dir.vpk", b"another mod")
        addon.install(self.game)
        self.assertEqual(sorted(vpk.name for vpk in (self.game / "addons").glob("*.vpk")),
                         ["pak01_dir.vpk", "pak02_dir.vpk"])
        self.assertEqual((self.game / "addons/pak01_dir.vpk").read_bytes(), b"another mod")
        self.assertIn("Other add-ons are installed (pak01_dir.vpk)", self.printed.call_args_list[-1].args[0])

    def test_a_built_addon_is_known_as_this_one(self):
        self.assertTrue(addon.is_this_addon(self.stray("pak01_dir.vpk", b"\x00" + addon.BOOT_START.encode() + b"{}")))
        self.assertFalse(addon.is_this_addon(self.stray("pak02_dir.vpk", b"another mod")))
        self.assertFalse(addon.is_this_addon(self.game / "addons/pak03_dir.vpk"))  # not there

    def test_a_gameinfo_that_cannot_be_read_leaves_nothing_behind(self):
        (self.game / "gameinfo.gi").write_text('"GameInfo"\n{\n}\n')
        with self.assertRaises(SystemExit):
            addon.install(self.game)
        self.assertEqual(list((self.game / "addons").glob("*.vpk")), [])

    def test_a_damaged_install_record_is_not_taken_for_not_installed(self):
        (self.game / "gameinfo.gi").write_text(GAMEINFO)
        addon.install(self.game)
        whole = (self.ours / "installed.json").read_text()
        (self.ours / "installed.json").write_text(whole[:len(whole) // 2])      # cut short
        for step in (addon.read_record, lambda: addon.remove(self.game), lambda: addon.install(self.game),
                     lambda: addon.status(self.game)):
            with self.assertRaises(ValueError):
                step()
        # Nothing was removed and no second copy went in.
        self.assertEqual([vpk.name for vpk in (self.game / "addons").glob("*.vpk")], ["pak01_dir.vpk"])
        self.assertTrue((self.ours / "installed.json").is_file())

    def test_no_install_record_is_not_installed(self):
        self.assertEqual(addon.read_record(), {})
        self.assertFalse(addon.is_installed())
        addon.remove(self.game)                          # says so and changes nothing
        self.assertEqual(list(self.game.iterdir()), [])

    def test_status_says_what_was_built(self):
        (self.game / "gameinfo.gi").write_text(GAMEINFO)
        addon.status(self.game)
        self.assertIn(mock.call("Built: no"), self.printed.mock_calls)          # no build.json: not built
        (self.ours / "build.json").write_text('{"game_build": "1", "port": 5, "debug": false}')
        addon.status(self.game)
        self.assertTrue(any(str(call.args[0]).startswith("Built: " + str(addon.VPK)) for call in self.printed.mock_calls))
        (self.ours / "build.json").write_text('{"game_build": "1", "po')        # cut short
        with self.assertRaises(ValueError):
            addon.status(self.game)


if __name__ == "__main__":
    unittest.main()
