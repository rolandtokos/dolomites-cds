"""
MeteoTrentino sensor API válasz szerkezetének vizsgálata
=========================================================

Mit csinál ez a script?
-----------------------
Ez egy diagnosztikai segédscript.

A korábban letöltött MeteoTrentino sensor API raw válaszát
olvassa be:

    data/raw/stations/meteotrentino/
    meteotrentino_station_sensors_raw.txt

A script NEM módosít adatot, és NEM készít végleges
állomáslistát.

A célja kizárólag az, hogy megmutassa:

1. milyen formátumban érkezett a MeteoTrentino válasza,
2. mi a JSON legfelső szintű struktúrája,
3. milyen kulcsok találhatók az objektumokban,
4. hol szerepelnek az állomáskódok,
5. hogyan vannak tárolva a szenzorok.

Miért van erre szükség?
-----------------------
Az előző sensor-feldolgozó script gyanús eredményt adott:

- 101 állomásnál talált sensor-metaadatot,
- és ugyanezen 101 állomás mindegyikénél
  hőmérsékletet, csapadékot, szelet és légnyomást is talált.

Ez arra utal, hogy a parser valószínűleg túl nagy
szülőobjektumokat kapcsolt az egyes állomásokhoz.

Mielőtt továbbmennénk a historikus validációra,
meg kell ismernünk a hivatalos API válaszának pontos
struktúráját.

A script ezért csak néhány mintát ír ki a terminálra,
így a következő feldolgozó scriptet már a tényleges
adatstruktúrához tudjuk igazítani.
"""

from pathlib import Path

import html
import json
import xml.etree.ElementTree as ET


# ------------------------------------------------------------
# 1. INPUT FÁJL
# ------------------------------------------------------------

# Az előző script által változtatás nélkül elmentett
# MeteoTrentino sensor API válasz.
INPUT_FILE = Path(
    "data/raw/stations/meteotrentino/"
    "meteotrentino_station_sensors_raw.txt"
)


# ------------------------------------------------------------
# 2. DIAGNOSZTIKAI BEÁLLÍTÁSOK
# ------------------------------------------------------------

# Ennyi mintát írunk ki a terminálra.
#
# Nem szeretnénk a teljes API-választ kiönteni,
# mert az túl hosszú és nehezen áttekinthető lenne.
MAX_EXAMPLES = 8


# Egy értékből maximum ennyi karaktert jelenítünk meg.
MAX_VALUE_LENGTH = 500


# ------------------------------------------------------------
# 3. SZÖVEG RÖVIDÍTÉSE
# ------------------------------------------------------------

def shorten_value(
    value,
    max_length: int = MAX_VALUE_LENGTH,
) -> str:
    """
    Egy Python objektumot rövid, olvasható szöveggé alakít.

    Ha a reprezentáció túl hosszú, levágjuk,
    hogy a terminál-output áttekinthető maradjon.
    """

    text = repr(
        value
    )


    if len(text) <= max_length:

        return text


    return (
        text[
            :max_length
        ]
        +
        " ..."
    )


# ------------------------------------------------------------
# 4. ASMX VÁLASZ FELDOLGOZÁSA
# ------------------------------------------------------------

def parse_service_response(
    raw_content: bytes,
):
    """
    Feldolgozza a MeteoTrentino ASMX webservice válaszát.

    Az ASMX többféle formában adhat vissza adatot:

    - közvetlen JSON,
    - JSON-string,
    - XML-be csomagolt JSON.

    Ez ugyanazt az alaplogikát követi,
    mint az előző feldolgozó script,
    de itt kizárólag diagnosztikai célra használjuk.
    """

    # UTF-8 BOM esetén is helyesen dekódoljuk a fájlt.
    text = (
        raw_content
        .decode(
            "utf-8-sig",
            errors="replace",
        )
        .strip()
    )


    # --------------------------------------------------------
    # 4.1. KÖZVETLEN JSON PRÓBÁLKOZÁS
    # --------------------------------------------------------

    try:

        payload = json.loads(
            text
        )


        # Előfordulhat, hogy maga a JSON-válasz
        # egy újabb JSON-stringet tartalmaz.
        if isinstance(
            payload,
            str,
        ):

            nested_text = (
                html.unescape(
                    payload
                )
                .strip()
            )


            try:

                return json.loads(
                    nested_text
                )

            except json.JSONDecodeError:

                return payload


        return payload


    except json.JSONDecodeError:

        pass


    # --------------------------------------------------------
    # 4.2. XML-BE CSOMAGOLT JSON PRÓBÁLKOZÁS
    # --------------------------------------------------------

    try:

        root = ET.fromstring(
            text
        )

    except ET.ParseError as error:

        raise ValueError(
            "A raw válasz sem JSON-ként, "
            "sem XML-ként nem értelmezhető."
        ) from error


    json_candidates = []


    # Az XML minden elemében megnézzük,
    # található-e JSON-nak látszó szöveg.
    for element in root.iter():

        if element.text is None:

            continue


        candidate = (
            html.unescape(
                element.text
            )
            .strip()
        )


        if (
            candidate.startswith("{")
            or
            candidate.startswith("[")
        ):

            json_candidates.append(
                candidate
            )


    if not json_candidates:

        raise ValueError(
            "Az XML-ben nem található JSON-tartalom."
        )


    # A leghosszabb JSON-rész várhatóan
    # maga a teljes API-válasz.
    json_text = max(
        json_candidates,
        key=len,
    )


    return json.loads(
        json_text
    )


# ------------------------------------------------------------
# 5. STRUKTÚRA KIÍRÁSA
# ------------------------------------------------------------

def inspect_value(
    value,
    level: int = 0,
    label: str = "ROOT",
) -> None:
    """
    Rekurzívan, de korlátozott mélységben megmutatja
    egy JSON objektum szerkezetét.

    A cél nem a teljes adat kiírása,
    hanem annak felismerése, hogy például:

        FeatureCollection
            -> features
                -> properties
                    -> station_code
                    -> sensors

    vagy valamilyen más struktúra érkezett-e.
    """

    indent = (
        "  "
        *
        level
    )


    print(
        f"{indent}{label}: "
        f"{type(value).__name__}"
    )


    # Három szintnél mélyebbre nem megyünk,
    # mert ott már nagyon nagy lehetne az output.
    if level >= 3:

        return


    # --------------------------------------------------------
    # DICTIONARY
    # --------------------------------------------------------

    if isinstance(
        value,
        dict,
    ):

        print(
            f"{indent}  Kulcsok: "
            f"{list(value.keys())}"
        )


        # Legfeljebb néhány mezőt mutatunk meg.
        for key, nested_value in list(
            value.items()
        )[:MAX_EXAMPLES]:

            inspect_value(
                nested_value,
                level + 1,
                str(key),
            )


    # --------------------------------------------------------
    # LISTA
    # --------------------------------------------------------

    elif isinstance(
        value,
        list,
    ):

        print(
            f"{indent}  Elemek száma: "
            f"{len(value)}"
        )


        # Csak az első néhány elemet vizsgáljuk.
        for index, nested_value in enumerate(
            value[
                :MAX_EXAMPLES
            ]
        ):

            inspect_value(
                nested_value,
                level + 1,
                f"[{index}]",
            )


    # --------------------------------------------------------
    # EGYSZERŰ ÉRTÉK
    # --------------------------------------------------------

    else:

        print(
            f"{indent}  Érték: "
            f"{shorten_value(value)}"
        )


# ------------------------------------------------------------
# 6. FEATURE / OBJEKTUM MINTÁK KERESÉSE
# ------------------------------------------------------------

def print_object_examples(
    payload,
) -> None:
    """
    Megkeresi és kiírja a JSON-struktúrában található
    első néhány dictionary objektumot.

    Így pontosan látni fogjuk az eredeti mezőneveket
    és a sensor-listák tényleges formátumát.
    """

    objects = []


    def walk(
        value,
    ) -> None:

        if isinstance(
            value,
            dict,
        ):

            objects.append(
                value
            )


            for nested_value in value.values():

                walk(
                    nested_value
                )


        elif isinstance(
            value,
            list,
        ):

            for nested_value in value:

                walk(
                    nested_value
                )


    walk(
        payload
    )


    print()

    print(
        "============================================"
    )

    print(
        "DICTIONARY OBJEKTUM MINTÁK"
    )

    print(
        "============================================"
    )


    print(
        f"Összes dictionary objektum: "
        f"{len(objects)}"
    )


    # Az első néhány objektum teljes kulcslistáját
    # és rövidített tartalmát mutatjuk meg.
    for index, object_value in enumerate(
        objects[
            :MAX_EXAMPLES
        ],
        start=1,
    ):

        print()

        print(
            f"--- OBJEKTUM #{index} ---"
        )


        print(
            f"Kulcsok: "
            f"{list(object_value.keys())}"
        )


        for key, value in object_value.items():

            print(
                f"  {key}: "
                f"{shorten_value(value)}"
            )


# ------------------------------------------------------------
# 7. ÁLLOMÁSKÓDOS OBJEKTUMOK KERESÉSE
# ------------------------------------------------------------

def print_station_code_examples(
    payload,
) -> None:
    """
    Olyan dictionary objektumokat keres,
    amelyek szövegében MeteoTrentino Txxxx
    formátumú állomáskód szerepel.

    Ez segít megérteni, pontosan melyik objektumszinten
    van együtt:

    - az állomáskód,
    - és a hozzá tartozó szenzorlista.
    """

    import re


    matching_objects = []


    def walk(
        value,
    ) -> None:

        if isinstance(
            value,
            dict,
        ):

            serialized = json.dumps(
                value,
                ensure_ascii=False,
            )


            codes = sorted(
                set(
                    re.findall(
                        r"\bT\d{4}\b",
                        serialized,
                        flags=re.IGNORECASE,
                    )
                )
            )


            if codes:

                matching_objects.append(
                    (
                        codes,
                        value,
                    )
                )


            for nested_value in value.values():

                walk(
                    nested_value
                )


        elif isinstance(
            value,
            list,
        ):

            for nested_value in value:

                walk(
                    nested_value
                )


    walk(
        payload
    )


    print()

    print(
        "============================================"
    )

    print(
        "ÁLLOMÁSKÓDOT TARTALMAZÓ OBJEKTUMOK"
    )

    print(
        "============================================"
    )


    print(
        f"Talált objektumok száma: "
        f"{len(matching_objects)}"
    )


    # Csak azokat a példákat írjuk ki,
    # ahol kevés állomáskód szerepel.
    #
    # A több száz állomást tartalmazó szülőobjektum
    # számunkra nem hasznos.
    useful_examples = [
        item
        for item in matching_objects
        if len(
            item[0]
        )
        <=
        3
    ]


    for index, (
        codes,
        object_value,
    ) in enumerate(
        useful_examples[
            :MAX_EXAMPLES
        ],
        start=1,
    ):

        print()

        print(
            f"--- ÁLLOMÁSOBJEKTUM #{index} ---"
        )


        print(
            f"Állomáskód(ok): "
            f"{codes}"
        )


        print(
            f"Kulcsok: "
            f"{list(object_value.keys())}"
        )


        for key, value in object_value.items():

            print(
                f"  {key}: "
                f"{shorten_value(value)}"
            )


# ------------------------------------------------------------
# 8. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Beolvassa és diagnosztikai szempontból
    megvizsgálja a MeteoTrentino sensor API raw válaszát.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO SENSOR PAYLOAD VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    # Ellenőrizzük, hogy az előző script
    # valóban létrehozta-e a raw fájlt.
    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            "Nem található a sensor API raw fájl: "
            f"{INPUT_FILE}"
        )


    # A raw fájlt bináris formában olvassuk,
    # hogy ugyanazt a tartalmat kapjuk,
    # amit a szerver visszaadott.
    raw_content = (
        INPUT_FILE
        .read_bytes()
    )


    print(
        f"Raw fájl mérete: "
        f"{len(raw_content):,} byte"
    )


    # Feldolgozzuk az ASMX választ.
    payload = parse_service_response(
        raw_content
    )


    print(
        f"Legfelső szint típusa: "
        f"{type(payload).__name__}"
    )


    # --------------------------------------------------------
    # ÁLTALÁNOS STRUKTÚRA
    # --------------------------------------------------------

    print()

    print(
        "============================================"
    )

    print(
        "JSON STRUKTÚRA"
    )

    print(
        "============================================"
    )


    inspect_value(
        payload
    )


    # --------------------------------------------------------
    # OBJECT MINTÁK
    # --------------------------------------------------------

    print_object_examples(
        payload
    )


    # --------------------------------------------------------
    # ÁLLOMÁSKÓDOS OBJECT MINTÁK
    # --------------------------------------------------------

    print_station_code_examples(
        payload
    )


    print()

    print(
        "============================================"
    )

    print(
        "DIAGNOSZTIKA ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )


# ------------------------------------------------------------
# 9. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# A main() csak akkor fut le,
# ha ezt a fájlt közvetlenül indítjuk.
if __name__ == "__main__":
    main()