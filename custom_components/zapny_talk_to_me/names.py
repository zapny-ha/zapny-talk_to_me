"""Suggest how the home should call a device.

Devices often have English names and the home speaks Slovak. A small dictionary
covers usual names. When any word is not in it, nothing is suggested, because a
half-translated name is worse than the original. Names in Home Assistant are
never changed, and the user sees every suggestion before it is used.
"""

from __future__ import annotations

import re

from .templates import plain

# room: how it is called, where something is, where a door leads
_PLACES = {
    "kitchen": ("Kuchyňa", "v kuchyni", "do kuchyne"),
    "living room|livingroom|lounge": ("Obývačka", "v obývačke", "do obývačky"),
    "dining room": ("Jedáleň", "v jedálni", "do jedálne"),
    "bedroom|master bedroom": ("Spálňa", "v spálni", "do spálne"),
    "kids room|kids bedroom|children room|childrens room|nursery|kid room": (
        "Detská izba", "v detskej izbe", "do detskej izby",
    ),
    "guest room|guest bedroom": ("Hosťovská izba", "v hosťovskej izbe", "do hosťovskej izby"),
    "bathroom|bath": ("Kúpeľňa", "v kúpeľni", "do kúpeľne"),
    "toilet|wc|restroom": ("Toaleta", "na toalete", "na toaletu"),
    "corridor|hallway|hall": ("Chodba", "na chodbe", "na chodbu"),
    "entrance|entry|entryway|foyer": ("Vchod", "pri vchode", "ku vchodu"),
    "stairs|staircase|stairway": ("Schody", "na schodoch", "na schody"),
    "office|study": ("Pracovňa", "v pracovni", "do pracovne"),
    "garage": ("Garáž", "v garáži", "do garáže"),
    "basement|cellar": ("Pivnica", "v pivnici", "do pivnice"),
    "attic|loft": ("Podkrovie", "v podkroví", "do podkrovia"),
    "pantry": ("Komora", "v komore", "do komory"),
    "laundry|laundry room|utility room": ("Práčovňa", "v práčovni", "do práčovne"),
    "boiler room": ("Kotolňa", "v kotolni", "do kotolne"),
    "closet|wardrobe|dressing room": ("Šatník", "v šatníku", "do šatníka"),
    "workshop": ("Dielňa", "v dielni", "do dielne"),
    "terrace|patio": ("Terasa", "na terase", "na terasu"),
    "balcony": ("Balkón", "na balkóne", "na balkón"),
    "garden|backyard": ("Záhrada", "v záhrade", "do záhrady"),
    "yard": ("Dvor", "na dvore", "na dvor"),
    "driveway": ("Príjazdová cesta", "na príjazdovej ceste", "na príjazdovú cestu"),
    "outdoor|outside": ("Vonku", "vonku", "von"),
    "upstairs|first floor": ("Poschodie", "na poschodí", "na poschodie"),
    "downstairs|ground floor": ("Prízemie", "na prízemí", "na prízemie"),
}  # fmt: skip

_THINGS = {
    "light|lights|lighting": "Svetlo",
    "ceiling light|ceiling lamp|ceiling": "Stropné svetlo",
    "lamp": "Lampa",
    "table lamp|desk lamp|desk light": "Stolová lampa",
    "floor lamp": "Stojaca lampa",
    "bedside lamp|bedside light|nightstand lamp|night light": "Nočná lampa",
    "wall light|wall lamp": "Nástenné svetlo",
    "led strip|light strip|led|strip|strip light|led light": "LED pásik",
    "chandelier": "Luster",
    "door": "Dvere",
    "front door|main door|entrance door|entry door": "Vchodové dvere",
    "back door|rear door": "Zadné dvere",
    "balcony door": "Balkónové dvere",
    "terrace door|patio door": "Terasové dvere",
    "sliding door": "Posuvné dvere",
    "window|windows": "Okno",
    "roof window|skylight": "Strešné okno",
    "gate|main gate|front gate|entrance gate": "Brána",
    "driveway gate": "Príjazdová brána",
    "garage door|garage gate": "Garážová brána",
    "blind|blinds|venetian blind|venetian blinds": "Žalúzie",
    "shutter|shutters|roller shutter|roller blind|roller|shade|shades": "Roleta",
    "curtain|curtains|drape|drapes": "Závesy",
    "awning": "Markíza",
    "lock|door lock|smart lock": "Zámok",
    "front door lock": "Zámok vchodových dverí",
    "fridge|refrigerator": "Chladnička",
    "freezer": "Mraznička",
    "washer|washing machine|clothes washer": "Práčka",
    "dryer|tumble dryer|clothes dryer": "Sušička",
    "dishwasher": "Umývačka riadu",
    "oven": "Rúra",
    "stove|cooker|hob|cooktop": "Sporák",
    "kettle": "Kanvica",
    "coffee machine|coffee maker|coffee": "Kávovar",
    "toaster": "Hriankovač",
    "microwave": "Mikrovlnka",
    "iron": "Žehlička",
    "hair dryer|hairdryer": "Fén",
    "curling iron": "Kulma",
    "heater": "Ohrievač",
    "heating|radiator|thermostat": "Kúrenie",
    "floor heating|underfloor heating": "Podlahové kúrenie",
    "air conditioner|air conditioning|ac|aircon": "Klimatizácia",
    "fan": "Ventilátor",
    "tv|television": "Televízor",
    "android tv|apple tv|smart tv": "Televízor",
    "computer|pc": "Počítač",
    "printer": "Tlačiareň",
    "plug|smart plug|socket|outlet|power plug": "Zásuvka",
    "doorbell": "Zvonček",
    "mailbox|letterbox|letter box|post box": "Schránka",
    "vacuum|robot vacuum|vacuum cleaner": "Vysávač",
    "mower|lawn mower|robot mower": "Kosačka",
    "water leak|leak|water": "Voda",
    "smoke|smoke detector|smoke alarm": "Detektor dymu",
    "gas|gas detector": "Detektor plynu",
    "carbon monoxide|co detector": "Detektor oxidu uhoľnatého",
    "sink|under sink": "Drez",
    "boiler|water heater": "Bojler",
    "alarm": "Alarm",
    "car": "Auto",
    "plant|plants": "Rastlina",
    "temperature": "Teplota",
    "humidity": "Vlhkosť",
    "battery|battery level": "Batéria",
}

_DETAILS = {
    "left": "vľavo",
    "right": "vpravo",
    "upper|top": "hore",
    "lower|bottom": "dole",
    "middle|center|centre": "v strede",
}

_SILENT = {"the", "sensor", "contact", "smart", "state", "my", "detector", "switch"}


def _table(source: dict) -> dict[str, object]:
    return {
        phrase: value
        for phrases, value in source.items()
        for phrase in phrases.split("|")
    }


_KNOWN = {
    **{phrase: ("place", value) for phrase, value in _table(_PLACES).items()},
    **{phrase: ("thing", value) for phrase, value in _table(_THINGS).items()},
    **{phrase: ("detail", value) for phrase, value in _table(_DETAILS).items()},
}
_LONGEST = max(len(phrase.split()) for phrase in _KNOWN)


def translate(name: str, language: str) -> str | None:
    """Return a Slovak name for a usual English one, or None when not sure."""
    if language != "sk":
        return None
    words = re.findall(r"[a-z]+|\d+", plain(name).replace("'", ""))
    found: dict[str, list] = {"place": [], "thing": [], "detail": [], "number": []}
    at = 0
    while at < len(words):
        for length in range(min(_LONGEST, len(words) - at), 0, -1):
            if known := _KNOWN.get(" ".join(words[at : at + length])):
                found[known[0]].append(known[1])
                at += length
                break
        else:
            if words[at].isdigit():
                found["number"].append(words[at])
            elif words[at] not in _SILENT:
                return None
            at += 1
    places, things = found["place"], found["thing"]
    if len(things) > 1 or len(places) > 2 or not (things or places):
        return None
    if things:
        doors = things[0] == "Dvere"
        parts = [
            things[0],
            *found["detail"],
            *(
                place[2 if doors and index == 0 else 1]
                for index, place in enumerate(places)
            ),
        ]
    else:
        parts = [places[0][0], *(place[1] for place in places[1:]), *found["detail"]]
    return " ".join([*parts, *found["number"]])
