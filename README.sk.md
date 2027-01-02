<img src="custom_components/zapny_talk_to_me/brand/icon.png" alt="" width="96">

# Zapny Talk to Me

Integrácia pre Home Assistant, vďaka ktorej dom povie ľuďom, čo potrebujú vedieť: brána ostala otvorená, chladnička nie je zavretá, zajtra vyvážajú smeti. Vyberieš si hotové upozornenie, upravíš vetu a zapneš ho. Netreba na to YAML ani blueprint.

[English version](README.md)

![Karta Upozornenia s upozornením na otvorenú bránu](docs/images/panel.png)

## Čo robí

Integrácia nájde v dome vhodné zariadenia a ponúkne len upozornenia, ktoré tam môžu fungovať. **Nič sa nezapne, kým to nezapneš.**

Táto verzia pozná:

- **Dvere a okná:** otvorená brána, dvere alebo okno, žalúzie otvorené po zotmení, odomknuté dvere, večerná kontrola, niečo ostalo otvorené a nikto nie je doma, otvorené okno pri kúrení alebo v daždi
- **Bezpečnosť:** únik vody, dym, oxid uhoľnatý, plyn, nezapnutý alarm v prázdnom dome
- **Svetlá a spotrebiče:** svetlo svieti pridlho, cez deň alebo v prázdnom dome, hotová práčka, sušička či umývačka, zabudnutý spotrebič, televízor alebo kúrenie v prázdnom dome
- **Kuchyňa, vzduch a teplo:** otvorená alebo teplá chladnička, teplá mraznička, vydýchaný vzduch, prach, vlhko, sucho, zima, teplo
- **Počasie:** ranná námraza, dnešný dážď, sneh, búrky alebo horúčava, silný vietor, mráz vonku
- **Ľudia a kalendár:** niekto prišiel domov, niekto zvoní, prišla pošta, zajtrajší vývoz smetí, zajtrajšia udalosť
- **Údržba:** slabá batéria, nedostupné zariadenie, zaseknutý vysávač alebo kosačka, smädné rastliny, nabité auto

Návrhy sú zoradené podľa týchto skupín a dajú sa zúžiť na jednu miestnosť. Svetlá, zásuvky a prehrávače, ktoré v poslednom čase nikto nepoužil, čakajú za tlačidlom. Niektoré upozornenia sledujú naraz viac zariadení, napríklad všetky svetlá.

**Bezpečnostné upozornenia sú len správa navyše.** Nenahrádzajú skutočný detektor s vlastnou sirénou.

Pri každom upozornení si zvolíš:

- **Kedy:** ako dlho musí problém trvať, v ktorých hodinách sa môže ozvať, či mlčí cez víkend, štátne sviatky a školské prázdniny, koľkokrát a po akom čase sa zopakuje
- **Ako sa dom ozve:** povie vetu, zahrá zvuk alebo ostane potichu
- **Kde:** jeden alebo viac reproduktorov, každý s vlastnou hlasitosťou
- **Na obrazovke:** okno nad ktoroukoľvek stránkou Home Assistanta, ako dlho zostane a tlačidlo, ktoré otvorí správny view
- **Prepnutie na view:** obrazovka, napríklad tablet na stene, sama otvorí zvolený view. Funguje to len na obrazovkách, kde to povolíš, a pri každom upozornení vieš vybrať, na ktorých.
- **V mobile:** oznámenie do telefónov, ktoré vyberieš

Má nočný pokoj, vypínač pre každé upozornenie aj pre všetky naraz a tlačidlo na vyskúšanie.

![Okno s vetou, že brána je otvorená 10 minút](docs/images/popup.png)

## Čo potrebuješ

- Home Assistant 2026.10 alebo novší
- reproduktor v Home Assistante, ak ti nestačia okná a oznámenia
- hlas na čítanie textu, napríklad Piper, ak má dom hovoriť vety. Zvuky fungujú aj bez neho.
- aplikáciu Home Assistant v telefóne, ak chceš oznámenia do mobilu

## Inštalácia

1. V Marketplace (HACS) otvor ponuku vpravo hore a zvoľ **Vlastné repozitáre**.
2. Pridaj `https://github.com/zapny-ha/zapny-talk_to_me` s typom **Integrácia**.
3. Nájdi **Zapny Talk to Me**, stiahni ho a reštartuj Home Assistant.
4. Choď do **Nastavenia → Zariadenia a služby → Pridať integráciu** a vyber **Zapny Talk to Me**.
5. V bočnom menu otvor **Talk to Me**.

Bez Marketplace skopíruj priečinok `custom_components/zapny_talk_to_me` do `custom_components` vo svojej konfigurácii a pokračuj reštartom.

## Prvé upozornenie

1. Otvor **Návrhy** a pri upozornení ťukni na zariadenie alebo na **Nastaviť**.
2. Vyber vetu a uprav si ju. Namiesto `{trvanie}` dom povie, ako dlho problém trvá, namiesto `{udalosť}` názov udalosti z kalendára, namiesto `{zoznam}` ktoré zariadenia to sú a namiesto `{hodnota}` nameranú hodnotu.
3. Vyber reproduktor a stlač **Vyskúšať**.
4. Stlač **Uložiť** a potom **Zapnúť**.

Ak sa má tablet na stene sám prepínať, otvor na ňom **Talk to Me → Nastavenia → Táto obrazovka** povoľ to tam a obrazovku pomenuj. Potom ju vyber pri upozornení, alebo nechaj upozornenie pre všetky obrazovky, ktoré to majú povolené.

## Dobré vedieť

- **Nočný pokoj** je na začiatku od 22:00 do 6:30. Reproduktory a obrazovky ostanú v pokoji a problém, ktorý trvá aj ráno, dom povie raz. Do mobilu príde oznámenie aj v noci. Jednotlivému upozorneniu môžeš dovoliť ozvať sa aj v noci.
- **Nedostupné zariadenie dom nehlási ako otvorené.** Ak sa vráti do 10 minút, upozornenie pokračuje. Po dlhšom výpadku začína odznova.
- **Po reštarte** dom neopakuje, čo už povedal.
- **Zazvonenie pred vetou** je vypnuté. Pri každom upozornení sa dá zapnúť. Music Assistant na začiatku zvoní pred každým hlásením, integrácia ho preto požiada, aby to nerobil.
- **Keď nefunguje žiadny zvolený reproduktor**, správu nájdeš medzi upozorneniami v Home Assistante.
- **Skrytie okna** ho skryje na všetkých obrazovkách.
- **Každý v domácnosti** môže upozornenia zapínať, vypínať, vyskúšať a skrývať okná. Meniť a odstraňovať ich môže iba správca.
- Každé upozornenie má aj vypínač, tlačidlo a senzor, ktoré môžeš použiť na dashboarde alebo vo vlastných automatizáciách.
- Ak prehliadač beží na pozadí, napríklad v zamknutom telefóne, okno sa tam neukáže. Na to slúži oznámenie do mobilu.
- **Obrazovku, ktorá má povolené prepínanie,** si integrácia pamätá pod názvom, ktorý jej dáš. Zabudne ju, keď sa 30 dní nepoužila a nepotrebuje ju žiadne upozornenie.
- **Počasie:** domov používa počasie, ktoré už máš v Home Assistante, a sám nič nesťahuje. Námrazu priamo nikto nehlási, preto je to odhad z teploty, vlhkosti a zrážok.
- **Noc:** každé upozornenie sa môže riadiť nočným pokojom, mlčať, počkať do rána alebo sa ozvať aj v noci. Voda, dym, oxid uhoľnatý a plyn sa v noci ozvú od začiatku.
- **Voľné dni:** štátne sviatky a školské prázdniny počíta integrácia priamo u teba doma z knižnice [holidays](https://pypi.org/project/holidays/), podľa krajiny v Home Assistante. V nastaveniach vieš zmeniť krajinu, vybrať kraj alebo použiť vlastný kalendár z Home Assistanta. Keď termíny nepozná, upozornenie sa ozve ako v bežný deň a panel ti to povie. Upozornenia na vodu, dym a plyn na pracovný deň nikdy nečakajú.
- **Jazyky:** angličtina, slovenčina, čeština, nemčina, poľština a maďarčina. Jedna voľba v nastaveniach zmení panel, vety aj názvy v návrhoch; uložené upozornenia ostanú tak, ako ich máš napísané. Češtinu, nemčinu, poľštinu a maďarčinu preložila AI a čakajú na kontrolu rodeného hovoriaceho. Každý jazyk je jeden súbor v priečinku `languages`, takže opravu alebo nový jazyk sa dá ľahko poslať.
- **Názvy:** dom môže zariadenie volať inak než Home Assistant. K bežným anglickým názvom ponúkne názov v jazyku panela a ty si ho upravíš. V Home Assistante sa nič nepremenuje.

## Súkromie

Integrácia beží v tvojom Home Assistante. Nepotrebuje účet ani AI a údaje o domácnosti nikam neposiela. Dve veci závisia od toho, čo si zvolíš:

- hlas na čítanie textu môže byť cloudová služba. Piper beží lokálne.
- oznámenie do mobilu môže ísť cez Google alebo Apple

## Jazyky

Angličtina, slovenčina, čeština, nemčina, poľština a maďarčina. Texty panela, vety a názvy zariadení sú v `languages`, jeden súbor na jazyk, názvy entít v `translations`.

## Ako vznikla

Kód vznikol s pomocou AI. Má automatické testy, hlavne na opakovanie, nočný pokoj, reštart a nedostupné zariadenia. Bežala aj v skutočnom Home Assistante so simulovanými zariadeniami. Ak sa u teba niečo správa čudne, [napíš o tom](https://github.com/zapny-ha/zapny-talk_to_me/issues).

Zvuky vytvoril skript `tools/make_sounds.py`, nie sú nahraté ani stiahnuté.

## Licencia

[MIT](LICENSE)
