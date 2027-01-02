<img src="custom_components/zapny_talk_to_me/brand/icon.png" alt="" width="96">

# Zapny Talk to Me

A Home Assistant integration that lets the home tell people what they need to know: the gate was left open, the fridge is not closed, the bins are collected tomorrow. You pick a ready-made alert, change the sentence and switch it on. There is no YAML and no blueprint.

[Slovenská verzia](README.sk.md)

![The Alerts tab with an alert for an open gate](docs/images/panel.png)

## What it does

The integration looks for suitable devices in your home and offers only the alerts that can work there. **Nothing is switched on until you do it yourself.**

This version has:

- **Doors and windows:** a gate, door or window left open, blinds open after dark, a door not locked, an evening check, something open and nobody is home, a window open while heating or in the rain
- **Safety:** water leak, smoke, carbon monoxide, gas, alarm not set in an empty home
- **Lights and appliances:** a light on for too long, during the day or in an empty home, a washer, dryer or dishwasher that is done, an appliance left on, a TV or heating on in an empty home
- **Kitchen, air and temperature:** a fridge open or too warm, a freezer too warm, stale air, dust, too humid, too dry, cold, hot
- **Weather:** ice in the morning, rain, snow, storms or a hot day today, strong wind, frost outside
- **People and calendar:** someone came home, someone is at the door, the post is here, bin collection tomorrow, an event tomorrow
- **Looking after things:** low battery, a device not available, a vacuum or mower that is stuck, thirsty plants, a charged car

Suggestions are sorted into these groups and you can narrow them down to one room. Lights, switches and players that nobody has used lately wait behind a button. Some alerts watch several devices at once, for example all the lights.

**Safety alerts are only an extra message.** They do not replace a real detector with its own siren.

For each alert you choose:

- **When:** how long the problem has to last, the hours when it may speak, whether it stays silent on weekends, public holidays and school breaks, how many times it repeats and after how long
- **How the home speaks up:** it says a sentence, plays a sound, or stays silent
- **Where:** one or more speakers, each with its own volume
- **On the screen:** a pop-up over any page of Home Assistant, how long it stays, and a button that opens the right view
- **Switching to a view:** a screen, for example a tablet on the wall, opens the chosen view by itself. This works only on screens where you allow it, and each alert can pick which of them.
- **On a phone:** a notification to the phones you pick

There are quiet hours, a switch for every alert and for all of them, and a button to try each alert.

![A pop-up saying that the gate has been open for 10 minutes](docs/images/popup.png)

## What you need

- Home Assistant 2026.10 or newer
- a speaker in Home Assistant, unless you only want pop-ups and notifications
- a text-to-speech voice, for example Piper, for spoken sentences. Sounds work without one.
- the Home Assistant app for notifications on a phone

## Installation

1. In Marketplace (HACS), open the menu in the top right corner and choose **Custom repositories**.
2. Add `https://github.com/zapny-ha/zapny-talk_to_me` with the type **Integration**.
3. Find **Zapny Talk to Me**, download it and restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration** and pick **Zapny Talk to Me**.
5. Open **Talk to Me** in the sidebar.

Without Marketplace, copy the folder `custom_components/zapny_talk_to_me` into `custom_components` in your configuration and continue with the restart.

## Your first alert

1. Open **Suggestions** and tap a device or **Set up** next to an alert.
2. Pick a sentence and change it as you like. `{duration}` is replaced by how long the problem lasts, `{event}` by the name of the calendar event, `{list}` by the devices it is about and `{value}` by the measured value.
3. Pick a speaker and press **Try it**.
4. Press **Save**, then **Switch on**.

To let a tablet on the wall switch views, open **Talk to Me → Settings → This screen** on that tablet, allow it there and give the screen a name. Then pick it in the alert, or leave the alert on all screens that allow it.

## Good to know

- **Quiet hours** are 22:00 to 6:30 at first. Speakers and screens stay calm, and a problem that is still there in the morning is said once. Phones get their notification at night as well. You can let a single alert speak at night.
- **A device that is not available is not reported as open.** If it comes back within 10 minutes, the alert carries on. After a longer outage it starts over.
- **After a restart** the home does not repeat what it has already said.
- **A tone before the sentence** is off. You can switch it on for each alert. Music Assistant rings a bell before every announcement by default, and the integration asks it not to.
- **When no chosen speaker works**, you find the message among the notifications in Home Assistant.
- **Hiding a pop-up** hides it on all screens.
- **Everyone in the household** can switch alerts, try them and hide pop-ups. Only administrators can change or delete them.
- Each alert also has a switch, a button and a sensor you can use on a dashboard or in your own automations.
- If your browser runs in the background, for example on a locked phone, no pop-up appears there. Use the phone notification for that.
- **A screen that allows switching** is remembered under the name you give it. It is forgotten when it has not been used for 30 days and no alert needs it.
- **Weather:** the home uses the weather you already have in Home Assistant and downloads nothing itself. Nobody reports ice directly, so that alert is an estimate from the temperature, humidity and rain or snow.
- **Night:** every alert can follow the quiet hours, stay silent, wait until the morning, or speak at night too. Water, smoke, carbon monoxide and gas speak at night from the start.
- **Days off:** public holidays and school breaks are counted in your home from the [holidays](https://pypi.org/project/holidays/) library, by the country set in Home Assistant. In the settings you can change the country, pick a region, or use a calendar from Home Assistant instead. When the dates are not known, the alert speaks as on any other day and the panel tells you. Water, smoke and gas alerts never wait for a working day.
- **Languages:** English, Slovak, Czech, German, Polish and Hungarian. One choice in the settings changes the panel, the sentences and the names in suggestions; alerts you have saved stay as you wrote them. Czech, German, Polish and Hungarian were translated by AI and wait for a native speaker to check them. Each language is one file in `languages`, so a correction or a new language is easy to send.
- **Names:** the home can say a device differently than Home Assistant calls it. Usual English names come with a suggested one in the language of the panel, and you can change it. Nothing is renamed in Home Assistant.

## Privacy

The integration runs inside your Home Assistant. It needs no account and no AI, and it sends no data about your home anywhere. Two things depend on what you choose:

- a text-to-speech voice may be a cloud service. Piper runs locally.
- a notification to a phone may travel through Google or Apple

## Languages

English, Slovak, Czech, German, Polish and Hungarian. Texts of the panel, sentences and names of devices are in `languages`, one file for each language, and names of entities in `translations`.

## How it was made

The code was written with the help of AI. It has automated tests, mainly for repeating, quiet hours, restarts and unavailable devices. It was also run in a real Home Assistant with simulated devices. If something behaves oddly in your home, please [open an issue](https://github.com/zapny-ha/zapny-talk_to_me/issues).

The sounds were generated by `tools/make_sounds.py`, not recorded or downloaded.

## Licence

[MIT](LICENSE)
