"""Sentences the home can say.

The suggested sentences are only a starting point: the user picks one and edits
it before the alert is switched on. Only values that change are filled in when
the home speaks: how long it lasts and the name of a calendar event.
"""

from __future__ import annotations

import re

LANGUAGES = ("en", "sk")

_DURATION = re.compile(r"\{\s*(?:duration|trvanie)\s*\}", re.IGNORECASE)
_LIST = re.compile(r"\{\s*(?:list|zoznam)\s*\}", re.IGNORECASE)
_VALUE = re.compile(r"\{\s*(?:value|hodnota)\s*\}", re.IGNORECASE)
_EVENT = re.compile(r"\{\s*(?:event|udalosť|udalost)\s*\}", re.IGNORECASE)

# (one, two to four, five and more), in the case used after "už".
_SK_UNITS = {
    "second": ("sekundu", "sekundy", "sekúnd"),
    "minute": ("minútu", "minúty", "minút"),
    "hour": ("hodinu", "hodiny", "hodín"),
    "day": ("deň", "dni", "dní"),
}
# Speech engines tend to read "1" and "2" in the wrong gender.
_SK_SPOKEN = {
    "second": {1: "jednu", 2: "dve"},
    "minute": {1: "jednu", 2: "dve"},
    "hour": {1: "jednu", 2: "dve"},
    "day": {1: "jeden", 2: "dva"},
}

_UNITS = {
    "en": {
        "°C": "degrees",
        "°F": "degrees",
        "%": "percent",
        "µg/m³": "micrograms",
        "km/h": "kilometres per hour",
        "m/s": "metres per second",
        "mph": "miles per hour",
    },
    "sk": {
        "°C": "stupňov",
        "°F": "stupňov",
        "%": "percent",
        "µg/m³": "mikrogramov",
        "km/h": "kilometrov za hodinu",
        "m/s": "metrov za sekundu",
        "mph": "míľ za hodinu",
    },
}

# {name} is the device, {place} its room, or the device when it has no room.
_OPEN = {
    "en": (
        "{name} has been open for {duration}.",
        "{name} is open.",
        "Heads up, {name_low} is open.",
        "{name} is still open. Could someone close it?",
    ),
    "sk_one": (
        "{name} je otvorená už {trvanie}.",
        "{name} je otvorená.",
        "Pozor, {name_low} je otvorená.",
        "{name} je stále otvorená. Zavrie ju niekto?",
    ),
    "sk_neuter": (
        "{name} je otvorené už {trvanie}.",
        "{name} je otvorené.",
        "Pozor, {name_low} je otvorené.",
        "{name} je stále otvorené. Zavrie ho niekto?",
    ),
    "sk_many": (
        "{name} sú otvorené už {trvanie}.",
        "{name} sú otvorené.",
        "Pozor, {name_low} sú otvorené.",
        "{name} sú stále otvorené. Zavrie ich niekto?",
    ),
}

# For each alert: name, button, sentences.
_TEXTS: dict[str, dict[str, tuple[str, str, tuple[str, ...]]]] = {
    "en": {
        "gate": ("Gate left open", "Go to the gate", ()),
        "door": ("Door left open", "Go to the door", ()),
        "window": ("Window left open", "Show me", ()),
        "fridge": ("Fridge left open", "Show me", ()),
        "lock": ("Door not locked", "Go to the lock", (
            "{name} has been unlocked for {duration}.",
            "{name} is not locked.",
            "Heads up, {name_low} is unlocked.",
            "{name} is still unlocked. Could someone lock it?",
        )),
        "evening": ("Evening check of doors", "Show me", (
            "Before you go to bed: still open or unlocked is {list}.",
            "Good night. Please also check: {list}.",
            "Something is still open. {list}.",
            "Not everything is closed for the night. Could someone check {list}?",
        )),
        "open_away": ("Left open and nobody is home", "Show me", (
            "Nobody is home and this is still open: {list}.",
            "You left something open: {list}.",
            "The home is empty, but not closed: {list}.",
            "You forgot to close something. {list}.",
        )),
        "open_heating": ("Window open while heating", "Show me", (
            "{name} is open and the heating or cooling is running.",
            "We are heating the garden. {name} is open.",
            "Please close {name_low}, the heating or cooling is on.",
            "{name} has been open for {duration} while the heating or cooling is on.",
        )),
        "open_rain": ("Window open in the rain", "Show me", (
            "It is raining and this is open: {list}.",
            "It has started to rain. Please close: {list}.",
            "Rain. Still open: {list}.",
            "Quick, close the windows, it is raining. {list}.",
        )),
        "blinds": ("Blinds open after dark", "Go to the blinds", (
            "It is dark and the blinds are still open: {list}.",
            "It is dark outside. Please close the blinds: {list}.",
            "People can see inside. Still open: {list}.",
            "The blinds are still open. Could someone close them? {list}.",
        )),
        "leak": ("Water leak", "Show me", (
            "Warning, water leak! {list}.",
            "Water is leaking. Check it right away: {list}.",
            "Attention, there is water where it should not be. {list}.",
            "Water leak: {list}. Turn off the water supply.",
        )),
        "smoke": ("Smoke", "Show me", (
            "Warning, smoke! {list}.",
            "Attention, a smoke detector has gone off: {list}.",
            "Smoke in the home. Leave and call for help. {list}.",
            "Smoke detected: {list}. Check it right away.",
        )),
        "co": ("Carbon monoxide", "Show me", (
            "Warning, carbon monoxide! Go outside. {list}.",
            "Danger, carbon monoxide: {list}. Leave the home right away.",
            "Carbon monoxide detected. Get everyone outside and call for help.",
            "Attention, carbon monoxide. Open the windows and go out. {list}.",
        )),
        "gas": ("Gas", "Show me", (
            "Warning, gas! {list}.",
            "Gas is leaking. Do not touch any switches and go outside. {list}.",
            "Attention, gas detected: {list}.",
            "Gas in the home. Leave and call for help.",
        )),
        "alarm_away": ("Alarm not set and nobody is home", "Go to the alarm", (
            "Nobody is home and the alarm is not set.",
            "You forgot to set the alarm.",
            "The home is empty and the alarm is off.",
            "Everyone has left. Do you want to set the alarm?",
        )),
        "light": ("Light left on", "Go to the light", (
            "{name} has been on for {duration}.",
            "{name} is still on.",
            "Does anyone need {name_low}? It has been on for {duration}.",
            "{name} is on. Could someone switch it off?",
        )),
        "light_away": ("Lights on and nobody is home", "Go to the lights", (
            "Nobody is home and the lights are on: {list}.",
            "You left the lights on: {list}.",
            "The home is empty, but these lights are on: {list}.",
            "Lights have been on in an empty home for {duration}.",
        )),
        "light_day": ("Outdoor lights on during the day", "Go to the lights", (
            "It is daylight and the outdoor lights are on: {list}.",
            "The outdoor lights are still on: {list}.",
            "Good morning, the outdoor lights were left on: {list}.",
            "The outdoor lights have been on in daylight for {duration}.",
        )),
        "machine": ("Washing is done", "Show me", (
            "{name} is done.",
            "{name} has finished. You can unload it.",
            "Done. {name} is waiting for you.",
            "{name} has finished. Could someone unload it?",
        )),
        "forgotten": ("Appliance left on", "Show me", (
            "{name} has been on for {duration}.",
            "{name} is still on.",
            "Heads up, you may have forgotten {name_low}.",
            "{name} is still on. Could someone switch it off?",
        )),
        "tv_away": ("TV on and nobody is home", "Show me", (
            "Nobody is home and this is still playing: {list}.",
            "You left the television on.",
            "The television is playing to an empty home: {list}.",
            "Still on for {duration}, although nobody is home: {list}.",
        )),
        "climate_away": ("Heating or cooling an empty home", "Show me", (
            "Nobody is home and this is running: {list}.",
            "The heating or cooling is running in an empty home.",
            "You left the heating or cooling on: {list}.",
            "Running for {duration}, although nobody is home: {list}.",
        )),
        "fridge_warm": ("Fridge too warm", "Show me", (
            "The fridge is too warm. It is {value} inside.",
            "Check the fridge, it is {value} inside.",
            "Heads up, the fridge is not cooling. It is {value} inside.",
            "The fridge has been too warm for {duration}.",
        )),
        "freezer_warm": ("Freezer too warm", "Show me", (
            "The freezer is too warm. It is {value} inside.",
            "Check the freezer, it is {value} inside.",
            "Heads up, the freezer is thawing. It is {value} inside.",
            "The freezer has been too warm for {duration}.",
        )),
        "co2": ("Stale air", "Show me", (
            "{place}: the air is stale. Please open a window.",
            "{place}: time to let some fresh air in.",
            "{place}: carbon dioxide has reached {value}.",
            "{place}: it is hard to breathe here. Could someone open a window?",
        )),
        "dust": ("Dust in the air", "Show me", (
            "{place}: there is a lot of dust in the air.",
            "{place}: the air is not clean, dust is at {value}.",
            "{place}: please switch the air purifier on.",
            "{place}: the air is worse than usual.",
        )),
        "humid": ("Too humid", "Show me", (
            "{place}: it is too humid, {value}. Please let some air in.",
            "{place}: the humidity is {value}.",
            "{place}: it has been humid for {duration}. Mind the mould.",
            "{place}: could someone open a window? It is humid here.",
        )),
        "dry": ("Air too dry", "Show me", (
            "{place}: the air is too dry, {value}.",
            "{place}: the humidity is only {value}.",
            "{place}: the air is dry. A humidifier would help.",
            "{place}: the air has been dry for {duration}.",
        )),
        "cold": ("Cold in a room", "Show me", (
            "{place}: it is cold, only {value}.",
            "{place}: the temperature has dropped to {value}.",
            "{place}: it has been cold for {duration}. Is a window open?",
            "{place}: it is cold. Could someone turn the heating up?",
        )),
        "hot": ("Hot in a room", "Show me", (
            "{place}: it is hot, {value}.",
            "{place}: the temperature has risen to {value}.",
            "{place}: it has been hot for {duration}. Please pull the blinds down.",
            "{place}: it is hot. Could someone turn the cooling on?",
        )),
        "ice": ("Ice in the morning", "Show me", (
            "Watch out for ice, roads and pavements may be slippery.",
            "It is around {value} and there may be ice outside. Take care.",
            "There may be ice on the car this morning. Allow time to scrape the windows.",
            "It is freezing and damp outside. Careful on the steps.",
        )),
        "rain": ("Rain today", "Show me", (
            "Rain is expected today. Take an umbrella.",
            "It is going to rain today. Put on a raincoat.",
            "Rain is expected today. Bring in what should not get wet.",
            "Good morning. It is going to rain today.",
        )),
        "snow": ("Snow today", "Show me", (
            "Snow is expected today. Put on warm boots.",
            "It is going to snow today. Allow more time for the journey.",
            "Snow is expected today. The pavement may need clearing.",
            "Good morning. Snow is expected today.",
        )),
        "storm": ("Storms today", "Show me", (
            "Storms are expected today. Close the windows before you leave.",
            "There may be a storm today. Retract the awning.",
            "Storms are expected today. Keep an eye on the weather.",
            "There may be a storm today. Unplug what you do not need.",
        )),
        "heat": ("Hot day", "Show me", (
            "It will be up to {value} today. Drink enough water.",
            "A hot day is ahead, up to {value}. Close the blinds in time.",
            "It will be up to {value} today. Do not leave anyone in the car.",
            "It will be hot today, up to {value}. Water the plants.",
        )),
        "wind": ("Strong wind", "Show me", (
            "The wind is strong, {value}. Retract the awning.",
            "The wind is strong outside. Close the windows.",
            "The wind is strong, {value}. Secure things on the terrace.",
            "Strong wind, {value}. Take care outside.",
        )),
        "frost": ("Frost outside", "Show me", (
            "It is {value} outside. The roads may be icy.",
            "It is freezing outside, {value}. Dress warmly.",
            "Frost is coming. Bring the plants inside.",
            "It is {value} outside. Allow time to scrape the car windows.",
        )),
        "arrived": ("Someone came home", "Show me", (
            "{name} is home.",
            "{name} has just come home.",
            "Welcome home, {name}.",
            "Hello {name}, good to have you back.",
        )),
        "bell": ("Someone is at the door", "Go to the camera", (
            "Someone is ringing.",
            "Someone is at the door.",
            "The doorbell is ringing. Could someone open the door?",
            "You have a visitor.",
        )),
        "mail": ("The post is here", "Show me", (
            "The post is here.",
            "Something has arrived in the mailbox.",
            "The postman was here.",
            "You have mail. Could someone pick it up?",
        )),
        "waste": ("Bin collection tomorrow", "Show me", (
            "The bins are collected tomorrow.",
            "Tomorrow's collection: {event}.",
            "Don't forget, the bins are collected tomorrow.",
            "Please take the bins out. They are collected tomorrow.",
        )),
        "event": ("Tomorrow in the calendar", "Show me", (
            "Tomorrow: {event}.",
            "Don't forget, tomorrow is {event}.",
            "In the calendar for tomorrow: {event}.",
            "Tomorrow is {event}. Is everything ready?",
        )),
        "battery": ("Low battery", "Show me", (
            "Low battery: {list}.",
            "Please change the battery: {list}.",
            "These will soon stop working, the battery is low: {list}.",
            "Time to buy batteries. {list}.",
        )),
        "offline": ("Device not available", "Show me", (
            "Not responding: {list}.",
            "Lost connection for {duration}: {list}.",
            "Please check this, it is not responding: {list}.",
            "Something is not working. {list}.",
        )),
        "robot": ("Robot needs help", "Show me", (
            "{name} is stuck.",
            "{name} needs help.",
            "{name} has stopped. Could someone have a look?",
            "{name} has reported a problem.",
        )),
        "plant": ("Plants need water", "Show me", (
            "Please water: {list}.",
            "Thirsty plants: {list}.",
            "The soil is dry: {list}.",
            "Don't forget to water the plants. {list}.",
        )),
        "car": ("Car is charged", "Show me", (
            "The car is charged to {value}.",
            "Charging is done, the car has {value}.",
            "The car is ready to go. It has {value}.",
            "The car is charged. Could someone unplug it?",
        )),
    },
    "sk": {
        "gate": ("Otvorená brána", "Prejsť na bránu", ()),
        "door": ("Otvorené dvere", "Prejsť na dvere", ()),
        "window": ("Otvorené okno", "Zobraziť", ()),
        "fridge": ("Otvorená chladnička", "Zobraziť", ()),
        "lock": ("Odomknuté dvere", "Prejsť na zámok", (
            "{name}: odomknuté už {trvanie}.",
            "{name}: nie je zamknuté.",
            "Pozor, ostalo odomknuté. {name}.",
            "{name}: stále odomknuté. Zamkne niekto?",
        )),
        "evening": ("Večerná kontrola dverí", "Zobraziť", (
            "Skôr než pôjdete spať: otvorené alebo odomknuté ostalo {zoznam}.",
            "Dobrú noc. Skontrolujte ešte: {zoznam}.",
            "Niečo je ešte otvorené. {zoznam}.",
            "Na noc nie je všetko zavreté. Pozrie sa na to niekto? {zoznam}.",
        )),
        "open_away": ("Otvorené a nikto nie je doma", "Zobraziť", (
            "Nikto nie je doma a otvorené ostalo: {zoznam}.",
            "Nechali ste otvorené: {zoznam}.",
            "Dom je prázdny, ale nie je zavretý: {zoznam}.",
            "Zabudli ste niečo zavrieť. {zoznam}.",
        )),
        "open_heating": ("Otvorené okno a kúri sa", "Zobraziť", (
            "{name}: otvorené, a pritom beží kúrenie alebo klimatizácia.",
            "Kúrime do záhrady. {name}: otvorené.",
            "Zavrite, prosím, okno, beží kúrenie alebo klimatizácia. {name}.",
            "{name}: otvorené už {trvanie}, a pritom sa kúri alebo chladí.",
        )),
        "open_rain": ("Otvorené okno a prší", "Zobraziť", (
            "Prší a otvorené je: {zoznam}.",
            "Začalo pršať. Zavrite, prosím: {zoznam}.",
            "Dážď. Stále je otvorené: {zoznam}.",
            "Rýchlo zavrite okná, prší. {zoznam}.",
        )),
        "blinds": ("Otvorené žalúzie po zotmení", "Prejsť na žalúzie", (
            "Je tma a žalúzie sú stále otvorené: {zoznam}.",
            "Vonku je tma. Zatiahnite, prosím, žalúzie: {zoznam}.",
            "Zvonku je vidieť dnu. Stále je otvorené: {zoznam}.",
            "Žalúzie sú stále otvorené. Zatiahne ich niekto? {zoznam}.",
        )),
        "leak": ("Únik vody", "Zobraziť", (
            "Pozor, uniká voda! {zoznam}.",
            "Uniká voda. Hneď to skontrolujte: {zoznam}.",
            "Pozor, voda je tam, kde nemá byť. {zoznam}.",
            "Únik vody: {zoznam}. Zatvorte prívod vody.",
        )),
        "smoke": ("Dym", "Zobraziť", (
            "Pozor, dym! {zoznam}.",
            "Pozor, detektor hlási dym: {zoznam}.",
            "V dome je dym. Odíďte von a zavolajte pomoc. {zoznam}.",
            "Hlási sa dym: {zoznam}. Hneď to skontrolujte.",
        )),
        "co": ("Oxid uhoľnatý", "Zobraziť", (
            "Pozor, oxid uhoľnatý! Choďte von. {zoznam}.",
            "Nebezpečenstvo, oxid uhoľnatý: {zoznam}. Hneď odíďte z domu.",
            "V dome je oxid uhoľnatý. Vezmite všetkých von a zavolajte pomoc.",
            "Pozor, oxid uhoľnatý. Otvorte okná a choďte von. {zoznam}.",
        )),
        "gas": ("Plyn", "Zobraziť", (
            "Pozor, plyn! {zoznam}.",
            "Uniká plyn. Nedotýkajte sa vypínačov a choďte von. {zoznam}.",
            "Pozor, detektor hlási plyn: {zoznam}.",
            "V dome je plyn. Odíďte von a zavolajte pomoc.",
        )),
        "alarm_away": ("Alarm nie je zapnutý a nikto nie je doma", "Prejsť na alarm", (
            "Nikto nie je doma a alarm nie je zapnutý.",
            "Zabudli ste zapnúť alarm.",
            "Dom je prázdny a alarm je vypnutý.",
            "Všetci odišli. Nechcete zapnúť alarm?",
        )),
        "light": ("Svetlo svieti pridlho", "Prejsť na svetlo", (
            "{name}: svieti sa už {trvanie}.",
            "{name}: stále sa svieti.",
            "{name}: potrebuje to niekto? Svieti sa už {trvanie}.",
            "{name}: svieti sa. Zhasne niekto?",
        )),
        "light_away": ("Svieti sa a nikto nie je doma", "Prejsť na svetlá", (
            "Nikto nie je doma a svieti sa: {zoznam}.",
            "Nechali ste zasvietené: {zoznam}.",
            "Dom je prázdny, ale svieti sa: {zoznam}.",
            "V prázdnom dome sa svieti už {trvanie}.",
        )),
        "light_day": ("Vonku sa svieti cez deň", "Prejsť na svetlá", (
            "Je deň a vonku sa svieti: {zoznam}.",
            "Vonku sa stále svieti: {zoznam}.",
            "Dobré ráno, vonku ostalo zasvietené: {zoznam}.",
            "Vonku sa cez deň svieti už {trvanie}.",
        )),
        "machine": ("Práčka je hotová", "Zobraziť", (
            "{name}: hotovo.",
            "{name}: hotovo, môžete vybrať.",
            "Hotovo. {name} už čaká.",
            "{name}: hotovo. Vyberie to niekto?",
        )),
        "forgotten": ("Zabudnutý spotrebič", "Zobraziť", (
            "{name}: zapnuté už {trvanie}.",
            "{name}: stále zapnuté.",
            "Pozor, nezabudli ste niečo vypnúť? {name}.",
            "{name}: stále zapnuté. Vypne to niekto?",
        )),
        "tv_away": ("Televízor hrá a nikto nie je doma", "Zobraziť", (
            "Nikto nie je doma a stále hrá: {zoznam}.",
            "Nechali ste zapnutý televízor.",
            "Televízor hrá v prázdnom dome: {zoznam}.",
            "Nikto nie je doma a už {trvanie} hrá: {zoznam}.",
        )),
        "climate_away": ("Kúri alebo chladí sa v prázdnom dome", "Zobraziť", (
            "Nikto nie je doma a beží: {zoznam}.",
            "V prázdnom dome sa kúri alebo chladí.",
            "Nechali ste zapnuté kúrenie alebo klimatizáciu: {zoznam}.",
            "Nikto nie je doma a už {trvanie} beží: {zoznam}.",
        )),
        "fridge_warm": ("Teplá chladnička", "Zobraziť", (
            "V chladničke je príliš teplo, {hodnota}.",
            "Skontrolujte chladničku, je v nej {hodnota}.",
            "Pozor, chladnička nechladí. Je v nej {hodnota}.",
            "V chladničke je príliš teplo už {trvanie}.",
        )),
        "freezer_warm": ("Teplá mraznička", "Zobraziť", (
            "V mrazničke je príliš teplo, {hodnota}.",
            "Skontrolujte mrazničku, je v nej {hodnota}.",
            "Pozor, mraznička sa rozmrazuje. Je v nej {hodnota}.",
            "V mrazničke je príliš teplo už {trvanie}.",
        )),
        "co2": ("Vydýchaný vzduch", "Zobraziť", (
            "{place}: vzduch je vydýchaný, treba vyvetrať.",
            "{place}: je čas vyvetrať.",
            "{place}: oxid uhličitý dosiahol {hodnota}.",
            "{place}: je tu vydýchané. Otvorí niekto okno?",
        )),
        "dust": ("Prach vo vzduchu", "Zobraziť", (
            "{place}: vo vzduchu je veľa prachu.",
            "{place}: vzduch nie je čistý, prach je na {hodnota}.",
            "{place}: zapnite, prosím, čističku vzduchu.",
            "{place}: vzduch je horší než zvyčajne.",
        )),
        "humid": ("Príliš vlhko", "Zobraziť", (
            "{place}: je tu príliš vlhko, {hodnota}. Treba vyvetrať.",
            "{place}: vlhkosť je {hodnota}.",
            "{place}: vlhko je tu už {trvanie}. Pozor na pleseň.",
            "{place}: je tu vlhko. Otvorí niekto okno?",
        )),
        "dry": ("Príliš suchý vzduch", "Zobraziť", (
            "{place}: vzduch je príliš suchý, {hodnota}.",
            "{place}: vlhkosť je iba {hodnota}.",
            "{place}: vzduch je suchý. Pomohol by zvlhčovač.",
            "{place}: vzduch je suchý už {trvanie}.",
        )),
        "cold": ("Zima v izbe", "Zobraziť", (
            "{place}: je tu zima, iba {hodnota}.",
            "{place}: teplota klesla na {hodnota}.",
            "{place}: zima je tu už {trvanie}. Nie je otvorené okno?",
            "{place}: je tu zima. Pridá niekto kúrenie?",
        )),
        "hot": ("Teplo v izbe", "Zobraziť", (
            "{place}: je tu teplo, {hodnota}.",
            "{place}: teplota stúpla na {hodnota}.",
            "{place}: teplo je tu už {trvanie}. Stiahnite, prosím, žalúzie.",
            "{place}: je tu teplo. Zapne niekto klimatizáciu?",
        )),
        "ice": ("Ranná námraza", "Zobraziť", (
            "Pozor na námrazu, cesty a chodníky môžu byť klzké.",
            "Vonku je okolo {hodnota} a môže byť námraza. Choďte opatrne.",
            "Na aute môže byť ráno námraza. Rátajte s čistením skiel.",
            "Vonku mrzne a je vlhko. Pozor na schodoch.",
        )),
        "rain": ("Dnes bude pršať", "Zobraziť", (
            "Dnes má pršať. Vezmite si dáždnik.",
            "Dnes bude pršať. Oblečte si nepremokavú bundu.",
            "Dnes má pršať. Schovajte, čo nemá zmoknúť.",
            "Dobré ráno. Dnes bude pršať.",
        )),
        "snow": ("Dnes bude snežiť", "Zobraziť", (
            "Dnes má snežiť. Obujte si teplé topánky.",
            "Dnes bude snežiť. Rátajte s dlhšou cestou.",
            "Dnes má snežiť. Možno bude treba odhrnúť chodník.",
            "Dobré ráno. Dnes má snežiť.",
        )),
        "storm": ("Dnes môžu byť búrky", "Zobraziť", (
            "Dnes majú byť búrky. Pred odchodom zatvorte okná.",
            "Dnes môže prísť búrka. Stiahnite markízu.",
            "Dnes majú byť búrky. Sledujte počasie.",
            "Dnes môže prísť búrka. Odpojte, čo nepotrebujete.",
        )),
        "heat": ("Horúci deň", "Zobraziť", (
            "Dnes bude až {hodnota}. Nezabudnite piť.",
            "Čaká nás horúci deň, až {hodnota}. Zatiahnite včas žalúzie.",
            "Dnes bude až {hodnota}. Nikoho nenechávajte v aute.",
            "Dnes bude horúco, až {hodnota}. Polejte kvety.",
        )),
        "wind": ("Silný vietor", "Zobraziť", (
            "Fúka silný vietor, {hodnota}. Stiahnite markízu.",
            "Vonku silno fúka. Zatvorte okná.",
            "Fúka silný vietor, {hodnota}. Odložte veci z terasy.",
            "Silný vietor, {hodnota}. Vonku buďte opatrní.",
        )),
        "frost": ("Vonku mrzne", "Zobraziť", (
            "Vonku je {hodnota}. Cesty môžu byť klzké.",
            "Vonku je zima, {hodnota}. Teplo sa oblečte.",
            "Prichádza mráz. Schovajte kvety.",
            "Vonku je {hodnota}. Rátajte s čistením skiel na aute.",
        )),
        "arrived": ("Niekto prišiel domov", "Zobraziť", (
            "{name} je doma.",
            "Práve je doma {name}.",
            "Vitaj doma, {name}.",
            "Ahoj, {name}, dobre, že si späť.",
        )),
        "bell": ("Niekto zvoní", "Prejsť na kameru", (
            "Niekto zvoní.",
            "Niekto je pri dverách.",
            "Zvoní zvonček. Otvorí niekto?",
            "Máte návštevu.",
        )),
        "mail": ("Prišla pošta", "Zobraziť", (
            "Prišla pošta.",
            "V schránke niečo pribudlo.",
            "Bol tu poštár.",
            "Máte poštu. Vyberie ju niekto?",
        )),
        "waste": ("Zajtrajší vývoz smetí", "Zobraziť", (
            "Zajtra vyvážajú smeti.",
            "Zajtra vyvážajú: {udalosť}.",
            "Nezabudnite, zajtra vyvážajú smeti.",
            "Vyložte, prosím, smeti. Zajtra ich vyvážajú.",
        )),
        "event": ("Zajtra v kalendári", "Zobraziť", (
            "Zajtra: {udalosť}.",
            "Nezabudnite, zajtra je {udalosť}.",
            "V kalendári máte na zajtra: {udalosť}.",
            "Zajtra je {udalosť}. Je všetko pripravené?",
        )),
        "battery": ("Slabá batéria", "Zobraziť", (
            "Slabá batéria: {zoznam}.",
            "Vymeňte, prosím, batériu: {zoznam}.",
            "Čoskoro prestane fungovať, má slabú batériu: {zoznam}.",
            "Treba kúpiť batérie. {zoznam}.",
        )),
        "offline": ("Nedostupné zariadenie", "Zobraziť", (
            "Neodpovedá: {zoznam}.",
            "Bez spojenia už {trvanie}: {zoznam}.",
            "Skontrolujte, prosím, neodpovedá: {zoznam}.",
            "Niečo nefunguje. {zoznam}.",
        )),
        "robot": ("Robot potrebuje pomoc", "Zobraziť", (
            "{name}: treba pomoc.",
            "{name} hlási problém.",
            "{name} stojí a nevie pokračovať. Pozrie sa na to niekto?",
            "{name}: niečo sa zaseklo.",
        )),
        "plant": ("Smädné rastliny", "Zobraziť", (
            "Treba poliať: {zoznam}.",
            "Smädné rastliny: {zoznam}.",
            "Pôda je suchá: {zoznam}.",
            "Nezabudnite poliať rastliny. {zoznam}.",
        )),
        "car": ("Auto je nabité", "Zobraziť", (
            "Auto je nabité na {hodnota}.",
            "Nabíjanie je hotové, auto má {hodnota}.",
            "Auto je pripravené na cestu. Má {hodnota}.",
            "Auto je nabité. Odpojí ho niekto?",
        )),
    },
}  # fmt: skip

# Words that describe the sensor, not the thing it watches.
_SENSOR_WORDS = re.compile(
    r"\s*[-–(]?\s*\b(?:contact sensor|contact|sensor|state|kontakt|senzor|snímač|stav)\b\)?\s*$",
    re.IGNORECASE,
)


def pick_language(language: str | None) -> str:
    """Return a supported language for a Home Assistant language code."""
    code = (language or "en").lower().replace("_", "-").split("-")[0]
    return code if code in LANGUAGES else "en"


def title(template: str, language: str) -> str:
    """Return the default title of an alert."""
    return _TEXTS[pick_language(language)][template][0]


def button(template: str, language: str) -> str:
    """Return the default text of the pop-up button."""
    return _TEXTS[pick_language(language)][template][1]


def uses_place(template: str) -> bool:
    """Is the alert about a room rather than about a device?"""
    return any("{place}" in text for text in _TEXTS["en"][template][2])


def is_named(template: str) -> bool:
    """Does any sentence say the name of the device or of the room?"""
    sentences = _TEXTS["en"][template][2]
    if not sentences:
        return template != "fridge"
    words = ("{name}", "{name_low}", "{place}", "{list}")
    return any(word in text for text in sentences for word in words)


def clean_name(name: str) -> str:
    """Remove trailing words such as "contact sensor" from a device name."""
    cleaned = _SENSOR_WORDS.sub("", name).strip(" -–")
    return cleaned or name.strip()


def _lower_first(text: str) -> str:
    # Keep abbreviations and names like "TV" as they are.
    if len(text) > 1 and text[1].isupper():
        return text
    return text[:1].lower() + text[1:]


def _english_fridge(name: str) -> str:
    return "The freezer" if "freezer" in name.lower() else "The fridge"


def _slovak_opening(template: str, name: str) -> tuple[str, str]:
    """Return a name that sounds natural, and which sentences go with it."""
    low = name.lower()
    if template == "fridge":
        return ("Mraznička" if "mraz" in low else "Chladnička"), "sk_one"
    if template == "gate":
        if "vráta" in low:
            return name, "sk_many"
        known = any(word in low for word in ("brán", "gará"))
        return (name if known else f"Brána {name}"), "sk_one"
    if template == "window":
        if "okná" in low:
            return name, "sk_many"
        return (name if "okn" in low else f"Okno {name}"), "sk_neuter"
    return (name if "dver" in low else f"Dvere {name}"), "sk_many"


def suggestions(
    template: str, name: str, language: str, *, area: str = ""
) -> list[str]:
    """Return sentences to choose from, with the device name filled in."""
    lang = pick_language(language)
    name = clean_name(name)
    place = area or name
    sentences = _TEXTS[lang][template][2]
    if not sentences:
        if lang == "sk":
            name, key = _slovak_opening(template, name)
        else:
            name, key = (_english_fridge(name) if template == "fridge" else name), "en"
        sentences = _OPEN[key]
    if lang == "en" and template not in ("arrived", "fridge"):
        name = name if name.lower().startswith("the ") else f"the {_lower_first(name)}"
    first = name[:1].upper() + name[1:]
    low = name if template == "arrived" else _lower_first(name)
    return [
        sentence.replace("{name_low}", low)
        .replace("{name}", first)
        .replace("{place}", place)
        for sentence in sentences
    ]


def _split(seconds: float) -> list[tuple[int, str]]:
    seconds = max(1, int(seconds))
    if seconds < 60:
        return [(seconds, "second")]
    minutes = seconds // 60
    if minutes < 60:
        return [(minutes, "minute")]
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        # Nobody needs "7 hours and 13 minutes".
        if hours < 3 and minutes >= 5:
            return [(hours, "hour"), (minutes // 5 * 5, "minute")]
        return [(hours, "hour")]
    return [(hours // 24, "day")]


def format_duration(seconds: float, language: str, *, spoken: bool = False) -> str:
    """Return a duration in natural words, for example "2 minúty"."""
    lang = pick_language(language)
    parts = []
    for count, unit in _split(seconds):
        if lang == "sk":
            forms = _SK_UNITS[unit]
            word = forms[0] if count == 1 else forms[1] if count < 5 else forms[2]
            number = _SK_SPOKEN[unit].get(count, count) if spoken else count
            parts.append(f"{number} {word}")
        else:
            parts.append(f"{count} {unit}{'' if count == 1 else 's'}")
    return (" a " if lang == "sk" else " and ").join(parts)


def join_names(names: list[str], language: str) -> str:
    """Return "a, b and c", and only the first few of many."""
    sk = pick_language(language) == "sk"
    names = list(dict.fromkeys(names))
    if len(names) > 5:
        rest = len(names) - 4
        return ", ".join(names[:4]) + (
            f" a ďalšie, spolu ešte {rest}" if sk else f" and {rest} more"
        )
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + (" a " if sk else " and ") + names[-1]


def format_value(value: float, unit: str, language: str) -> str:
    """Return a measured value, for example "17,5 °C"."""
    text = f"{value:.0f}" if abs(value) >= 100 else f"{round(value, 1):g}"
    if pick_language(language) == "sk":
        text = text.replace(".", ",")
    return f"{text} {unit}".strip()


def render(
    sentence: str,
    language: str,
    *,
    seconds: float = 0,
    event: str = "",
    names: str = "",
    value: str = "",
    spoken: bool = False,
) -> str:
    """Fill in the values that change."""
    duration = format_duration(seconds, language, spoken=spoken)
    if spoken:
        # Not every voice can read units.
        for unit, words in _UNITS[pick_language(language)].items():
            value = value.replace(unit, words)
    text = _DURATION.sub(lambda _: duration, sentence)
    text = _LIST.sub(lambda _: names, text)
    text = _VALUE.sub(lambda _: value, text)
    return _EVENT.sub(lambda _: event, text).strip()
