# Dolomitok meteorológiai és klímaadat-elemző rendszer

Skálázható meteorológiai és klímaadat-feldolgozó rendszer az olasz Dolomitok térségére, ERA5 reanalízis-adatok, térinformatikai elemzés és gépi tanulás felhasználásával.

A projekt egy egyetemi szakdolgozat részeként készül.

A rendszer célja nem pusztán meteorológiai adatok feldolgozása, hanem egy olyan teljes adat- és elemzési platform kialakítása, amely több évtizednyi történelmi adat alapján képes:

- hosszú távú meteorológiai és klimatikus trendek vizsgálatára,
- térbeli különbségek megjelenítésére,
- aszály- és anomáliaelemzésre,
- meteorológiai állomásokkal történő validációra,
- gépi tanulási modellek tanítására,
- valamint jövőbeli meteorológiai és klimatikus trendek becslésére.

A projekt végső célja egy olyan interaktív rendszer létrehozása, ahol a történelmi megfigyelések, a térbeli változások és a gépi tanulással készített projekciók térképeken és grafikonokon egyaránt megjeleníthetők.

---

## Projekt célja

A projekt fő célja egy **skálázható, reprodukálható és felhőalapú meteorológiai adatpipeline** kialakítása a Dolomitok térségére.

A rendszer első lépésben történelmi ERA5 meteorológiai adatokat dolgoz fel.

A jelenlegi 2025-ös dataset elsősorban **technikai baseline-ként** szolgál, amelyen a teljes adatfeldolgozási folyamat kialakítása, tesztelése és validálása történik.

A későbbi fázisban a rendszer több évtizednyi történelmi adat feldolgozására bővül.

A hosszabb idősor lehetővé teszi többek között:

- hosszú távú hőmérsékleti trendek,
- csapadéktrendek,
- szezonális változások,
- meteorológiai anomáliák,
- száraz időszakok,
- SPI és SPEI aszályindexek,
- szélsőséges események,
- valamint térbeli klímakülönbségek

vizsgálatát.

---

## Gépi tanulás és Vertex AI

A projekt egyik fő későbbi célja a feldolgozott történelmi meteorológiai adatok felhasználása gépi tanulási modellek készítéséhez.

A modellek futtatására, tanítására és menedzselésére a tervek szerint **Google Vertex AI** kerül felhasználásra.

A cél nem konkrét napi időjárási események több évre történő determinisztikus előrejelzése.

A rendszer tehát például nem azt próbálja megjósolni, hogy egy adott napon öt év múlva esni fog-e.

A cél ehelyett hosszabb távú meteorológiai és klimatikus:

- trendek,
- statisztikai jellemzők,
- anomáliák,
- és várható változási irányok

becslése.

Vizsgálható előrejelzési vagy projekciós horizontok például:

- körülbelül **1 év**,
- körülbelül **5 év**,
- akár **10 év**.

A pontos időhorizontot a rendelkezésre álló történelmi adatok, a modellek teljesítménye és a validációs eredmények alapján kell meghatározni.

A különböző időhorizontok külön-külön is vizsgálhatók és összehasonlíthatók.

Lehetséges modellezési célváltozók:

- éves átlaghőmérséklet,
- szezonális átlaghőmérséklet,
- éves csapadékmennyiség,
- szezonális csapadék,
- hőmérsékleti anomália,
- csapadékanomália,
- SPI,
- SPEI,
- extrém hőmérsékleti események gyakorisága,
- extrém csapadékos időszakok gyakorisága.

A gépi tanulási modellek eredményeit történelmi adatokon végzett visszateszteléssel kell értékelni.

Például:

```text
Tanítás:
1980–2010

      ↓

Predikció:
2011–2020

      ↓

Összehasonlítás:
tényleges ERA5 adatokkal
```

Ez lehetővé teszi annak mérését, hogy a modell mennyire képes korábban nem látott időszakok trendjeinek becslésére.

---

## Google Earth Engine és térbeli elemzés

A projekt következő fontos része a meteorológiai adatok térinformatikai feldolgozása.

Ehhez a tervek szerint **Google Earth Engine (GEE)** is felhasználásra kerül.

A Google Earth Engine segítségével több évtizednyi meteorológiai adat térben és időben is elemezhető.

A későbbi vizualizációk között szerepelhetnek:

- éves átlaghőmérsékleti térképek,
- csapadéktérképek,
- hőmérsékleti trendtérképek,
- csapadéktrend-térképek,
- hőmérsékleti anomáliák,
- csapadékanomáliák,
- SPI térképek,
- SPEI térképek,
- szélsőséges meteorológiai események,
- történelmi és jövőbeli projekciók összehasonlítása.

A hosszú távú cél az, hogy egy adott terület történelmi és becsült jövőbeli meteorológiai állapota vizuálisan is összehasonlítható legyen.

---

## Tervezett végső rendszer

A projekt hosszú távú architektúrája várhatóan az alábbi felépítést követi:

```text
          Több évtizednyi ERA5 adat
                    │
                    ▼
        Bronze → Silver → Gold
           adatfeldolgozás
                    │
                    ▼
        napi / havi / szezonális /
              éves datasetek
                    │
                    ▼
             Feature engineering
                    │
          ┌─────────┼─────────┐
          ▼         ▼         ▼
       Trendek   Anomáliák  SPI / SPEI
          │         │         │
          └─────────┼─────────┘
                    ▼
                 BigQuery
                    │
                    ▼
               Vertex AI
                    │
                    ▼
        1 / 5 / 10 éves trend-
               projekciók
                    │
                    ▼
          Google Earth Engine
                    │
                    ▼
        térbeli megjelenítés
                    │
                    ▼
              webes felület
                    │
          ┌─────────┼─────────┐
          ▼         ▼         ▼
       térképek  grafikonok  projekciók
```

---

## Tervezett webes vizualizáció

A projekt végső fázisában egy egyszerű, interaktív webes felület készülhet.

A cél az, hogy a projekt eredményei ne csak Python scriptekből vagy statikus ábrákból legyenek elérhetők, hanem vizuálisan is könnyen bemutathatók legyenek.

Egy későbbi felület például lehetővé teheti:

```text
Helyszín:
Passo Giau

Meteorológiai változó:
Hőmérséklet

Időszak:
1990–2025

Megjelenítés:
Történelmi trend
```

vagy:

```text
Helyszín:
Passo Giau

Meteorológiai változó:
Hőmérséklet

Projekció:
2026–2035

Modell:
Vertex AI
```

A weboldalon megjelenhetnek:

- interaktív térképek,
- idősoros grafikonok,
- éves és szezonális trendek,
- anomáliák,
- SPI/SPEI értékek,
- történelmi ERA5 adatok,
- gépi tanulási projekciók,
- különböző területek összehasonlítása.

---

## Vizsgálati terület

A projekt elsődleges vizsgálati területe az **olasz Alpok keleti részén, a Dolomitok térségében** található.

A jelenlegi ERA5 munkaterület egy reprodukálható téglalap alakú bounding box.

Koordinátái:

- **északi határ:** 46.75° N
- **nyugati határ:** 10.75° E
- **déli határ:** 45.75° N
- **keleti határ:** 13.00° E

A jelenlegi ERA5 0.25°-os rácson ez:

- **5 szélességi koordinátát**,
- **10 hosszúsági koordinátát**,
- összesen **50 ERA5 rácspontot**

eredményez.

A vizsgálati terület a Dolomitok jelentős részét és annak közvetlen környezetét fedi le.

A cél nem kizárólag egyetlen magashegyi helyszín – például a Passo Giau – vizsgálata, hanem egy topográfiailag és meteorológiailag változatosabb régió elemzése.

A téglalap alakú bounding box **nem a Dolomitok pontos földrajzi vagy geológiai határa**.

Elsősorban egy konzisztens és reprodukálható adatgyűjtési munkaterületként szolgál.

A vizsgálati terület részletes dokumentációja:

[**Vizsgálati terület – Study Area**](docs/study_area.md)

---

## Adatforrás

A jelenlegi baseline adatforrás:

**ERA5 Single Levels**

Adatszolgáltató:

**Copernicus Climate Change Service / ECMWF**

CDS dataset azonosító:

```text
reanalysis-era5-single-levels
```

A jelenlegi pipeline tehát **ERA5 Single Levels** adatokat használ.

Az ERA5-Land egy később külön vizsgálható alternatív vagy kiegészítő adatforrás lehet, de nem azonos a jelenleg feldolgozott datasettel.

---

## Feldolgozott meteorológiai változók

A jelenlegi pipeline az alábbi órás ERA5 változókat tölti le:

- 2 méteres levegőhőmérséklet,
- teljes csapadékmennyiség,
- felszíni légnyomás,
- 10 méteres szél U komponense,
- 10 méteres szél V komponense.

A Silver rétegben többek között az alábbi változók jelennek meg:

```text
valid_time
latitude
longitude
t2m_c
sp
u10
v10
wind_speed_10m
tp_mm
```

---

## Egységkonverziók

A pipeline az ERA5 nyers változóit elemzésre alkalmas egységekre alakítja.

### Hőmérséklet

```text
Kelvin
  ↓
Celsius
```

### Csapadék

```text
méter
  ↓
milliméter
```

### Szélsebesség

A 10 méteres horizontális szélsebesség az U és V komponensekből készül:

```text
wind_speed = sqrt(u10² + v10²)
```

---

## Pipeline architektúra

A jelenlegi feldolgozás Bronze–Silver–Gold szemléletet követ.

```text
Copernicus Climate Data Store
              │
              ▼
        havi ERA5 NetCDF
              │
              ▼
            Bronze
              │
              ▼
      órás tisztított adatok
              │
              ▼
            Silver
              │
              ▼
       napi térbeli adatok
              │
              ▼
             Gold
              │
              ▼
      éves spatial summary
              │
              ▼
     statisztikák / térképek
```

---

## Bronze réteg

A Bronze réteg a Copernicus Climate Data Store-ból letöltött nyers ERA5 NetCDF fájlokat tartalmazza.

Egy hónaphoz jellemzően külön instant és accumulated NetCDF állomány tartozik.

Például:

```text
data_stream-oper_stepType-instant.nc
data_stream-oper_stepType-accum.nc
```

Az instant fájl jelenleg többek között:

```text
t2m
sp
u10
v10
```

változókat tartalmaz.

Az accumulated fájl:

```text
tp
```

változót tartalmaz.

A nyers ERA5 állományok reprodukálhatók a letöltési script segítségével, ezért nem szükséges őket Git verziókövetés alatt tárolni.

---

## Silver réteg

A Silver dataset az órás meteorológiai adatokat tartalmazza ERA5 rácspontonként.

A teljes 2025-ös Dolomitok dataset esetén:

```text
365 nap
×
24 óra
×
50 rácspont
=
438 000 rekord
```

Kimeneti fájl:

```text
data/processed/yearly/
silver_era5_dolomites_hourly_grid_2025.parquet
```

A Silver dataset strukturális validációja sikeresen megtörtént.

```text
Napok száma:      365
Rácspontok száma: 50
Rekordok száma:   438 000

Hiányzó érték:    0
Duplikáció:       0
```

---

## Napi Gold Grid

A Silver órás adataiból minden naphoz és minden ERA5 rácsponthoz egy aggregált Gold rekord készül.

2025 esetén:

```text
365 nap
×
50 rácspont
=
18 250 rekord
```

Kimeneti fájl:

```text
data/processed/yearly/
gold_era5_dolomites_daily_grid_2025.parquet
```

A dataset főbb változói:

```text
date
latitude
longitude
avg_temp_c
min_temp_c
max_temp_c
daily_precipitation_mm
avg_wind_speed_10m
max_wind_speed_10m
avg_u10
avg_v10
avg_surface_pressure_pa
hour_count
```

---

## Napi csapadék számítása

A csapadék aggregációja eltér a legtöbb meteorológiai változóétól.

Az órás csapadékértékeket nem átlagoljuk.

A napi csapadék az órás `tp_mm` értékek összege:

```text
24 × órás tp_mm
       │
       ▼
      SUM
       │
       ▼
daily_precipitation_mm
```

Minden napi Gold Grid rekord pontosan **24 órás mérési időpontból** készül.

A validáció eredménye:

```text
Napok száma:            365
Rácspontok száma:       50
Gold Grid rekordok:     18 250

Hiányzó érték:          0
Duplikáció:             0
Nem teljes 24 órás nap: 0
```

---

## Éves térbeli összefoglaló

A napi Gold Gridből minden ERA5 rácsponthoz egy éves összesítő rekord készül.

2025 esetén:

```text
50 ERA5 rácspont
=
50 éves spatial summary rekord
```

Kimenetek:

```text
data/processed/yearly/
gold_era5_dolomites_spatial_summary_2025.parquet
```

és:

```text
data/processed/yearly/
gold_era5_dolomites_spatial_summary_2025.csv
```

A dataset főbb változói:

```text
latitude
longitude
annual_avg_temp_c
annual_min_temp_c
annual_max_temp_c
annual_total_precipitation_mm
max_daily_precipitation_mm
annual_avg_wind_speed_10m
annual_max_wind_speed_10m
annual_avg_surface_pressure_pa
day_count
```

Validáció:

```text
Rácspontok száma: 50
Nap/rácspont:     365

Hiányzó érték:    0
Duplikáció:       0
```

---

## 2025-ös baseline eredmények

A teljes 2025-ös Dolomitok munkaterület feldolgozása elkészült.

Fontos, hogy **egy év adataiból még nem vonhatók le hosszú távú klímaváltozási következtetések**.

A 2025-ös dataset jelenleg elsősorban:

- a pipeline működésének,
- az adatminőségnek,
- az aggregációknak,
- valamint a térbeli feldolgozásnak

az ellenőrzésére szolgál.

### Éves átlaghőmérséklet

A vizsgálati terület ERA5 rácspontjain:

```text
0.289 °C
→
15.375 °C
```

### Éves teljes csapadék

```text
872.954 mm
→
2501.215 mm
```

### Legnagyobb napi csapadék

```text
80.219 mm
```

Ezek az értékek **ERA5 rácscellákra vonatkozó reanalízis-becslések**, nem közvetlen meteorológiai állomásmérések.

---

## Térbeli vizualizáció

A jelenlegi pipeline GeoPandas, Matplotlib és Contextily segítségével az ERA5 rácspontok térképi megjelenítésére is képes.

### Éves átlaghőmérséklet

A 2025-ös éves átlaghőmérsékleti térkép:

```text
reports/figures/
dolomites_annual_avg_temperature_basemap_2025.png
```

A térképen mind az **50 ERA5 rácspont** megjelenik.

A pontok színe a 2025-ös éves átlaghőmérsékletet reprezentálja.

A megfigyelt éves átlaghőmérsékleti tartomány:

```text
0.289 °C → 15.375 °C
```

### Éves teljes csapadékmennyiség

A 2025-ös éves teljes csapadékmennyiség térképe:

```text
reports/figures/
dolomites_annual_precipitation_basemap_2025.png
```

A térképen szintén mind az **50 ERA5 rácspont** megjelenik.

A pontok színe az adott rácspont 2025-ös éves teljes csapadékmennyiségét reprezentálja milliméterben.

A vizsgált munkaterületen az éves csapadékmennyiség:

```text
872.954 mm → 2501.215 mm
```

tartományban változott.

A térképen már a 2025-ös baseline esetén is jelentős térbeli eltérések figyelhetők meg az egyes ERA5 rácspontok között.

A térkép azonban kizárólag a **2025-ös év ERA5 térbeli eloszlását** mutatja, ezért önmagában nem használható hosszú távú éghajlati trendek megállapítására.

### Alaptérkép

Mindkét jelenlegi vizualizációhoz:

```text
CartoDB Positron
```

alaptérkép kerül felhasználásra.

A jelenlegi lokális vizualizációk később Google Earth Engine-alapú interaktív térképekkel egészülnek ki.

---

## Meteorológiai állomások integrációja

A későbbi kutatás egyik fontos eleme valódi meteorológiai állomások adatainak integrálása.

Az állomásadatok külön adatpipeline-on keresztül kerülhetnek feldolgozásra.

Tervezett felépítés:

```text
Meteorológiai állomás
        │
        ▼
      Bronze
        │
        ▼
      Silver
        │
        ▼
       Gold
        │
        ▼
ERA5 összehasonlítás
```

Az ERA5 és az állomásadatok összehasonlításánál több statisztikai mutató is használható.

Például:

- bias,
- MAE,
- RMSE,
- korreláció.

A hegyvidéki területeken különösen fontos figyelembe venni az ERA5 rácspont és az állomás tényleges tengerszint feletti magassága közötti eltérést.

---

## Projektstruktúra

A repository főbb elemei:

```text
dolomites-cds/
│
├── README.md
├── pipeline_run_summary.md
├── requirements.txt
├── .gitignore
│
├── era5_ingest_passogiau.py
├── inspect_era5_nc.py
│
├── docs/
│   └── study_area.md
│
├── data/
│   └── processed/
│       └── yearly/
│
├── reports/
│   └── figures/
│       ├── dolomites_annual_avg_temperature_basemap_2025.png
│       └── dolomites_annual_precipitation_basemap_2025.png
│
└── scripts/
    ├── create_dolomites_yearly_silver.py
    ├── inspect_dolomites_yearly_silver.py
    ├── create_dolomites_yearly_gold_grid.py
    ├── inspect_dolomites_yearly_gold_grid.py
    ├── create_dolomites_yearly_spatial_summary.py
    ├── inspect_dolomites_yearly_spatial_summary.py
    ├── plot_dolomites_temperature_basemap_2025.py
    └── plot_dolomites_precipitation_basemap_2025.py
```

A nagy méretű és reprodukálható nyers vagy köztes meteorológiai állományok nem kerülnek Git verziókövetés alá.

---

## Technológiai stack

### Jelenleg használt technológiák

- Python
- pandas
- NumPy
- xarray
- netCDF4
- Parquet
- GeoPandas
- Matplotlib
- Contextily
- tqdm
- Copernicus Climate Data Store API
- Git
- GitHub

### Google Cloud

A projekt felhőalapú architektúrájának részei:

- Google Cloud Storage
- BigQuery

A későbbi fázisok tervezett technológiái:

- Google Earth Engine
- Vertex AI

---

## Kutatási folyamat

A projekt várható kutatási és fejlesztési folyamata:

```text
1. ERA5 pipeline kialakítása
                ✅
                 │
                 ▼
2. 2025 baseline feldolgozás
                ✅
                 │
                 ▼
3. Spatial dataset és alap térképek
                ✅
                 │
                 ▼
4. Több évtizednyi történelmi adat
                 │
                 ▼
5. Havi / szezonális aggregáció
                 │
                 ▼
6. Trendek és anomáliák
                 │
                 ▼
7. SPI / SPEI
                 │
                 ▼
8. Meteorológiai állomások
                 │
                 ▼
9. ERA5-validáció
                 │
                 ▼
10. Feature engineering
                 │
                 ▼
11. Klasszikus ML baseline
                 │
                 ▼
12. Vertex AI
                 │
                 ▼
13. Jövőbeli trendprojekciók
                 │
                 ▼
14. Google Earth Engine térképek
                 │
                 ▼
15. Interaktív webes megjelenítés
```

---

## Jelenlegi állapot

### Elkészült

- [x] ERA5 CDS API kapcsolat
- [x] havi ERA5 letöltési workflow
- [x] automatikus ZIP kicsomagolás
- [x] teljes 2025-ös ERA5 adatletöltés
- [x] 2025 éves Silver dataset
- [x] Silver validáció
- [x] napi Gold Grid
- [x] Gold Grid validáció
- [x] éves spatial summary
- [x] spatial summary validáció
- [x] éves hőmérsékleti térkép
- [x] éves teljes csapadéktérkép
- [x] alaptérképes geospatial vizualizáció
- [x] reprodukálható Dolomitok munkaterület
- [x] Study Area dokumentáció
- [x] alap Bronze–Silver–Gold pipeline
- [x] 2025-ös térbeli baseline vizualizáció

---

## Következő lépések

### Adatfeldolgozás

- [ ] többéves ERA5 adatfeldolgozás
- [ ] több évtizedes történelmi dataset
- [ ] havi aggregáció
- [ ] szezonális aggregáció
- [ ] éves aggregációk továbbfejlesztése

### Klímaelemzés

- [ ] hosszú távú hőmérsékleti trendek
- [ ] hosszú távú csapadéktrendek
- [ ] hőmérsékleti anomáliák
- [ ] csapadékanomáliák
- [ ] SPI
- [ ] SPEI
- [ ] extrém események vizsgálata

### Térinformatika

- [ ] vizsgálati terület pontosabb GIS maszkolása
- [ ] Google Earth Engine integráció
- [ ] hőmérsékleti trendtérképek
- [ ] csapadéktrend-térképek
- [ ] aszálytérképek
- [ ] anomáliatérképek

### Validáció

- [ ] meteorológiai állomásadatok beszerzése
- [ ] állomás Bronze pipeline
- [ ] állomás Silver pipeline
- [ ] állomás Gold pipeline
- [ ] ERA5 és állomásadatok összehasonlítása
- [ ] bias
- [ ] MAE
- [ ] RMSE
- [ ] korreláció

### Gépi tanulás

- [ ] feature engineering
- [ ] klasszikus ML baseline
- [ ] időalapú train / validation / test felosztás
- [ ] backtesting
- [ ] Vertex AI integráció
- [ ] körülbelül 1 éves projekció
- [ ] többéves projekció
- [ ] 5 éves horizont vizsgálata
- [ ] 10 éves horizont lehetőségének vizsgálata

### Prezentáció

- [ ] interaktív Google Earth Engine vizualizáció
- [ ] webes dashboard / alkalmazás
- [ ] történelmi grafikonok
- [ ] interaktív térképes vizualizáció
- [ ] modellprojekciók megjelenítése

---

## Tudományos korlátok

A projekt során több fontos korlátozást is figyelembe kell venni.

### ERA5 térbeli felbontás

Az ERA5 jelenlegi rácsa körülbelül 0.25°.

Ez hegyvidéki környezetben viszonylag durva felbontás.

Egy ERA5 rácspont ezért nem tekinthető egy adott meteorológiai állomás vagy hegycsúcs közvetlen mérésének.

### Domborzat

A Dolomitok rendkívül változatos domborzata miatt egy ERA5 rácscella több különböző magassági és felszíni környezetet reprezentálhat.

Ez különösen fontos:

- hőmérséklet,
- csapadék,
- felszíni légnyomás

elemzésénél.

### Egyetlen baseline év

A jelenlegi 2025-ös dataset egyetlen év meteorológiai viszonyait reprezentálja.

Ez megfelelő:

- a pipeline tesztelésére,
- az aggregációs logika validálására,
- a térbeli feldolgozás ellenőrzésére,
- valamint az első vizualizációk elkészítésére.

Nem elegendő azonban hosszú távú klímatrendek meghatározására.

Ehhez több évtizednyi történelmi adatsorra van szükség.

### Hosszú távú előrejelzés

Az 5–10 éves projekciók nem tekinthetők klasszikus időjárás-előrejelzésnek.

A gépi tanulási modellek célja ebben az esetben hosszabb távú:

- trendek,
- statisztikai változások,
- szezonális vagy éves jellemzők,
- anomáliák

becslése.

Az ilyen eredményeket ezért **trendprojekcióként vagy statisztikai klímabecslésként** kell értelmezni.

---

## Reprodukálhatóság

A projekt egyik fontos célja, hogy a teljes adatfeldolgozás reprodukálható legyen.

A nyers ERA5 állományok ezért nem szükségesek a repository-ban.

A feldolgozási lánc:

```text
ERA5
  │
  ▼
NetCDF
  │
  ▼
Silver
  │
  ▼
Gold Grid
  │
  ▼
Spatial Summary
  │
  ▼
Klímaelemzés
  │
  ▼
ML
  │
  ▼
Vizualizáció
```

A pipeline fontosabb feldolgozási szakaszai külön validációs scriptekkel ellenőrizhetők.

---

## Dokumentáció

További dokumentáció:

- [Vizsgálati terület](docs/study_area.md)
- [Pipeline futási összefoglaló](pipeline_run_summary.md)

---

## Projekt státusza

**Aktív fejlesztés**

A jelenlegi validált baseline:

```text
Adatforrás:
ERA5 Single Levels

Év:
2025

Vizsgálati terület:
Dolomitok és közvetlen környezetük

ERA5 rácspontok:
50

Órás Silver rekordok:
438 000

Napi Gold Grid rekordok:
18 250

Éves spatial summary rekordok:
50

Hiányzó értékek:
0

Duplikációk:
0

Elkészült baseline térképek:
- éves átlaghőmérséklet
- éves teljes csapadékmennyiség
```

---

## Hosszú távú cél

A projekt végső célja egy olyan teljes meteorológiai és klímaelemző rendszer létrehozása, amelyben:

```text
TÖRTÉNELMI ADATOK
        │
        ▼
  KLÍMATRENDEK
        │
        ▼
  GÉPI TANULÁS
        │
        ▼
JÖVŐBELI PROJEKCIÓK
        │
        ▼
  TÉRBELI ELEMZÉS
        │
        ▼
INTERAKTÍV WEBES FELÜLET
```

A rendszer végül lehetővé teheti, hogy egy adott területre – például a Passo Giau vagy a Dolomitok más részeire – egyszerre legyenek megtekinthetők:

- a történelmi meteorológiai adatok,
- a hosszú távú trendek,
- a térbeli változások,
- az anomáliák,
- az aszályindikátorok,
- és a gépi tanulási modellek által becsült jövőbeli változások.

A cél tehát nem pusztán egy adatpipeline létrehozása, hanem egy teljes, adatvezérelt **meteorológiai és klímaelemző platform** kialakítása.