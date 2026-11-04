"""
Inspect ARPAV Veneto weather-station XML feeds
==============================================

Cél
---
Az ARPAV hivatalos meteorológiai XML feedjeinek szerkezetét
visszafejtjük, mielőtt megírjuk a végleges station-metadata pipeline-t.

Elsőként két típusú XML-t vizsgálunk:

1. Station list:

    https://meteo.arpa.veneto.it/meteo/dati_meteo/xml/stazioni.xml

2. Egyedi station XML-ek:

    https://meteo.arpa.veneto.it/meteo/dati_meteo/xml/<CODE>.xml

ahol a station code 4 karakterre van nullával feltöltve.

Példák
------
Arabba:
    station code = 3
    XML = 0003.xml

Malga Ciapela:
    station code = 11
    XML = 0011.xml

Passo Falzarego:
    station code = 37
    XML = 0037.xml

Passo Pordoi:
    station code = 80
    XML = 0080.xml

Passo Valles:
    station code = 203
    XML = 0203.xml

Mit keresünk?
-------------
Elsősorban:

- station ID / code;
- station name;
- province;
- latitude;
- longitude;
- elevation / quota;
- sensor / variable names;
- timestamp semantics;
- current-value XML structure.

A script a raw XML-eket is elmenti, hogy később reprodukálható
legyen a schema inspection.

Ez még NEM végleges metadata pipeline.
Csak strukturális inspection.
"""

from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

import requests


# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_URL = (
    "https://meteo.arpa.veneto.it/"
    "meteo/dati_meteo/xml"
)


STATION_LIST_URL = (
    f"{BASE_URL}/stazioni.xml"
)


RAW_OUTPUT_DIR = Path(
    "data/raw/stations/arpav/xml_inspection"
)


# ============================================================
# 2. TEST STATIONS
# ============================================================

TEST_STATIONS = {
    3: "Arabba",
    11: "Malga Ciapela",
    37: "Passo Falzarego",
    80: "Passo Pordoi",
    203: "Passo Valles",
}


# ============================================================
# 3. HTTP SESSION
# ============================================================

def create_session() -> requests.Session:
    """
    Create a small reusable HTTP session.

    A browser-like User-Agent is useful because some public
    institutional websites behave differently for generic clients.
    """

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 "
                "(X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/154.0 Safari/537.36"
            ),
            "Accept": (
                "application/xml,"
                "text/xml,"
                "text/plain,"
                "*/*"
            ),
        }
    )

    return session


# ============================================================
# 4. DOWNLOAD XML
# ============================================================

def download_xml(
    session: requests.Session,
    url: str,
) -> bytes:
    """
    Download one ARPAV XML document.

    We keep the original bytes because XML encoding declarations
    should be interpreted by the XML parser rather than guessed
    manually.
    """

    response = session.get(
        url,
        timeout=60,
    )

    print(
        f"HTTP {response.status_code} | "
        f"{len(response.content):,} bytes | "
        f"{url}"
    )

    response.raise_for_status()

    return response.content


# ============================================================
# 5. SAVE RAW XML
# ============================================================

def save_raw_xml(
    content: bytes,
    filename: str,
) -> Path:
    """
    Save raw server response for reproducibility.
    """

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    path = (
        RAW_OUTPUT_DIR
        /
        filename
    )

    path.write_bytes(
        content
    )

    return path


# ============================================================
# 6. XML TAG CLEANUP
# ============================================================

def clean_tag(
    tag: str,
) -> str:
    """
    Remove an optional XML namespace from a tag.

    Example:

        {namespace}station

    becomes:

        station
    """

    if "}" in tag:
        return tag.split(
            "}",
            1,
        )[1]

    return tag


# ============================================================
# 7. PRINT XML TREE
# ============================================================

def print_xml_tree(
    element: ET.Element,
    depth: int = 0,
    max_depth: int = 4,
    max_children: int = 20,
) -> None:
    """
    Print a compact representation of the XML tree.

    We intentionally limit depth and number of children because
    the station-list XML may contain many stations.
    """

    indent = "  " * depth

    tag = clean_tag(
        element.tag
    )

    text = (
        element.text.strip()
        if element.text
        else ""
    )

    if len(text) > 120:
        text = (
            text[:117]
            +
            "..."
        )

    print(
        f"{indent}<{tag}> "
        f"attrs={dict(element.attrib)} "
        f"text={text!r}"
    )

    if depth >= max_depth:
        return

    children = list(
        element
    )

    for child in children[:max_children]:
        print_xml_tree(
            child,
            depth=depth + 1,
            max_depth=max_depth,
            max_children=max_children,
        )

    if len(children) > max_children:

        print(
            f"{indent}  "
            f"... "
            f"{len(children) - max_children} "
            f"additional child elements"
        )


# ============================================================
# 8. COLLECT UNIQUE TAGS
# ============================================================

def collect_unique_tags(
    root: ET.Element,
) -> list[str]:
    """
    Return all unique tag names found anywhere in an XML document.
    """

    tags = {
        clean_tag(
            element.tag
        )
        for element in root.iter()
    }

    return sorted(
        tags
    )


# ============================================================
# 9. PRINT LEAF VALUES
# ============================================================

def print_leaf_values(
    root: ET.Element,
    limit: int = 100,
) -> None:
    """
    Print leaf-node tag/value pairs.

    This is particularly useful for discovering metadata fields such
    as coordinates, elevation and station names even when we do not
    yet know the XML schema.
    """

    rows = []

    for element in root.iter():

        children = list(
            element
        )

        if children:
            continue

        text = (
            element.text.strip()
            if element.text
            else ""
        )

        rows.append(
            (
                clean_tag(
                    element.tag
                ),
                text,
                dict(
                    element.attrib
                ),
            )
        )

    for index, (
        tag,
        text,
        attributes,
    ) in enumerate(
        rows[:limit],
        start=1,
    ):

        print(
            f"{index:03d}. "
            f"{tag:<30} "
            f"value={text!r} "
            f"attrs={attributes}"
        )

    if len(rows) > limit:

        print(
            f"... "
            f"{len(rows) - limit} "
            f"additional leaf nodes"
        )


# ============================================================
# 10. INSPECT ONE XML DOCUMENT
# ============================================================

def inspect_document(
    name: str,
    content: bytes,
) -> None:
    """
    Parse and inspect one XML document.
    """

    print()

    print(
        "=" * 100
    )

    print(
        name
    )

    print(
        "=" * 100
    )

    try:

        root = ET.fromstring(
            content
        )

    except ET.ParseError as exception:

        print(
            "XML PARSE ERROR:"
        )

        print(
            exception
        )

        print()

        print(
            "FIRST 1000 RAW BYTES:"
        )

        print(
            content[:1000]
        )

        return


    print(
        f"ROOT TAG: "
        f"{clean_tag(root.tag)}"
    )


    print(
        f"ROOT ATTRIBUTES: "
        f"{dict(root.attrib)}"
    )


    print()

    print(
        "UNIQUE TAGS:"
    )

    print(
        collect_unique_tags(
            root
        )
    )


    print()

    print(
        "TREE PREVIEW:"
    )

    print_xml_tree(
        root,
        max_depth=4,
        max_children=15,
    )


    print()

    print(
        "LEAF VALUES:"
    )

    print_leaf_values(
        root,
        limit=100,
    )


# ============================================================
# 11. MAIN
# ============================================================

def main() -> None:
    """
    Inspect official ARPAV station-list and selected station XML files.
    """

    print()

    print(
        "=" * 100
    )

    print(
        "ARPAV VENETO WEATHER-STATION XML INSPECTION"
    )

    print(
        "=" * 100
    )


    session = create_session()


    # ========================================================
    # 12. STATION LIST
    # ========================================================

    print()

    print(
        "Downloading ARPAV station list..."
    )


    station_list_content = download_xml(
        session=session,
        url=STATION_LIST_URL,
    )


    station_list_path = save_raw_xml(
        content=station_list_content,
        filename="stazioni.xml",
    )


    print(
        f"Saved raw station list: "
        f"{station_list_path}"
    )


    inspect_document(
        name="ARPAV STATION LIST",
        content=station_list_content,
    )


    # ========================================================
    # 13. INDIVIDUAL TEST STATIONS
    # ========================================================

    for (
        station_code,
        station_name,
    ) in TEST_STATIONS.items():

        padded_code = (
            f"{station_code:04d}"
        )

        url = (
            f"{BASE_URL}/"
            f"{padded_code}.xml"
        )

        print()

        print(
            "-" * 100
        )

        print(
            f"Downloading station "
            f"{station_code} — "
            f"{station_name}"
        )

        print(
            "-" * 100
        )


        try:

            content = download_xml(
                session=session,
                url=url,
            )

        except requests.RequestException as exception:

            print(
                f"DOWNLOAD FAILED: "
                f"{exception}"
            )

            continue


        output_path = save_raw_xml(
            content=content,
            filename=(
                f"{padded_code}_"
                f"{station_name.lower().replace(' ', '_')}.xml"
            ),
        )


        print(
            f"Saved raw station XML: "
            f"{output_path}"
        )


        inspect_document(
            name=(
                f"STATION "
                f"{station_code} — "
                f"{station_name}"
            ),
            content=content,
        )


    print()

    print(
        "=" * 100
    )

    print(
        "ARPAV XML INSPECTION COMPLETE ✅"
    )

    print(
        "=" * 100
    )


if __name__ == "__main__":
    main()