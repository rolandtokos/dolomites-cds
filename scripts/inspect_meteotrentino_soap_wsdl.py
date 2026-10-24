"""
MeteoTrentino historikus SOAP webservice WSDL vizsgálata
=========================================================

Mit csinál ez a script?
-----------------------
A MeteoTrentino historikus rendszer hivatalos SOAP
webservice-leíró fájlját (WSDL) tölti le és elemzi.

A korábbi portálvizsgálat során kiderült, hogy a rendszer
külön SOAP webservice-t biztosít:

    http://storico.meteotrentino.it/cgi/webservice.server.pl

A hozzá tartozó WSDL:

    http://storico.meteotrentino.it/cgi/webservice.wsdl

A WSDL egy géppel olvasható szolgáltatásleírás.
Megmondja többek között:

- milyen SOAP műveletek hívhatók;
- milyen input és output üzeneteket várnak;
- milyen SOAPAction érték tartozik a műveletekhez;
- pontosan melyik URL-re kell küldeni a SOAP kérést;
- milyen XML adattípusokat használ a szolgáltatás.

Miért van erre szükség?
-----------------------
A célunk a MeteoTrentino historikus meteorológiai
adatainak reprodukálható, automatikus letöltése.

A SOAP webservice sokkal jobb megoldás, mint a régi
HTML/JavaScript felület automatizálása, mert:

1. hivatalos gépi interfész;
2. nem kell böngészőt szimulálni;
3. pontosan paraméterezhető;
4. automatizálható több állomásra és több évre;
5. a szakdolgozat adatpipeline-jába tisztán beilleszthető.

Ez a script még NEM kér le meteorológiai adatokat.

Első lépésként csak feltérképezi a MeteoTrentino saját
SOAP szolgáltatásának pontos struktúráját.
"""

from pathlib import Path

import urllib.request
import xml.etree.ElementTree as ET


# ------------------------------------------------------------
# 1. METEOTRENTINO SOAP WSDL
# ------------------------------------------------------------

# A historikus MeteoTrentino rendszer által
# hivatalosan publikált WSDL.
WSDL_URL = (
    "http://storico.meteotrentino.it/"
    "cgi/webservice.wsdl"
)


# ------------------------------------------------------------
# 2. RAW OUTPUT
# ------------------------------------------------------------

# A WSDL eredeti XML-fájlját változtatás nélkül
# megőrizzük a raw rétegben.
#
# Így a későbbi SOAP downloader pontos forrása
# visszakövethető marad.
RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino/soap"
)


RAW_WSDL_FILE = (
    RAW_OUTPUT_DIR
    /
    "webservice.wsdl"
)


# ------------------------------------------------------------
# 3. XML NAMESPACE-EK
# ------------------------------------------------------------

# A WSDL és SOAP XML dokumentumok namespace-eket használnak.
#
# Az ElementTree használatához ezeket rövid nevekkel
# regisztráljuk.
NAMESPACES = {
    "wsdl": (
        "http://schemas.xmlsoap.org/wsdl/"
    ),

    "soap": (
        "http://schemas.xmlsoap.org/"
        "wsdl/soap/"
    ),

    "xsd": (
        "http://www.w3.org/2001/XMLSchema"
    ),
}


# ------------------------------------------------------------
# 4. WSDL LETÖLTÉSE
# ------------------------------------------------------------

def download_wsdl() -> bytes:
    """
    Letölti a MeteoTrentino WSDL fájlt.

    Az eredeti szerverválaszt változtatás nélkül
    elmentjük a data/raw könyvtárba.
    """

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    print(
        "MeteoTrentino SOAP WSDL letöltése..."
    )


    request = urllib.request.Request(
        WSDL_URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "dolomites-cds-thesis"
            ),

            "Accept": (
                "text/xml,"
                "application/xml,"
                "*/*"
            ),
        },
    )


    with urllib.request.urlopen(
        request,
        timeout=60,
    ) as response:

        content = response.read()

        content_type = (
            response.headers.get(
                "Content-Type",
                "",
            )
        )


    # Az eredeti WSDL-t változtatás nélkül mentjük.
    RAW_WSDL_FILE.write_bytes(
        content
    )


    print(
        f"  Méret: {len(content):,} byte"
    )


    print(
        f"  Content-Type: {content_type}"
    )


    print(
        f"  Mentve: {RAW_WSDL_FILE}"
    )


    return content


# ------------------------------------------------------------
# 5. XML SEGÉDFÜGGVÉNY
# ------------------------------------------------------------

def local_name(
    tag: str,
) -> str:
    """
    Egy XML tagből eltávolítja a namespace részt.

    Példa:

        {http://schemas.xmlsoap.org/wsdl/}operation

    ->

        operation
    """

    if "}" in tag:

        return tag.split(
            "}",
            1,
        )[1]


    return tag


# ------------------------------------------------------------
# 6. WSDL ALAPINFORMÁCIÓK
# ------------------------------------------------------------

def inspect_definitions(
    root: ET.Element,
) -> None:
    """
    Kiírja a WSDL legfelső szintű alapinformációit.
    """

    print()

    print(
        "============================================"
    )

    print(
        "WSDL ALAPINFORMÁCIÓK"
    )

    print(
        "============================================"
    )


    print(
        f"Root tag: "
        f"{local_name(root.tag)}"
    )


    print(
        f"Szolgáltatás neve: "
        f"{root.attrib.get('name')}"
    )


    print(
        f"Target namespace: "
        f"{root.attrib.get('targetNamespace')}"
    )


# ------------------------------------------------------------
# 7. WSDL MESSAGE-EK
# ------------------------------------------------------------

def inspect_messages(
    root: ET.Element,
) -> None:
    """
    Kiírja a WSDL-ben definiált message objektumokat.

    Ezek írják le, hogy egy SOAP művelet bemenetében
    és kimenetében milyen mezők szerepelnek.
    """

    messages = root.findall(
        "wsdl:message",
        NAMESPACES,
    )


    print()

    print(
        "============================================"
    )

    print(
        f"WSDL MESSAGE-EK: {len(messages)}"
    )

    print(
        "============================================"
    )


    for message in messages:

        message_name = (
            message.attrib.get(
                "name"
            )
        )


        print()

        print(
            f"MESSAGE: {message_name}"
        )


        parts = message.findall(
            "wsdl:part",
            NAMESPACES,
        )


        if not parts:

            print(
                "  Nincs part definíció."
            )


        for part in parts:

            print(
                "  "
                f"name={part.attrib.get('name')} | "
                f"type={part.attrib.get('type')} | "
                f"element={part.attrib.get('element')}"
            )


# ------------------------------------------------------------
# 8. PORTTYPE MŰVELETEK
# ------------------------------------------------------------

def inspect_port_types(
    root: ET.Element,
) -> None:
    """
    Kiírja a WSDL portType műveleteit.

    A portType jelzi a szolgáltatás logikai
    SOAP műveleteit.

    Itt például olyan nevet várhatunk,
    mint a Hydstra rendszereknél használt JSonCall,
    de ezt NEM feltételezzük előre:
    a MeteoTrentino saját WSDL-jéből olvassuk ki.
    """

    port_types = root.findall(
        "wsdl:portType",
        NAMESPACES,
    )


    print()

    print(
        "============================================"
    )

    print(
        f"PORTTYPE-OK: {len(port_types)}"
    )

    print(
        "============================================"
    )


    for port_type in port_types:

        print()

        print(
            f"PORTTYPE: "
            f"{port_type.attrib.get('name')}"
        )


        operations = port_type.findall(
            "wsdl:operation",
            NAMESPACES,
        )


        for operation in operations:

            operation_name = (
                operation.attrib.get(
                    "name"
                )
            )


            print()

            print(
                f"  MŰVELET: "
                f"{operation_name}"
            )


            input_element = operation.find(
                "wsdl:input",
                NAMESPACES,
            )


            output_element = operation.find(
                "wsdl:output",
                NAMESPACES,
            )


            fault_elements = operation.findall(
                "wsdl:fault",
                NAMESPACES,
            )


            if input_element is not None:

                print(
                    f"    input message: "
                    f"{input_element.attrib.get('message')}"
                )


            if output_element is not None:

                print(
                    f"    output message: "
                    f"{output_element.attrib.get('message')}"
                )


            for fault in fault_elements:

                print(
                    f"    fault: "
                    f"{fault.attrib.get('message')}"
                )


# ------------------------------------------------------------
# 9. SOAP BINDINGEK
# ------------------------------------------------------------

def inspect_bindings(
    root: ET.Element,
) -> None:
    """
    Kiírja a SOAP bindingeket és SOAPAction értékeket.

    A SOAPAction később fontos HTTP header lesz
    az adatlekérési requestben.
    """

    bindings = root.findall(
        "wsdl:binding",
        NAMESPACES,
    )


    print()

    print(
        "============================================"
    )

    print(
        f"SOAP BINDINGEK: {len(bindings)}"
    )

    print(
        "============================================"
    )


    for binding in bindings:

        binding_name = (
            binding.attrib.get(
                "name"
            )
        )


        binding_type = (
            binding.attrib.get(
                "type"
            )
        )


        print()

        print(
            f"BINDING: {binding_name}"
        )


        print(
            f"  type: {binding_type}"
        )


        soap_binding = binding.find(
            "soap:binding",
            NAMESPACES,
        )


        if soap_binding is not None:

            print(
                f"  transport: "
                f"{soap_binding.attrib.get('transport')}"
            )


            print(
                f"  style: "
                f"{soap_binding.attrib.get('style')}"
            )


        operations = binding.findall(
            "wsdl:operation",
            NAMESPACES,
        )


        for operation in operations:

            operation_name = (
                operation.attrib.get(
                    "name"
                )
            )


            soap_operation = (
                operation.find(
                    "soap:operation",
                    NAMESPACES,
                )
            )


            soap_action = None


            if soap_operation is not None:

                soap_action = (
                    soap_operation.attrib.get(
                        "soapAction"
                    )
                )


            print()

            print(
                f"  MŰVELET: "
                f"{operation_name}"
            )


            print(
                f"    SOAPAction: "
                f"{soap_action}"
            )


            # Input és output body használat.
            input_element = operation.find(
                "wsdl:input",
                NAMESPACES,
            )


            if input_element is not None:

                soap_body = input_element.find(
                    "soap:body",
                    NAMESPACES,
                )


                if soap_body is not None:

                    print(
                        f"    input use: "
                        f"{soap_body.attrib.get('use')}"
                    )


                    print(
                        f"    input namespace: "
                        f"{soap_body.attrib.get('namespace')}"
                    )


            output_element = operation.find(
                "wsdl:output",
                NAMESPACES,
            )


            if output_element is not None:

                soap_body = output_element.find(
                    "soap:body",
                    NAMESPACES,
                )


                if soap_body is not None:

                    print(
                        f"    output use: "
                        f"{soap_body.attrib.get('use')}"
                    )


# ------------------------------------------------------------
# 10. SERVICE ENDPOINTOK
# ------------------------------------------------------------

def inspect_services(
    root: ET.Element,
) -> None:
    """
    Kiírja a WSDL-ben megadott tényleges SOAP végpontokat.

    Ez lesz az az URL, ahová később a SOAP POST kéréseket
    küldjük.
    """

    services = root.findall(
        "wsdl:service",
        NAMESPACES,
    )


    print()

    print(
        "============================================"
    )

    print(
        f"SERVICE-EK: {len(services)}"
    )

    print(
        "============================================"
    )


    for service in services:

        print()

        print(
            f"SERVICE: "
            f"{service.attrib.get('name')}"
        )


        ports = service.findall(
            "wsdl:port",
            NAMESPACES,
        )


        for port in ports:

            print()

            print(
                f"  PORT: "
                f"{port.attrib.get('name')}"
            )


            print(
                f"    binding: "
                f"{port.attrib.get('binding')}"
            )


            address = port.find(
                "soap:address",
                NAMESPACES,
            )


            if address is not None:

                print(
                    f"    SOAP endpoint: "
                    f"{address.attrib.get('location')}"
                )


# ------------------------------------------------------------
# 11. XML SCHEMA ELEMEK
# ------------------------------------------------------------

def inspect_schema(
    root: ET.Element,
) -> None:
    """
    Röviden megvizsgálja a WSDL-be ágyazott
    XML Schema definíciókat.

    Ha a SOAP művelethez konkrét input elemeket
    definiáltak, itt láthatjuk azok nevét.
    """

    schema_elements = []


    # Namespace-től függetlenül végigjárjuk
    # az XML teljes fáját.
    for element in root.iter():

        if local_name(
            element.tag
        ) == "element":

            schema_elements.append(
                element
            )


    print()

    print(
        "============================================"
    )

    print(
        f"XML SCHEMA ELEMENTEK: "
        f"{len(schema_elements)}"
    )

    print(
        "============================================"
    )


    # Nem szeretnénk több száz belső XML-elemet
    # kiírni, ezért maximum 50-et jelenítünk meg.
    for element in schema_elements[:50]:

        print(
            "  "
            f"name={element.attrib.get('name')} | "
            f"type={element.attrib.get('type')}"
        )


    if len(
        schema_elements
    ) > 50:

        print(
            f"  ... további "
            f"{len(schema_elements) - 50} elem"
        )


# ------------------------------------------------------------
# 12. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Letölti és teljesen feltérképezi
    a MeteoTrentino SOAP WSDL fájlt.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO SOAP WSDL VIZSGÁLAT"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 12.1. WSDL LETÖLTÉSE
    # --------------------------------------------------------

    content = download_wsdl()


    # --------------------------------------------------------
    # 12.2. XML PARSOLÁSA
    # --------------------------------------------------------

    try:

        root = ET.fromstring(
            content
        )

    except ET.ParseError as error:

        raise ValueError(
            "A letöltött WSDL nem értelmezhető XML-ként."
        ) from error


    # --------------------------------------------------------
    # 12.3. WSDL SZERKEZET VIZSGÁLATA
    # --------------------------------------------------------

    inspect_definitions(
        root
    )


    inspect_messages(
        root
    )


    inspect_port_types(
        root
    )


    inspect_bindings(
        root
    )


    inspect_services(
        root
    )


    inspect_schema(
        root
    )


    print()

    print(
        "============================================"
    )

    print(
        "SOAP WSDL DIAGNOSZTIKA KÉSZ ✅"
    )

    print(
        "============================================"
    )


    print(
        f"Raw WSDL: "
        f"{RAW_WSDL_FILE}"
    )


# ------------------------------------------------------------
# 13. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# A vizsgálat csak közvetlen futtatáskor indul el.
if __name__ == "__main__":
    main()