"""Speakers, screens and phones."""

import sys
from types import ModuleType

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest

from .conftest import PHONE, SPEAKER

OTHER = "media_player.hall"


def screen(home) -> list[dict]:
    """Connect a screen and collect what it gets."""
    messages: list[dict] = []
    home.manager.announcer.add_screen(messages.append)
    messages.clear()
    return messages


async def open_for_ten_minutes(home):
    home.open()
    await home.wait(10)


async def test_volume_is_set_and_put_back(home):
    await home.add(speakers=[{"entity_id": SPEAKER, "volume": 0.6}])
    await open_for_ten_minutes(home)
    assert home.said
    assert home.volumes == [0.6, 0.2]


async def test_volume_stays_when_not_chosen(home):
    await home.add()
    await open_for_ten_minutes(home)
    assert home.said and home.volumes == []


async def test_volume_changed_by_somebody_is_left_alone(home):
    async def louder(call):
        home.said.append(call.data["message"])
        home.hass.states.async_set(
            SPEAKER, "idle", {"supported_features": 4, "volume_level": 0.9}
        )

    home.hass.services.async_register("tts", "speak", louder)
    await home.add(speakers=[{"entity_id": SPEAKER, "volume": 0.6}])
    await open_for_ten_minutes(home)
    assert home.volumes == [0.6]


async def test_volume_is_put_back_after_a_failure(home):
    async def broken(call):
        raise HomeAssistantError("no voice")

    home.hass.services.async_register("tts", "speak", broken)
    await home.add(speakers=[{"entity_id": SPEAKER, "volume": 0.6}])
    await open_for_ten_minutes(home)
    assert home.volumes == [0.6, 0.2]


async def test_one_broken_speaker_does_not_stop_the_other(home):
    home.set_speaker("unavailable", OTHER)
    await home.add(
        speakers=[
            {"entity_id": OTHER, "volume": None},
            {"entity_id": SPEAKER, "volume": None},
        ]
    )
    await open_for_ten_minutes(home)
    assert len(home.said) == 1
    assert not persistent_notification._async_get_or_create_notifications(home.hass)


async def test_nobody_heard_it_leaves_a_note_until_closed(home):
    home.set_speaker("unavailable")
    alert_id = await home.add()
    await open_for_ten_minutes(home)
    notes = persistent_notification._async_get_or_create_notifications(home.hass)
    note = notes[f"zapny_talk_to_me_{alert_id}"]
    assert note["message"] == "Brána je otvorená už 10 minút."
    home.close()
    await home.settle()
    assert not notes


async def test_sound_instead_of_a_sentence(home):
    await home.add(mode="sound", sound="plane")
    await open_for_ten_minutes(home)
    assert home.said == []
    assert home.played[0]["media_content_id"].endswith("/sounds/plane.mp3")
    assert home.played[0]["announce"] is True


async def test_no_sound_before_a_sentence_unless_asked(home):
    alert_id = await home.add(repeat_count=2)
    await open_for_ten_minutes(home)
    assert home.said and home.played == []
    await home.change(alert_id, chime=True)
    await home.wait(10)
    assert [item["media_content_id"][-8:] for item in home.played] == ["lift.mp3"]
    assert len(home.said) == 2


@pytest.mark.parametrize("mode", ["voice", "sound"])
async def test_music_assistant_is_told_not_to_ring(home, mode, monkeypatch):
    registry = er.async_get(home.hass)
    player = registry.async_get_or_create("media_player", "music_assistant", "1")
    home.set_speaker(entity_id=player.entity_id)
    tts = ModuleType("tts")
    tts.generate_media_source_id = lambda hass, message, engine, language: (
        f"{engine}?{message}"
    )
    monkeypatch.setitem(sys.modules, "homeassistant.components.tts", tts)
    await home.add(
        mode=mode, speakers=[{"entity_id": player.entity_id, "volume": None}]
    )
    await open_for_ten_minutes(home)
    assert home.said == []
    assert len(home.played) == 1
    assert home.played[0]["announce"] is True
    assert home.played[0]["extra"] == {"use_pre_announce": False}


async def test_silent_only_notifies(home):
    await home.add(
        mode="silent", speakers=[], mobile={"enabled": True, "targets": [PHONE]}
    )
    await open_for_ten_minutes(home)
    assert home.said == [] and home.played == []
    assert home.phone[0]["message"] == "Brána je otvorená už 10 minút."
    assert home.phone[0]["data"]["clickAction"] == "/dom/brana"


async def test_phone_message_is_taken_back_once_closed(home):
    alert_id = await home.add(mobile={"enabled": True, "targets": [PHONE]})
    await open_for_ten_minutes(home)
    home.close()
    await home.settle()
    assert home.phone[-1] == {
        "message": "clear_notification",
        "data": {"tag": f"zapny_talk_to_me_{alert_id}"},
    }


async def test_missing_phone_does_no_harm(home):
    await home.add(mobile={"enabled": True, "targets": ["mobile_app_old"]})
    await open_for_ten_minutes(home)
    assert len(home.said) == 1 and home.phone == []


async def test_popup_disappears_after_its_time(home):
    await home.add(popup={"enabled": True, "seconds": 120, "button": "Prejsť"})
    messages = screen(home)
    await open_for_ten_minutes(home)
    popup = messages[-1]["popups"][0]
    assert popup["text"] == "Brána je otvorená už 10 minút."
    assert (popup["button"], popup["path"]) == ("Prejsť", "/dom/brana")
    assert popup["remaining"] == 120
    await home.wait(1)
    late = screen(home)
    home.manager.announcer.add_screen(late.append)
    assert late[0]["popups"][0]["remaining"] == 60
    await home.wait(1.0)
    assert messages[-1]["popups"] == []


async def test_popup_that_stays_until_closed(home):
    await home.add(popup={"enabled": True, "seconds": 0, "button": ""}, repeat_count=1)
    messages = screen(home)
    await open_for_ten_minutes(home)
    await home.wait(120)
    assert messages[-1]["popups"][0]["remaining"] is None
    home.close()
    await home.settle()
    assert messages[-1]["popups"] == []


async def test_popup_can_be_switched_off(home):
    await home.add(popup={"enabled": False, "seconds": 120, "button": ""})
    messages = screen(home)
    await open_for_ten_minutes(home)
    assert messages == []


async def test_old_close_button_does_not_close_a_newer_popup(home):
    alert_id = await home.add()
    messages = screen(home)
    await open_for_ten_minutes(home)
    old = messages[-1]["popups"][0]["key"]
    await home.wait(10)
    home.manager.announcer.dismiss_popup(alert_id, old)
    assert messages[-1]["popups"]
    home.manager.announcer.dismiss_popup(alert_id, messages[-1]["popups"][0]["key"])
    assert messages[-1]["popups"] == []


async def test_switches_the_screen_once_per_event(home):
    await home.add(navigate=True, popup={"enabled": False, "seconds": 0, "button": ""})
    messages = screen(home)
    home.open()
    await home.wait(60)
    assert messages == [{"type": "navigate", "path": "/dom/brana"}]
    home.close()
    await home.settle()
    home.open()
    await home.wait(15)
    assert len(messages) == 2


async def test_does_not_switch_the_screen_unless_asked(home):
    await home.add()
    messages = screen(home)
    await open_for_ten_minutes(home)
    assert not [item for item in messages if item["type"] == "navigate"]


async def test_screens_stay_calm_at_night_and_switch_in_the_morning(home):
    await home.add(navigate=True)
    messages = screen(home)
    await home.at("2026-03-10 23:00")
    home.open()
    await home.wait(40)
    assert messages == []
    await home.at("2026-03-11 06:30")
    assert messages[-1] == {"type": "navigate", "path": "/dom/brana"}


async def test_try_works_at_night_and_does_not_count(home):
    alert_id = await home.add(enabled=False)
    messages = screen(home)
    await home.at("2026-03-11 02:00")
    home.manager.test_alert(home.manager.alerts[alert_id])
    await home.settle()
    assert home.said == ["Brána je otvorená už 10 minút."]
    assert messages[-1]["popups"]
    assert not home.manager.runtime.get(alert_id)


@pytest.mark.parametrize("sentence", ["Brána {neznáme}", "100 % {", "<b>Brána</b>"])
async def test_odd_sentences_are_said_as_written(home, sentence):
    await home.add(sentence=sentence)
    await open_for_ten_minutes(home)
    assert home.said == [sentence]
