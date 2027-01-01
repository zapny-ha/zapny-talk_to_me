<img src="custom_components/zapny_talk_to_me/brand/icon.png" alt="" width="96">

# Zapny Talk to Me

Integrácia pre Home Assistant, vďaka ktorej dom povie ľuďom, čo potrebujú vedieť: brána ostala otvorená, chladnička nie je zavretá, zajtra vyvážajú smeti. Vyberieš si hotové upozornenie, upravíš vetu a zapneš ho. Netreba na to YAML ani blueprint.

[English version](README.md)

![Karta Upozornenia s upozornením na otvorenú bránu](docs/images/panel.png)

## Čo robí

Integrácia nájde v dome vhodné zariadenia a ponúkne len upozornenia, ktoré tam môžu fungovať. **Nič sa nezapne, kým to nezapneš.**

Táto verzia pozná:

- otvorenú bránu, garáž alebo dvere
- otvorenú chladničku alebo mrazničku
- zajtrajší vývoz smetí z kalendára alebo zo senzora s dátumom

Pri každom upozornení si zvolíš:

- **Kedy:** ako dlho musí problém trvať, v ktorých hodinách sa môže ozvať, koľkokrát a po akom čase sa zopakuje
- **Ako sa dom ozve:** povie vetu, zahrá zvuk alebo ostane potichu
- **Kde:** jeden alebo viac reproduktorov, každý s vlastnou hlasitosťou
- **Na obrazovke:** okno nad ktoroukoľvek stránkou Home Assistanta, ako dlho zostane a tlačidlo, ktoré otvorí správny view
- **Prepnutie na view:** obrazovka, napríklad tablet na stene, sama otvorí zvolený view. Funguje to len na obrazovkách, kde to povolíš.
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

1. Otvor **Návrhy** a pri upozornení zvoľ **Nastaviť**.
2. Vyber vetu a uprav si ju. Namiesto `{trvanie}` dom povie, ako dlho problém trvá, namiesto `{udalosť}` názov udalosti z kalendára.
3. Vyber reproduktor a stlač **Vyskúšať**.
4. Stlač **Uložiť** a potom **Zapnúť**.

Ak sa má tablet na stene sám prepínať, otvor na ňom **Talk to Me → Nastavenia → Táto obrazovka** a povoľ to tam.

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

## Súkromie

Integrácia beží v tvojom Home Assistante. Nepotrebuje účet ani AI a údaje o domácnosti nikam neposiela. Dve veci závisia od toho, čo si zvolíš:

- hlas na čítanie textu môže byť cloudová služba. Piper beží lokálne.
- oznámenie do mobilu môže ísť cez Google alebo Apple

## Jazyky

Angličtina a slovenčina. Texty panela sú v `frontend/i18n.js`, navrhované vety v `texts.py` a názvy entít v `translations`.

## Ako vznikla

Kód vznikol s pomocou AI. Má automatické testy, hlavne na opakovanie, nočný pokoj, reštart a nedostupné zariadenia. Bežala aj v skutočnom Home Assistante so simulovanými zariadeniami. Ak sa u teba niečo správa čudne, [napíš o tom](https://github.com/zapny-ha/zapny-talk_to_me/issues).

Zvuky vytvoril skript `tools/make_sounds.py`, nie sú nahraté ani stiahnuté.

## Licencia

[MIT](LICENSE)
