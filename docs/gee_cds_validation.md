GEE ↔ CDS ERA5 validáció

1. Dokumentum célja

Ez a dokumentum a projektben használt Google Earth Engine (GEE) és Copernicus Climate Data Store (CDS) ERA5 adatok közötti validáció eredményeit foglalja össze.

A validáció fő célja annak ellenőrzése volt, hogy a Google Earth Engine ECMWF/ERA5/HOURLY gyűjteményéből származó adatok megfelelően használhatók-e a projekt hosszú távú, több évtizedes meteorológiai és klímaelemzéseihez a korábban CDS-ből letöltött és feldolgozott ERA5 adatok helyett vagy azok kiegészítéseként.

A validáció során különösen fontos volt annak ellenőrzése, hogy:

ugyanazokat a térbeli rácspontokat használjuk;

az időbélyegek és az órák megfelelően illeszkednek;

a mértékegység-konverziók helyesek;

az órás és napi aggregációk azonos logikát követnek;

a GEE és CDS közötti eltérések meteorológiai szempontból elhanyagolhatók-e;

előfordulnak-e időspecifikus adatverzió- vagy publikációs eltérések.

2. Vizsgálati terület

A validáció a projekt fő Dolomitok munkaterületén történt.

AREA = [
    46.75,   # North
    10.75,   # West
    45.75,   # South
    13.00,   # East
]

A jelenlegi ERA5 felbontás mellett ez:

5 szélességi rácspont,

10 hosszúsági rácspont,

összesen 50 ERA5 rácspont.

Fontos, hogy ez egy téglalap alakú adatgyűjtési és elemzési tartomány, nem pedig a Dolomitok pontos földrajzi vagy geológiai határvonala.

3. Összehasonlított adatforrások

3.1. CDS

A CDS-oldali referenciaadat:

reanalysis-era5-single-levels

A projektben korábban ebből készült a validált, teljes 2025-ös Silver dataset:

data/processed/yearly/
silver_era5_dolomites_hourly_grid_2025.parquet

A napi aggregált Gold Grid:

data/processed/yearly/
gold_era5_dolomites_daily_grid_2025.parquet

3.2. Google Earth Engine

A GEE-ben használt gyűjtemény:

ECMWF/ERA5/HOURLY

A GEE-adatok mintavétele ugyanazon 50 koordinátán történt, amelyeket a CDS Silver dataset tartalmaz.

Nem generáltunk új rácspontokat.

4. Vizsgált meteorológiai változók

A validáció során az alábbi öt ERA5 változót hasonlítottuk össze:

Változó

CDS

Google Earth Engine

2 m hőmérséklet

2m_temperature

temperature_2m

teljes csapadék

total_precipitation

total_precipitation

felszíni légnyomás

surface_pressure

surface_pressure

10 m U szélkomponens

10m_u_component_of_wind

u_component_of_wind_10m

10 m V szélkomponens

10m_v_component_of_wind

v_component_of_wind_10m

Egységkonverziók

Hőmérséklet:

Kelvin → Celsius
°C = K - 273.15

Csapadék:

méter → milliméter
mm = m × 1000

A légnyomás és a szélkomponensek további mértékegység-konverzió nélkül kerültek összehasonlításra.

5. Első validáció: szezonális egynapos spot check

A kezdeti validáció során négy különböző évszakból választottunk egy-egy napot.

Minden tesztnap esetén:

24 óra × 50 rácspont = 1200 rekord

került összehasonlításra.

A használt script:

scripts/compare_gee_cds_era5_day.py

Példa:

python scripts/compare_gee_cds_era5_day.py --date 2025-04-01

5.1. 2025-01-01 — téli tesztnap

A teljes napi hőmérsékleti eltérés:

MAE:       0.00572999 °C
Max abs:   0.27166138 °C
Bias:      0.00293864 °C

Az eltérés azonban nem volt egyenletes a nap során.

A 00–21 UTC közötti hőmérsékleti eltérések lényegében numerikus zaj szintjén maradtak, majd 22–23 UTC körül hirtelen megnőttek.

Például:

22 UTC:
MAE ≈ 0.0544 °C

23 UTC:
MAE ≈ 0.0811 °C

A legnagyobb egyedi eltérés:

0.2717 °C

volt.

Ez volt az első jel arra, hogy bizonyos időpontokban a GEE és CDS ERA5-adatállapota eltérhet egymástól.

5.2. 2025-04-01 — tavaszi tesztnap

A tavaszi teszt gyakorlatilag numerikus pontosságú egyezést adott.

Változó

MAE

Maximum abszolút eltérés

Hőmérséklet

0.00008850 °C

0.00020752 °C

Órás csapadék

0.00000000 mm

0.00000000 mm

Felszíni légnyomás

0.02506510 Pa

0.06250000 Pa

U szélkomponens

0.00000000 m/s

0.00000000 m/s

V szélkomponens

0.00000000 m/s

0.00000000 m/s

5.3. 2025-07-01 — nyári tesztnap

A nyári teszt szintén rendkívül szoros egyezést mutatott.

Változó

MAE

Maximum abszolút eltérés

Hőmérséklet

0.00007095 °C

0.00017700 °C

Órás csapadék

0.00000000 mm

0.00000000 mm

Felszíni légnyomás

0.03092448 Pa

0.06250000 Pa

U szélkomponens

0.00000000 m/s

0.00000000 m/s

V szélkomponens

0.00000000 m/s

0.00000000 m/s

5.4. 2025-10-01 — őszi tesztnap

Az őszi teszt eredménye szintén gyakorlatilag teljes egyezés volt.

Változó

MAE

Maximum abszolút eltérés

Hőmérséklet

0.00007401 °C

0.00023804 °C

Órás csapadék

0.00000000 mm

0.00000000 mm

Felszíni légnyomás

0.03385417 Pa

0.06250000 Pa

U szélkomponens

0.00000000 m/s

0.00000000 m/s

V szélkomponens

0.00000000 m/s

0.00000000 m/s

6. Második validáció: teljes 2025. január napi aggregációban

A négy különálló spot check után egy teljes hónapot is megvizsgáltunk.

A használt script:

scripts/compare_gee_cds_era5_month.py

Futtatás:

python scripts/compare_gee_cds_era5_month.py --month 2025-01

A GEE-ben az órás ERA5-adatokból szerveroldalon napi aggregált adatok készültek, majd ezeket hasonlítottuk össze a CDS-alapú Daily Gold Grid adatokkal.

A vizsgált rekordmennyiség:

31 nap × 50 rácspont = 1550 napi rekord

Adatminőségi ellenőrzés:

Napok:                 31
Rácspontok:            50
Várt rekordok:         1550
Összekapcsolt rekordok:1550
Hiányzó értékek:       0
Duplikációk:           0

6.1. Teljes havi statisztikák

Átlaghőmérséklet

MAE:            0.02728500 °C
RMSE:           0.17334807 °C
Bias:          -0.00853169 °C
Max abs:        2.60765162 °C
Korreláció:     0.9994157420

Minimum hőmérséklet

MAE:            0.05418359 °C
RMSE:           0.33144191 °C
Bias:          -0.01479070 °C
Max abs:        4.71939125 °C
Korreláció:     0.9984837764

Maximum hőmérséklet

MAE:            0.01588353 °C
RMSE:           0.09430967 °C
Bias:          -0.00092817 °C
Max abs:        2.03529077 °C
Korreláció:     0.9997777163

Napi csapadék

MAE:            0.00622967 mm
RMSE:           0.03180091 mm
Bias:          -0.00341515 mm
Max abs:        0.59266925 mm
Korreláció:     0.9999928277

Átlagos szélsebesség

MAE:            0.00415581 m/s
RMSE:           0.01626071 m/s
Bias:           0.00107958 m/s
Max abs:        0.18535245 m/s
Korreláció:     0.9995378858

Maximum szélsebesség

MAE:            0.01254512 m/s
RMSE:           0.05159644 m/s
Bias:           0.00527465 m/s
Max abs:        0.61275086 m/s
Korreláció:     0.9976785274

Átlagos felszíni légnyomás

MAE:            0.31991431 Pa
RMSE:           1.11012747 Pa
Bias:           0.30909778 Pa
Max abs:        14.21093750 Pa
Korreláció:     0.9999999883

A havi korreláció minden vizsgált változó esetében rendkívül magas maradt.

7. Január eleji anomália

A napi bontás megmutatta, hogy a havi MAE jelentős részét nem a teljes hónapra jellemző általános eltérés okozza.

A legnagyobb különbségek 2025 januárjának első napjaira koncentrálódtak.

Az átlaghőmérséklet napi MAE-je:

2025-01-01    0.004977 °C
2025-01-02    0.065833 °C
2025-01-03    0.138689 °C
2025-01-04    0.629286 °C

2025-01-05    0.000251 °C
2025-01-06    0.000235 °C
2025-01-07    0.000241 °C
...

A különbség tehát január 4-én volt a legerősebb, majd január 5-től gyakorlatilag visszaállt numerikus pontosságú egyezésre.

7.1. Január 4. — részletes órás vizsgálat

A január 4-i egynapos vizsgálat:

python scripts/compare_gee_cds_era5_day.py --date 2025-01-04

eredménye:

Hőmérséklet

MAE:       0.77155560 °C
RMSE:      későbbi háromoldalú kontrollban 1.31023214 °C
Max abs:   6.02133789 °C
Bias:     -0.27139105 °C

A hőmérsékleti eltérés a teljes nap során jelen volt.

Óránkénti MAE példák:

00 UTC    0.855 °C
01 UTC    1.090 °C
02 UTC    1.197 °C
03 UTC    1.268 °C
04 UTC    1.335 °C
05 UTC    1.352 °C

12 UTC    0.335 °C
18 UTC    0.429 °C
23 UTC    0.645 °C

Az eltérés tehát nem egyetlen hibás órára vagy rácspontra korlátozódott.

8. Harmadik validáció: háromoldalú friss CDS kontroll

Annak eldöntésére, hogy a GEE vagy a korábban letöltött helyi CDS tér-e el a CDS jelenlegi adatállapotától, külön kontrollscript készült.

A használt script:

scripts/control_fresh_cds_era5_day.py

A script egyszerre hasonlítja össze:

FRISS CDS
    ↕
HELYI CDS SILVER
    ↕
GOOGLE EARTH ENGINE

A friss CDS adatot a script közvetlenül a Copernicus CDS-ből tölti le.

A CDS a lekérés során két külön NetCDF fájlba szervezte az adatokat:

data_stream-oper_stepType-instant.nc
data_stream-oper_stepType-accum.nc

A script ezt automatikusan kezeli.

9. Háromoldalú kontroll — 2025-01-04

Futtatás:

python scripts/control_fresh_cds_era5_day.py --date 2025-01-04

Minden adatforrás esetében:

24 óra × 50 rácspont = 1200 rekord

került összehasonlításra.

Adatminőségi eredmény:

Rekordok:        1200 / 1200
Órák:            24 / 24
Rácspontok:      50 / 50
Hiányzó értékek: 0
Duplikációk:     0

9.1. Friss CDS ↔ helyi CDS

Az eredmény mind az öt változó esetében:

MAE:      0
RMSE:     0
Bias:     0
Max abs:  0

Ez azt mutatja, hogy a 2026-08-24-én frissen lekért CDS ERA5 adatok pontosan megegyeznek a projekt korábban elkészített helyi CDS Silver adataival 2025-01-04-re.

Ez erős bizonyíték arra, hogy a saját CDS-alapú feldolgozási pipeline nem okozta a megfigyelt januári eltérést.

9.2. Friss CDS ↔ GEE — 2025-01-04

Hőmérséklet

MAE:      0.77155560 °C
RMSE:     1.31023214 °C
Bias:     0.27139105 °C
Max abs:  6.02133789 °C

Órás csapadék

MAE:      0.00254869 mm
RMSE:     0.00599022 mm
Bias:     0.00130455 mm
Max abs:  0.04529953 mm

Felszíni légnyomás

MAE:      7.87583333 Pa
RMSE:     10.14489721 Pa
Bias:    -3.31582031 Pa
Max abs:  37.65625000 Pa

U szélkomponens

MAE:      0.09471034 m/s
RMSE:     0.13356165 m/s
Bias:    -0.00630315 m/s
Max abs:  0.70796204 m/s

V szélkomponens

MAE:      0.14348757 m/s
RMSE:     0.20291316 m/s
Bias:     0.09648071 m/s
Max abs:  0.91116333 m/s

A háromoldalú kontroll tehát egyértelműen azt mutatta, hogy ezen a napon a friss CDS és a helyi CDS azonos, míg a GEE ERA5 ettől eltérő adatállapotot tartalmaz.

10. Kontroll — 2025-01-05

Futtatás:

python scripts/control_fresh_cds_era5_day.py --date 2025-01-05

A friss CDS és a helyi CDS ismét minden változónál pontosan megegyezett:

MAE = 0
RMSE = 0
Bias = 0
Max abs = 0

A GEE és friss CDS között viszont már csak numerikus nagyságrendű különbségek maradtak.

Hőmérséklet

MAE:      0.00007426 °C
RMSE:     0.00008804 °C
Bias:    -0.00002950 °C
Max abs:  0.00017700 °C

Felszíni légnyomás

MAE:      0.03222656 Pa
RMSE:     0.03681697 Pa
Bias:    -0.03222656 Pa
Max abs:  0.06250000 Pa

A csapadék és mindkét szélkomponens esetében:

MAE = 0

A jelentős januári inkonzisztencia tehát a vizsgált adatok alapján 2025-01-04 és 2025-01-05 között megszűnik.

11. Kontroll — 2025-01-06

Futtatás:

python scripts/control_fresh_cds_era5_day.py --date 2025-01-06

A friss CDS és a helyi CDS ismét pontosan megegyezett.

A GEE és friss CDS közötti eltérések:

Hőmérséklet

MAE:      0.00007401 °C
RMSE:     0.00008477 °C
Bias:     0.00000992 °C
Max abs:  0.00012817 °C

Felszíni légnyomás

MAE:      0.02897135 Pa
RMSE:     0.03326052 Pa
Bias:    -0.02897135 Pa
Max abs:  0.06250000 Pa

Csapadék és szélkomponensek:

MAE = 0

Ez megerősíti, hogy január 5–6. időszakában a GEE és CDS már gyakorlatilag azonos adatokat szolgáltat.

12. Validációs eredmények összefoglalása

A jelenlegi mérések alapján:

2025-01-01
    részleges eltérés,
    főleg 22–23 UTC környékén

2025-01-02
    napi szinten érzékelhető eltérés

2025-01-03
    napi szinten erősebb eltérés

2025-01-04
    jelentős eltérés
    több változóban és a teljes nap során

2025-01-05
    gyakorlatilag teljes egyezés

2025-01-06
    gyakorlatilag teljes egyezés

2025-04-01
    gyakorlatilag teljes egyezés

2025-07-01
    gyakorlatilag teljes egyezés

2025-10-01
    gyakorlatilag teljes egyezés

13. Tudományos értelmezés

A validáció alapján a GEE ECMWF/ERA5/HOURLY és a CDS reanalysis-era5-single-levels adatai normál esetben rendkívül szoros egyezést mutatnak.

A legtöbb vizsgált időszakban az eltérések:

hőmérsékletnél körülbelül 10⁻⁴ °C,

légnyomásnál néhány század Pa,

csapadék és szél esetében gyakran pontosan nulla

nagyságrendűek.

Ezek meteorológiai és klímaelemzési szempontból elhanyagolható különbségek.

Ugyanakkor 2025 januárjának elején időspecifikus inkonzisztenciát azonosítottunk.

A háromoldalú kontroll bizonyította, hogy 2025-01-04-re:

FRISS CDS = HELYI CDS

miközben:

GEE ≠ FRISS CDS

A jelenség időben egybeesik egy 2025 januárjának elejét érintő, ECMWF által dokumentált ERA5T újrafeldolgozási eseménnyel.

A jelenlegi validáció azonban nem bizonyítja közvetlenül, hogy a Google Earth Engine pontosan mely ERA5 vagy ERA5T adatverziót őrzi az érintett időpontokra.

Ezért a dolgozatban nem célszerű azt állítani, hogy:

a GEE biztosan egy régi ERA5T verziót tartalmaz.

A mérési eredmények által alátámasztott, óvatosabb következtetés:

A Google Earth Engine és a jelenlegi CDS ERA5 adatai között 2025 januárjának elején időspecifikus inkonzisztencia figyelhető meg. A jelenség időben egybeesik egy ECMWF által dokumentált ERA5T újrafeldolgozási eseménnyel, azonban az eltérés pontos adatverzió-technikai oka a jelenlegi vizsgálat alapján nem állapítható meg egyértelműen.

14. Módszertani következtetés

A validáció két fontos eredményt adott.

14.1. A GEE használható hosszú távú feldolgozásra

A normál időszakokban tapasztalt rendkívül szoros egyezés alapján a Google Earth Engine megfelelő platform a projekt hosszú távú ERA5-alapú elemzéseihez.

Ez különösen előnyös:

több évtizedes idősorok esetén;

szerveroldali aggregációhoz;

térbeli feldolgozáshoz;

éves és havi klímastatisztikák előállításához;

Google Earth Engine térképi vizualizációkhoz;

későbbi gépi tanulási feature-előkészítéshez.

14.2. Adatverzió-validáció szükséges

A január eleji anomália megmutatta, hogy nagy történelmi adatfeldolgozás előtt vagy közben érdemes automatizált keresztvalidációt alkalmazni.

A hosszú távú pipeline-ban ezért célszerű:

több véletlenszerű vagy reprezentatív időpontot CDS és GEE között összehasonlítani;

MAE / RMSE / bias / maximum eltérés metrikákat számítani;

küszöbértéket meghaladó különbségeket automatikusan megjelölni;

anomális időszakoknál kontroll CDS-letöltést futtatni;

a validációs eredményeket verziózott riportban tárolni.

15. Reprodukálhatóság

Egynapos GEE ↔ CDS validáció

python scripts/compare_gee_cds_era5_day.py --date 2025-04-01

Havi GEE ↔ CDS validáció

python scripts/compare_gee_cds_era5_month.py --month 2025-01

Háromoldalú friss CDS kontroll

python scripts/control_fresh_cds_era5_day.py --date 2025-01-04

A CDS kontrolladat újbóli letöltéséhez:

python scripts/control_fresh_cds_era5_day.py \
    --date 2025-01-04 \
    --refresh

16. Validációs outputok

A részletes CSV eredmények a következő mappában találhatók:

reports/validation/

Fontosabb fájlok:

gee_vs_cds_era5_2025_01_01.csv
gee_vs_cds_era5_2025_04_01.csv
gee_vs_cds_era5_2025_07_01.csv
gee_vs_cds_era5_2025_10_01.csv

gee_vs_cds_era5_2025_01_daily.csv
gee_vs_cds_era5_2025_01_summary.csv
gee_vs_cds_era5_2025_01_daily_mae.csv

fresh_cds_vs_local_vs_gee_2025_01_04.csv
fresh_cds_vs_local_vs_gee_2025_01_04_summary.csv
fresh_cds_vs_local_vs_gee_2025_01_04_hourly.csv

fresh_cds_vs_local_vs_gee_2025_01_05.csv
fresh_cds_vs_local_vs_gee_2025_01_05_summary.csv
fresh_cds_vs_local_vs_gee_2025_01_05_hourly.csv

fresh_cds_vs_local_vs_gee_2025_01_06.csv
fresh_cds_vs_local_vs_gee_2025_01_06_summary.csv
fresh_cds_vs_local_vs_gee_2025_01_06_hourly.csv

17. Jelenlegi döntés

A validáció alapján a projekt hosszú távú történelmi ERA5-feldolgozását érdemes Google Earth Engine-re építeni, mert:

a vizsgált időszakok túlnyomó részében a GEE és CDS közel azonos;

a GEE jelentősen egyszerűbbé teszi a több évtizedes szerveroldali aggregációt;

nem szükséges évtizednyi órás NetCDF-adatot lokálisan letölteni;

a projekt térbeli és időbeli skálázhatósága jelentősen javul.

Ugyanakkor a január eleji eset miatt a GEE-alapú hosszú távú pipeline része lesz egy adatforrás-validációs és anomáliaellenőrzési lépés.

A validáció tehát nemcsak azt igazolta, hogy a GEE alkalmas a projekt céljára, hanem azt is megmutatta, hogy az adatforrások közötti automatikus konzisztencia-ellenőrzés tudományosan indokolt és szükséges.

18. Rövid, dolgozatba illeszthető összegzés

A Google Earth Engine ERA5 órás adatai és a Copernicus Climate Data Store-ból származó ERA5 Single Levels adatok közötti konzisztenciát több lépcsőben vizsgáltuk. Négy szezonális tesztnapon, valamint egy teljes havi időszakon végeztünk térben és időben illesztett összehasonlítást ugyanazon 50 ERA5 rácsponton. A legtöbb vizsgált időszakban a két adatforrás közötti eltérés numerikus pontosságú volt. 2025 januárjának első napjaiban ugyanakkor időspecifikus inkonzisztencia jelentkezett, amely 2025. január 4-én volt a legerősebb. Egy külön, háromoldalú kontroll során a frissen lekért CDS-adatok pontosan megegyeztek a korábban feldolgozott helyi CDS Silver adatokkal, míg a Google Earth Engine adatai ettől eltértek. Január 5-től ismét közel teljes egyezés volt megfigyelhető. Az eredmények alapján a Google Earth Engine megfelelő platform a hosszú távú ERA5-alapú feldolgozáshoz, ugyanakkor a pipeline-ban adatverzió- és konzisztencia-validáció alkalmazása indokolt.