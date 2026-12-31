"""Constants for Zapny Talk to Me."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "zapny_talk_to_me"
NAME: Final = "Zapny Talk to Me"
VERSION: Final = "0.1.1"

STORAGE_VERSION: Final = 1
STORAGE_KEY_CONFIG: Final = f"{DOMAIN}.config"
STORAGE_KEY_RUNTIME: Final = f"{DOMAIN}.runtime"

PANEL_URL_PATH: Final = "zapny-talk-to-me"
PANEL_ELEMENT: Final = "zapny-talk-to-me-panel"
PANEL_TITLE: Final = "Talk to Me"
PANEL_ICON: Final = "zapny:talk-to-me"
# Pages that were open before the integration started do not know our icon yet.
PANEL_ICON_FALLBACK: Final = "mdi:home-sound-out"

# The version is part of the path, so that browsers never mix files of two versions.
STATIC_URL: Final = f"/{DOMAIN}_static/{VERSION}"

MODE_VOICE: Final = "voice"
MODE_SOUND: Final = "sound"
MODE_SILENT: Final = "silent"

QUIET_DEFAULT: Final = "default"
QUIET_MUTE: Final = "mute"
QUIET_MORNING: Final = "morning"
QUIET_SPEAK: Final = "speak"

SOUNDS: Final = ("beep", "lift", "plane", "chime", "urgent")

# A device that comes back within this time continues the same event.
UNAVAILABLE_GRACE: Final = 10 * 60
