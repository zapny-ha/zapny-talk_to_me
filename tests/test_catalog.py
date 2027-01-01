"""Finding devices and preparing sentences."""

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.zapny_talk_to_me.catalog import find_devices, suggest_alert
from custom_components.zapny_talk_to_me.languages import LANGUAGES
from custom_components.zapny_talk_to_me.templates import TEMPLATES
from custom_components.zapny_talk_to_me.texts import (
    button,
    format_duration,
    join_names,
    render,
    suggestions,
    title,
)


def names(found, template, group="match"):
    return [item["entity_id"] for item in found[template][group]]


@pytest.mark.parametrize(
    ("entity_id", "name", "device_class", "template"),
    [
        ("cover.a", "Brána", "gate", "gate"),
        ("cover.a", "Garáž", "garage", "gate"),
        ("binary_sensor.a", "Garážová brána", "door", "gate"),
        ("binary_sensor.a", "Garage", "garage_door", "gate"),
        ("binary_sensor.a", "Vchodové dvere", "door", "door"),
        ("binary_sensor.a", "Chladnička dvere", "door", "fridge"),
        ("binary_sensor.a", "Freezer door", "opening", "fridge"),
        ("binary_sensor.a", "Spálňa", "window", "window"),
        ("lock.a", "Vchod", None, "lock"),
        ("calendar.a", "Narodeniny", None, "event"),
        ("calendar.a", "Vývoz odpadu", None, "waste"),
        ("calendar.a", "Waste Collection", None, "waste"),
    ],
)
async def test_recognised(home, entity_id, name, device_class, template):
    home.hass.states.async_set(
        entity_id, "off", {"friendly_name": name, "device_class": device_class}
    )
    found = find_devices(home.hass)
    for key in ("gate", "door", "window", "fridge", "lock", "waste", "event"):
        assert (entity_id in names(found, key)) is (key == template)


@pytest.mark.parametrize(
    ("entity_id", "name", "device_class"),
    [
        ("binary_sensor.a", "Pohyb pri bráne", "motion"),
        ("cover.a", "Žalúzie", "blind"),
        ("sensor.a", "Teplota chladničky", "temperature"),
    ],
)
async def test_not_offered(home, entity_id, name, device_class):
    home.hass.states.async_set(
        entity_id, "off", {"friendly_name": name, "device_class": device_class}
    )
    found = find_devices(home.hass)
    for template in ("gate", "door", "window", "fridge", "evening", "waste", "bell"):
        assert entity_id not in names(found, template)
        assert entity_id not in names(found, template, "other")


async def test_private_calendar_is_never_a_clear_match(home):
    home.hass.states.async_set("calendar.family", "off", {"friendly_name": "Rodina"})
    found = find_devices(home.hass)
    assert names(found, "waste", "other") == ["calendar.family"]


async def test_area_and_hidden_entities(home):
    registry = er.async_get(home.hass)
    area = ar.async_get(home.hass).async_create("Dvor")
    shown = registry.async_get_or_create("cover", "demo", "1")
    registry.async_update_entity(shown.entity_id, area_id=area.id)
    hidden = registry.async_get_or_create(
        "cover", "demo", "2", hidden_by=er.RegistryEntryHider.USER
    )
    for item in (shown, hidden):
        home.hass.states.async_set(item.entity_id, "closed", {"device_class": "gate"})
    found = find_devices(home.hass)["gate"]["match"]
    assert {"Dvor", ""} == {item["area"] for item in found}
    assert hidden.entity_id not in [item["entity_id"] for item in found]


async def test_suggestion_is_off_and_saves_nothing(home):
    result = suggest_alert(home.hass, "gate", "cover.gate", "sk", home.manager.settings)
    assert result["alert"]["enabled"] is False
    assert result["alert"]["mobile"]["enabled"] is False
    assert result["alert"]["navigate"] is False
    assert "Brána je otvorená." in result["sentences"]
    assert home.manager.alerts == {}


@pytest.mark.parametrize(
    ("template", "name", "language", "first"),
    [
        ("gate", "Brána", "sk", "Brána je otvorená."),
        ("gate", "Garážové vráta", "sk", "Garážové vráta sú otvorené."),
        ("door", "Vchodové dvere kontakt", "sk", "Vchodové dvere sú otvorené."),
        ("fridge", "Fridge sensor", "sk", "Chladnička je otvorená."),
        ("fridge", "Mraznička kontakt", "sk", "Mraznička je otvorená."),
        ("window", "Spálňa", "sk", "Okno Spálňa je otvorené."),
        ("light", "Lampa", "sk", "Lampa: stále sa svieti."),
        ("door", "Front door sensor", "en", "The front door is open."),
        ("fridge", "Kitchen fridge", "en", "The fridge is open."),
        ("gate", "Gate", "xx", "The gate is open."),
    ],
)
def test_sentences(template, name, language, first):
    assert suggestions(template, name, language)[1] == first


@pytest.mark.parametrize(
    ("seconds", "slovak", "spoken", "english"),
    [
        (30, "30 sekúnd", "30 sekúnd", "30 seconds"),
        (60, "1 minútu", "jednu minútu", "1 minute"),
        (125, "2 minúty", "dve minúty", "2 minutes"),
        (300, "5 minút", "5 minút", "5 minutes"),
        (3600, "1 hodinu", "jednu hodinu", "1 hour"),
        (
            5400,
            "1 hodinu a 30 minút",
            "jednu hodinu a 30 minút",
            "1 hour and 30 minutes",
        ),
        (7 * 3600 + 800, "7 hodín", "7 hodín", "7 hours"),
        (2 * 86400, "2 dni", "dva dni", "2 days"),
    ],
)
def test_durations(seconds, slovak, spoken, english):
    assert format_duration(seconds, "sk") == slovak
    assert format_duration(seconds, "sk", spoken=True) == spoken
    assert format_duration(seconds, "en") == english


def test_names_are_joined():
    names = ["Okno", "Dvere", "Brána", "A", "B", "C"]
    assert join_names(names[:1], "sk") == "Okno"
    assert join_names(names[:3], "sk") == "Okno, Dvere a Brána"
    assert join_names(names, "en") == "Okno, Dvere, Brána, A and 2 more"


@pytest.mark.parametrize("language", sorted(LANGUAGES))
@pytest.mark.parametrize("template", list(TEMPLATES))
def test_every_alert_has_sentences_that_leave_nothing_unfilled(template, language):
    sentences = suggestions(template, "Spálňa", language)
    assert len(set(sentences)) == 4
    for sentence in sentences:
        text = render(sentence, language, seconds=60, event="E", names="N", value="1 %")
        assert "{" not in text
        assert text[0].isupper() and text[-1] in ".!?"
    assert title(template, language) and len(button(template, language)) <= 40


@pytest.mark.parametrize("template", list(TEMPLATES))
async def test_every_alert_can_be_suggested(home, template):
    rules = TEMPLATES[template]
    for domain in ("climate", "weather"):
        home.hass.states.async_set(f"{domain}.a", "off")
    entity_id = f"{rules.domains[0]}.b"
    home.hass.states.async_set(entity_id, "1", {"unit_of_measurement": "°C"})
    result = suggest_alert(home.hass, template, entity_id, "sk", home.manager.settings)[
        "alert"
    ]
    assert result["enabled"] is False
    home.set_speaker()
    result["speakers"] = [{"entity_id": "media_player.kitchen", "volume": None}]
    saved = await home.manager.async_save_alert(result)
    await home.manager.async_set_enabled(saved["id"], True)
    home.manager.test_alert(saved)
    await home.settle()
    assert "{" not in home.said[0]


def test_both_spellings_work():
    assert render("{duration}/{trvanie}", "sk", seconds=300) == "5 minút/5 minút"
    assert render("{event}/{udalosť}", "sk", event="Sklo") == "Sklo/Sklo"


async def test_washer_is_not_called_washer_power(hass) -> None:
    """The plug's measured value is left out of the sentence."""
    hass.states.async_set(
        "sensor.washer_power",
        "1",
        {
            "friendly_name": "Práčka výkon",
            "device_class": "power",
            "unit_of_measurement": "W",
        },
    )
    settings = {"speakers": [], "path": "", "popup_seconds": 0, "phones": []}
    result = suggest_alert(hass, "machine", "sensor.washer_power", "sk", settings)
    assert "Práčka" in result["alert"]["sentence"]
    assert "výkon" not in result["alert"]["sentence"]
