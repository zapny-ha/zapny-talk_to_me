"""How often and when the home speaks."""

import pytest


async def test_waits_before_speaking(home):
    await home.add()
    home.open()
    await home.wait(9)
    assert home.said == []
    await home.wait(1)
    assert home.said == ["Brána je otvorená už 10 minút."]


async def test_repeats_and_then_stops(home):
    await home.add(repeat_count=3, repeat_interval=600)
    home.open()
    await home.wait(90)
    assert home.said == [
        "Brána je otvorená už 10 minút.",
        "Brána je otvorená už 20 minút.",
        "Brána je otvorená už 30 minút.",
    ]


async def test_closing_in_time_means_silence(home):
    await home.add()
    home.open()
    await home.wait(9)
    home.close()
    await home.wait(60)
    assert home.said == []


async def test_closing_stops_repeating_and_next_time_starts_again(home):
    await home.add()
    home.open()
    await home.wait(11)
    home.close()
    await home.wait(60)
    assert len(home.said) == 1
    home.open()
    await home.wait(11)
    assert home.said[1:] == ["Brána je otvorená už 10 minút."]


async def test_closing_gate_still_counts_as_open_until_closed(home):
    await home.add()
    home.open()
    await home.wait(5)
    home._set("cover.gate", "closing")
    await home.wait(6)
    assert len(home.said) == 1


async def test_already_open_when_switched_on(home):
    home.open()
    await home.wait(30)
    await home.add()
    assert home.said == ["Brána je otvorená už 30 minút."]


async def test_new_alert_is_off_until_switched_on(home):
    alert_id = await home.add(enabled=False)
    home.open()
    await home.wait(60)
    assert home.said == []
    await home.manager.async_set_enabled(alert_id, True)
    await home.settle()
    assert len(home.said) == 1


async def test_saving_can_never_switch_on(home):
    alert_id = await home.add(enabled=False)
    await home.change(alert_id, enabled=True)
    assert home.manager.alerts[alert_id]["enabled"] is False


async def test_main_switch_silences_everything(home):
    await home.add()
    await home.manager.async_set_enabled(None, False)
    home.open()
    await home.wait(60)
    assert home.said == []
    await home.manager.async_set_enabled(None, True)
    await home.settle()
    assert len(home.said) == 1


async def test_editing_a_sentence_does_not_start_over(home):
    alert_id = await home.add(repeat_count=2)
    home.open()
    await home.wait(11)
    await home.change(alert_id, sentence="Nezabudni zavrieť bránu.")
    await home.wait(60)
    assert home.said == ["Brána je otvorená už 10 minút.", "Nezabudni zavrieť bránu."]


async def test_deleting_stops_it(home):
    alert_id = await home.add()
    home.open()
    await home.wait(11)
    await home.manager.async_delete_alert(alert_id)
    await home.wait(60)
    assert len(home.said) == 1


async def test_two_alerts_at_once_are_both_said(home):
    home.close("binary_sensor.door")
    await home.add()
    await home.add(
        template="door", entity_id="binary_sensor.door", sentence="Dvere sú otvorené."
    )
    home.open()
    home.open("binary_sensor.door")
    await home.wait(10)
    assert sorted(home.said) == ["Brána je otvorená už 10 minút.", "Dvere sú otvorené."]


@pytest.mark.parametrize(
    ("opened", "expected"),
    [("2026-03-10 13:00", 0), ("2026-03-10 17:30", 0), ("2026-03-10 18:30", 1)],
)
async def test_only_within_the_chosen_hours(home, opened, expected):
    await home.add(window={"from": "18:00", "to": "21:00"}, repeat_count=1)
    await home.at(opened)
    home.open()
    await home.wait(20)
    assert len(home.said) == expected


async def test_still_open_when_the_chosen_hours_begin(home):
    await home.add(window={"from": "18:00", "to": "21:00"}, repeat_count=1)
    home.open()
    await home.at("2026-03-10 17:59")
    assert home.said == []
    await home.at("2026-03-10 18:00")
    assert home.said == ["Brána je otvorená už 6 hodín."]
