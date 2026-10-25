"""
South Tyrol corrected daily download structure inspection
==========================================================

Cél
---
A Provincia autonoma di Bolzano / Südtirol hivatalos
"Download dati" oldalának valódi HTML struktúráját vizsgáljuk.

Az előző megoldás <tr> táblázatsorokat keresett, de az új
weboldal szerveroldali HTML-je nem klasszikus HTML táblázatot
használ.

Ezért most:

1. letöltjük a teljes HTML-t;
2. összegyűjtjük MINDEN HTML tag URL-szerű attribútumát;
3. külön keressük:
       href
       src
       data-href
       data-url
       data-download
       stb.
4. regex-szel is megkeressük az XLS/XLSX/PDF hivatkozásokat;
5. candidate állomásnevek körül HTML contextet írunk ki;
6. minden eredményt fájlba mentünk.

Ebben a lépésben még nem töltjük le az XLS fájlokat.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import html
import re

import pandas as pd
import requests


# ============================================================
# 1. HIVATALOS OLDAL
# ============================================================

DOWNLOAD_PAGE_URL = (
    "https://meteo.provincia.bz.it/it/download-dati"
)


# ============================================================
# 2. OUTPUT
# ============================================================

OUTPUT_DIR = Path(
    "data/raw/stations/south_tyrol/corrected_daily"
)

RAW_HTML_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_download_data_page.html"
)

ALL_LINKS_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_download_page_all_links.csv"
)

DOCUMENT_LINKS_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_download_page_document_links.csv"
)

CONTEXT_FILE = (
    OUTPUT_DIR
    /
    "south_tyrol_candidate_html_context.txt"
)


# ============================================================
# 3. HTTP
# ============================================================

REQUEST_TIMEOUT_SECONDS = 60


# ============================================================
# 4. CANDIDATE ÁLLOMÁSOK
# ============================================================

CANDIDATES = {
    "83200MS": [
        "Bolzano",
    ],

    "22210MS": [
        "S.Martino in Passiria",
        "S. Martino in Passiria",
    ],

    "88820MS": [
        "Salorno",
    ],

    "75600MS": [
        "Fiè allo Sciliar",
        "Fie allo Sciliar",
        "Fie' allo Sciliar",
    ],

    "41000MS": [
        "Dobbiaco",
    ],

    "79300MS": [
        "Siffiano-Renon",
        "Siffiano - Renon",
    ],

    "11400MS": [
        "Alta Val Martello",
    ],

    "74200MS": [
        "Alpe di Siusi - Zallinger",
        "Alpe di Siusi – Zallinger",
    ],
}


# ============================================================
# 5. GENERIKUS HTML ATTRIBÚTUM PARSER
# ============================================================

class AttributeParser(HTMLParser):
    """
    Minden HTML tag minden attribútumát eltárolja.

    Ez szándékosan általános parser.

    Nem feltételezzük, hogy:
        - táblázat van;
        - link <a href> formában van;
        - download URL csak href-ben szerepel.

    Az új frontendek gyakran data-* attribútumokban
    tárolják a fájlhivatkozásokat.
    """

    def __init__(self) -> None:
        super().__init__()

        self.records: list[dict] = []


    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        """
        Minden nem üres attribútumot eltárol.
        """

        for (
            attribute_name,
            attribute_value,
        ) in attrs:

            if not attribute_value:
                continue


            self.records.append(
                {
                    "tag": tag,
                    "attribute": attribute_name,
                    "value": attribute_value,
                }
            )


# ============================================================
# 6. OLDAL LETÖLTÉSE
# ============================================================

def fetch_page() -> str:
    """
    Letölti a hivatalos HTML oldalt.
    """

    print(
        "Hivatalos Download dati oldal letöltése..."
    )


    response = requests.get(
        DOWNLOAD_PAGE_URL,
        timeout=REQUEST_TIMEOUT_SECONDS,
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "(Dolomites climate thesis research)"
            ),
        },
    )


    print(
        f"HTTP status: {response.status_code}"
    )


    print(
        f"Content-Type: "
        f"{response.headers.get('Content-Type')}"
    )


    response.raise_for_status()


    return response.text


# ============================================================
# 7. URL-SZERŰ ATTRIBÚTUMOK NORMALIZÁLÁSA
# ============================================================

def create_attribute_dataframe(
    page_html: str,
) -> pd.DataFrame:
    """
    Az összes HTML attribútumot DataFrame-be alakítja.

    URL-szerűnek tekintjük azt, amely:

    - http:// vagy https:// kezdetű;
    - / kezdetű;
    - .xls/.xlsx/.pdf karakterláncot tartalmaz.
    """

    parser = AttributeParser()

    parser.feed(
        page_html
    )


    dataframe = pd.DataFrame(
        parser.records,
        columns=[
            "tag",
            "attribute",
            "value",
        ],
    )


    if dataframe.empty:

        return pd.DataFrame(
            columns=[
                "tag",
                "attribute",
                "value",
                "absolute_url",
                "is_document",
            ]
        )


    def looks_like_url(
        value: str,
    ) -> bool:
        """
        Eldönti, hogy az attribútum értéke
        URL-szerű-e.
        """

        normalized = value.lower()


        return (
            normalized.startswith(
                "http://"
            )
            or
            normalized.startswith(
                "https://"
            )
            or
            normalized.startswith(
                "/"
            )
            or
            ".xls" in normalized
            or
            ".xlsx" in normalized
            or
            ".pdf" in normalized
        )


    dataframe = dataframe[
        dataframe[
            "value"
        ]
        .astype(
            str
        )
        .apply(
            looks_like_url
        )
    ].copy()


    dataframe[
        "absolute_url"
    ] = (
        dataframe[
            "value"
        ]
        .astype(
            str
        )
        .apply(
            lambda value: urljoin(
                DOWNLOAD_PAGE_URL,
                value,
            )
        )
    )


    normalized_url = (
        dataframe[
            "absolute_url"
        ]
        .str
        .lower()
    )


    dataframe[
        "is_document"
    ] = (
        normalized_url.str.contains(
            r"\.(xls|xlsx|pdf)(?:$|\?|#)",
            regex=True,
            na=False,
        )
    )


    return (
        dataframe
        .drop_duplicates()
        .reset_index(
            drop=True
        )
    )


# ============================================================
# 8. REGEX DOCUMENT URL KERESÉS
# ============================================================

def find_document_urls_with_regex(
    page_html: str,
) -> list[str]:
    """
    Az egész raw HTML-ben keres fájlhivatkozásokat.

    Ez olyan eseteket is elkap, amikor a URL:

    - JavaScript objektumban;
    - JSON stringben;
    - inline konfigurációban

    szerepel, és nem normál HTML attribútum.
    """

    # --------------------------------------------------------
    # HTML entity decode.
    # --------------------------------------------------------

    decoded_html = html.unescape(
        page_html
    )


    # --------------------------------------------------------
    # A regex idézőjeles URL-szerű stringeket keres,
    # amelyek XLS/XLSX/PDF végződést tartalmaznak.
    # --------------------------------------------------------

    pattern = re.compile(
        r"""["']([^"'<>]*?\.(?:xlsx?|pdf)(?:\?[^"'<>]*)?)["']""",
        flags=re.IGNORECASE,
    )


    matches = pattern.findall(
        decoded_html
    )


    absolute_urls = []


    for match in matches:

        # ----------------------------------------------------
        # Gyakori JSON escape eltávolítás.
        # ----------------------------------------------------

        cleaned = (
            match
            .replace(
                "\\/",
                "/",
            )
            .strip()
        )


        absolute_url = urljoin(
            DOWNLOAD_PAGE_URL,
            cleaned,
        )


        absolute_urls.append(
            absolute_url
        )


    return list(
        dict.fromkeys(
            absolute_urls
        )
    )


# ============================================================
# 9. CANDIDATE HTML CONTEXT
# ============================================================

def create_candidate_context(
    page_html: str,
) -> str:
    """
    Minden candidate állomásnév körül raw HTML contextet
    készít.

    Ez megmutatja, milyen HTML komponensben szerepel:

        Bolzano
        <valamilyen tag>
        PDF/XLS icon/link

    Context:
        találat előtt 1000 karakter
        találat után 2000 karakter
    """

    decoded_html = html.unescape(
        page_html
    )


    output_parts = []


    for (
        station_code,
        aliases,
    ) in CANDIDATES.items():

        output_parts.append(
            "\n"
            + "=" * 80
            + "\n"
        )

        output_parts.append(
            f"{station_code}\n"
        )

        output_parts.append(
            "=" * 80
            + "\n"
        )


        station_found = False


        for alias in aliases:

            # ------------------------------------------------
            # Case-insensitive plain search.
            # ------------------------------------------------

            matches = list(
                re.finditer(
                    re.escape(
                        alias
                    ),
                    decoded_html,
                    flags=re.IGNORECASE,
                )
            )


            if not matches:

                continue


            station_found = True


            output_parts.append(
                f"\nALIAS: {alias}\n"
            )

            output_parts.append(
                f"Találatok száma: {len(matches)}\n"
            )


            # ------------------------------------------------
            # Maximum az első 3 találat contextjét írjuk ki,
            # mert ugyanaz a station több blokkban is szerepel.
            # ------------------------------------------------

            for (
                match_number,
                match,
            ) in enumerate(
                matches[
                    :3
                ],
                start=1,
            ):

                start = max(
                    0,
                    match.start() - 1000,
                )

                end = min(
                    len(
                        decoded_html
                    ),
                    match.end() + 2000,
                )


                context = decoded_html[
                    start:end
                ]


                output_parts.append(
                    "\n"
                    + "-" * 80
                    + "\n"
                )

                output_parts.append(
                    f"MATCH #{match_number}\n"
                )

                output_parts.append(
                    "-" * 80
                    + "\n"
                )

                output_parts.append(
                    context
                )

                output_parts.append(
                    "\n"
                )


            # ------------------------------------------------
            # Egy működő alias elég.
            # ------------------------------------------------

            break


        if not station_found:

            output_parts.append(
                "\nNEM TALÁLHATÓ A RAW HTML-BEN.\n"
            )


    return "".join(
        output_parts
    )


# ============================================================
# 10. FŐPROGRAM
# ============================================================

def main() -> None:
    """
    Lefuttatja a corrected daily HTML struktúra
    általános inspectionjét.
    """

    print()

    print(
        "============================================================"
    )

    print(
        "SOUTH TYROL CORRECTED DAILY STRUCTURE INSPECTION"
    )

    print(
        "============================================================"
    )


    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # ========================================================
    # 11. DOWNLOAD
    # ========================================================

    page_html = fetch_page()


    RAW_HTML_FILE.write_text(
        page_html,
        encoding="utf-8",
    )


    print()

    print(
        f"HTML méret: "
        f"{len(page_html):,} karakter"
    )


    print(
        f"Raw HTML:"
    )

    print(
        f"  {RAW_HTML_FILE}"
    )


    # ========================================================
    # 12. ATTRIBÚTUMOK
    # ========================================================

    all_links = (
        create_attribute_dataframe(
            page_html
        )
    )


    all_links.to_csv(
        ALL_LINKS_FILE,
        index=False,
    )


    print()

    print(
        f"URL-szerű HTML attribútumok: "
        f"{len(all_links)}"
    )


    # ========================================================
    # 13. DOKUMENTUM ATTRIBÚTUMOK
    # ========================================================

    if all_links.empty:

        attribute_documents = pd.DataFrame(
            columns=[
                "tag",
                "attribute",
                "value",
                "absolute_url",
                "is_document",
            ]
        )

    else:

        attribute_documents = all_links[
            all_links[
                "is_document"
            ]
            ==
            True
        ].copy()


    # ========================================================
    # 14. REGEX DOCUMENTUMOK
    # ========================================================

    regex_document_urls = (
        find_document_urls_with_regex(
            page_html
        )
    )


    regex_documents = pd.DataFrame(
        {
            "absolute_url": (
                regex_document_urls
            ),

            "source": (
                "raw_html_regex"
            ),
        }
    )


    # ========================================================
    # 15. EGYESÍTETT DOCUMENT LISTA
    # ========================================================

    document_records = []


    for _, row in (
        attribute_documents.iterrows()
    ):

        document_records.append(
            {
                "absolute_url": (
                    row[
                        "absolute_url"
                    ]
                ),

                "source": (
                    "html_attribute"
                ),

                "tag": (
                    row[
                        "tag"
                    ]
                ),

                "attribute": (
                    row[
                        "attribute"
                    ]
                ),
            }
        )


    for url in regex_document_urls:

        document_records.append(
            {
                "absolute_url": (
                    url
                ),

                "source": (
                    "raw_html_regex"
                ),

                "tag": None,

                "attribute": None,
            }
        )


    documents = pd.DataFrame(
        document_records,
        columns=[
            "absolute_url",
            "source",
            "tag",
            "attribute",
        ],
    )


    if not documents.empty:

        documents = (
            documents
            .drop_duplicates(
                subset=[
                    "absolute_url",
                ]
            )
            .sort_values(
                "absolute_url"
            )
            .reset_index(
                drop=True
            )
        )


    documents.to_csv(
        DOCUMENT_LINKS_FILE,
        index=False,
    )


    # ========================================================
    # 16. CANDIDATE CONTEXT
    # ========================================================

    candidate_context = (
        create_candidate_context(
            page_html
        )
    )


    CONTEXT_FILE.write_text(
        candidate_context,
        encoding="utf-8",
    )


    # ========================================================
    # 17. TERMINÁL OUTPUT
    # ========================================================

    print()

    print(
        "============================================================"
    )

    print(
        "FELISMERT XLS / XLSX / PDF URL-EK"
    )

    print(
        "============================================================"
    )


    if documents.empty:

        print(
            "A raw HTML-ben nem található közvetlen "
            "XLS/XLSX/PDF URL."
        )

    else:

        print(
            documents.to_string(
                index=False
            )
        )


    print()

    print(
        "============================================================"
    )

    print(
        "CANDIDATE NÉV TALÁLATOK"
    )

    print(
        "============================================================"
    )


    decoded_html_lower = (
        html.unescape(
            page_html
        )
        .lower()
    )


    for (
        station_code,
        aliases,
    ) in CANDIDATES.items():

        found_alias = None


        for alias in aliases:

            if (
                alias.lower()
                in
                decoded_html_lower
            ):

                found_alias = alias

                break


        print(
            f"{station_code}: "
            f"{found_alias if found_alias else 'NINCS'}"
        )


    print()

    print(
        "Output:"
    )


    print(
        f"  {ALL_LINKS_FILE}"
    )

    print(
        f"  {DOCUMENT_LINKS_FILE}"
    )

    print(
        f"  {CONTEXT_FILE}"
    )


    print()

    print(
        "============================================================"
    )

    print(
        "STRUCTURE INSPECTION BEFEJEZVE ✅"
    )

    print(
        "============================================================"
    )


if __name__ == "__main__":

    main()