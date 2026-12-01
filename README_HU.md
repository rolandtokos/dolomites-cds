# Dolomites Weather

**Felhőalapú meteorológiai adatfeldolgozás, klimatológiai elemzés és gépi tanulás a Dolomitok és a környező alpesi térségek adataival.**

[English documentation / Angol dokumentáció](README.md)

### 🌐 Élő webalkalmazás

**[Dolomites Weather – Interaktív dashboard megnyitása](https://dolomites-weather-web-uyisethwba-ew.a.run.app)**

Historikus ERA5-adatok, interaktív térképek, éghajlati trendek, aszályindexek és CMIP6-klímaprojekciók megjelenítése.

> **BSc-szakdolgozati projekt · Pannon Egyetem, Műszaki Informatikai Kar · 2026**  
> **Készítette:** Tokos Roland  
> **Szakdolgozat címe:** *Skálázható felhőalapú datapipeline és gépi tanulás alapú időjárás-előrejelző rendszer fejlesztése*  
> **Állapot:** Megvalósított és kiértékelt kutatási prototípus; a korlátokat lásd a [Megvalósított állapot és korlátok](#megvalósított-állapot-és-korlátok) részben.

## A projekt bemutatása

A Dolomites Weather egy Google Cloudra épülő, összetett meteorológiai adatplatform. A rendszer meteorológiai adatok kinyerését, tisztítását, ellenőrzését, elemzését és interaktív megjelenítését valósítja meg. Egyesíti a történeti ERA5-adattárházat, az ütemezett napi adatfrissítést, a klimatológiai statisztikákat, a független teszthalmazon értékelt rövid távú hőmérsékletbecslő modelleket és a CMIP6-éghajlati projekciókat.

A projekt egyben a **felhőalapú adatfeldolgozási, adatmérnöki, térinformatikai és alkalmazott gépi tanulási** megoldások gyakorlati demonstrációja.

**Megvalósított funkciók**

- **1976–2025 közötti ERA5 Single Levels** historikus adatok feldolgozása **50 rácsponton**, Bronze–Silver–Gold adatrétegzéssel.
- Adattárolás és elemzés **Google Cloud Storage** és **BigQuery** használatával, Python- és SQL-transzformációkkal.
- Működő, ütemezett napi **Google Earth Engine → Cloud Run Job → Cloud Storage → BigQuery** inkrementális adatpipeline.
- ERA5-adatkinyerési útvonalak összehasonlítása, valamint **12 meteorológiai referenciaállomás** bevonásával végzett validáció.
- Hőmérsékleti és csapadéktrendek, szélsőségesen meleg napok, hőhullámok, illetve **SPI/SPEI** aszályindexek elemzése.
- **Vertex AI** modelltréning és független tesztelés **T+1, T+3 és T+7** napos hőmérsékletbecslésre.
- **10 CMIP6-modellből álló ensemble** a **2027–2031** közötti időszakra, SSP2-4.5 és SSP5-8.5 forgatókönyvekkel; külön Ridge-regressziós korrekciós kísérlet.
- **Cloud Runon futó, többoldalas Streamlit-alkalmazás**, BigQuery- és Earth Engine-integrációval.

## Vizsgálati terület és adatforrások

| Jellemző | Érték |
| --- | --- |
| Földrajzi terület | Dolomitok és környező alpesi térségek |
| Szélesség | 45,75° É–46,75° É |
| Hosszúság | 10,75° K–13,00° K |
| ERA5 rácshálózat | 0,25°; 50 kijelölt rácspont |
| Historikus időszak | 1976.01.01–2025.12.31 |
| Historikus napi rácspontrekordok | **913 150** |
| Meteorológiai adatforrás | ECMWF / Copernicus Climate Change Service, ERA5 Single Levels |
| Klímaprojekciók adatforrása | NASA NEX-GDDP-CMIP6 |
| Projekciós időszak | 2027–2031 |

A téglalap alakú mintaterület **reprodukálható adatgyűjtési terület**, nem a Dolomitok geológiai határának pontos leképezése. Az ERA5 **reanalízis-adatkészlet**, nem minden rácsponthoz tartozó közvetlen mérőállomási megfigyelés.

A feldolgozott meteorológiai változók: kétméteres léghőmérséklet (`t2m`), teljes csapadékmennyiség (`tp`), felszíni légnyomás (`sp`), illetve a tízméteres szél keleti és északi komponense (`u10`, `v10`). A feldolgozás egységkonverziókat, órás–napi aggregációkat és származtatott szélsebességet is tartalmaz.

## Rendszerarchitektúra

```mermaid
flowchart TD
    CDS[Copernicus CDS / történeti ERA5] --> Bronze[GCS Bronze / forrásadatok]
    GEE[Google Earth Engine / napi ERA5] --> Daily[Cloud Run Job / napi adatkinyerés]
    Scheduler[Cloud Scheduler] --> Daily
    Daily --> Bronze
    Bronze --> Silver[Python-transzformációk / Silver]
    Silver --> Gold[BigQuery Gold-táblák]
    Gold --> Climate[Klimatológia és állomásvalidáció]
    Gold --> Features[BigQuery jellemzőképzés]
    Features --> Vertex[Vertex AI tanítás és kiértékelés]
    CMIP[NASA NEX-GDDP-CMIP6] --> Projections[CMIP6 ensemble és historikus korrekció]
    Projections --> Gold
    Gold --> App[Streamlit / Cloud Run]
    GEE --> App
    Climate --> Reports[Eredmények és diagramok]
    Vertex --> Reports
```

A komponensek külön feladatot látnak el: a Cloud Storage a forrás- és köztes állományokat tárolja, a BigQuery az analitikai adattáblákat biztosítja, a Vertex AI-ban modellfuttatások történnek, a Cloud Run pedig a napi adatfeldolgozást és a webalkalmazást futtatja. Az üzemeltetés ellenőrzését Cloud Logging és Cloud Monitoring támogatja.

### Történeti ERA5-adatpipeline

1. Historikus ERA5-adatok kinyerése a Copernicus Climate Data Store szolgáltatásából.
2. Nyers adatok megőrzése a **Bronze** rétegben.
3. Időbélyegek, változónevek és mértékegységek egységesítése a **Silver** rétegben.
4. Napi rácspontos, havi, éves és térbeli **Gold** adatkészletek előállítása.
5. Teljességi, egyediségi, aggregációs és adatútvonal-összehasonlító ellenőrzések.
6. Eredmények publikálása BigQuery-táblákban és kutatási riportokban.

A 2025-ös technikai bázisévhez az órás Silver-adatkészlet **438 000 rekordot** (365 × 24 × 50), a napi Gold Grid pedig **18 250 rekordot** (365 × 50) tartalmaz.

### Napi inkrementális adatfeldolgozás

Az automatizált feldolgozás **Cloud Scheduler, Docker-alapú Cloud Run Job, Earth Engine, GCS és BigQuery** szolgáltatásokra épül. A szakdolgozatban dokumentált ütemezés **naponta 08:00, Europe/Budapest időzónában**. A rendszer az új UTC-nap betöltése előtt ellenőrzi, hogy mind az 50 rácspontra rendelkezésre áll-e **24 teljes órányi forrásadat**, majd Bronze CSV-, Silver Parquet- és BigQuery Gold-kimeneteket készít. A megismételt betöltések kezelése idempotens.

**Lefedettségi megjegyzés:** a napi pipeline 2026 novemberében indult. Ez **nem jelenti**, hogy a 2025 végével záruló historikus állomány és az inkrementális időszak közötti valamennyi hiányzó 2026-os nap már vissza lett töltve.

Kapcsolódó forráskód: [`deploy/cloud_run_daily/`](deploy/cloud_run_daily/) és [`scripts/run_cloud_daily_job.py`](scripts/run_cloud_daily_job.py).

## Adatvalidáció és klimatológiai eredmények

Az 1976–2025-ös historikus adatokon megtörtént a nap–rácspont párok teljességi és duplikációellenőrzése. A 2025-ös Earth Engine- és külön lekért CDS-ERA5-adatok napi átlaghőmérsékletére számított **MAE 0,00255 °C** volt. Ez **két ERA5-adatkinyerési és feldolgozási útvonal egyezőségét** mutatja, nem a valódi mérőállomási adatokhoz viszonyított pontosságot.

Az állomási validáció **12 meteorológiai mérőhelyet** érintett **Trentino, Dél-Tirol, Friuli–Venezia Giulia és Kelet-Tirol** térségében. A magasságkülönbségek és az eltérő mérési módszertanok jelentős helyi eltéréseket eredményezhetnek.

**Az 1976–2025-ös idősor főbb eredményei:**

| Mutató | Eredmény | Értelmezés |
| --- | ---: | --- |
| Éves átlaghőmérséklet trendje | **+0,651 °C/évtized** | Statisztikailag szignifikáns |
| Szélsőségesen meleg napok változása | **+7,02 nap/évtized** | Szignifikáns növekedés |
| Éves csapadék becsült trendje | +26,75 mm/évtized | **Nem** szignifikáns |
| SPI/SPEI aszályindexek | Nincs egységes szignifikáns lineáris trend | Általános aszályosodási következtetés nem igazolt |
| Trendtől megtisztított nyári hőmérséklet–csapadék korreláció | **r = −0,619** | Statisztikai kapcsolat, **nem oksági bizonyíték** |

A részletes adatok és ábrák: [`reports/validation/`](reports/validation/), [`reports/figures/`](reports/figures/), [`reports/data/`](reports/data/), valamint a [`scripts/`](scripts/) elemzőprogramjai.

## Rövid távú hőmérsékletbecslés – Vertex AI

A modellfeladat három külön regresszióra épül: **T+1** (következő nap), **T+3** (három nap múlva) és **T+7** (hét nap múlva). A BigQuery-ben előállított jellemzőtábla a rácspontot `grid_id` mezővel azonosítja, dátum szerint partícionált és rácspont szerint klaszterezett. Késleltetett és gördülő meteorológiai jellemzőket használ, a jellemzők előállításánál pedig figyelembe veszi az időrendet.

### Időalapú adatszétválasztás

| Adatrész | Időszak | Rekordok |
| --- | --- | ---: |
| Tanítás | 1976.01.30–2015.12.24 | 728 700 |
| Validáció | 2016.01.01–2020.12.24 | 91 000 |
| Független teszt | 2021.01.01–2025.12.24 | 90 950 |
| **Összesen** | | **910 650** |

A modellek tanítása **sikeresen megtörtént a Google Vertex AI Custom Job környezetében**. A dokumentált rövid távú vizsgálatok **HistGradientBoosting-regressziót** és perzisztenciaalapú referenciamodellt hasonlítanak össze, horizontonként **ugyanazon 90 950 tesztrekordon**.

### Független teszthalmaz eredményei

| Horizont | Perzisztencia MAE (°C) | ML MAE (°C) | MAE-javulás | ML RMSE (°C) | ML R² |
| --- | ---: | ---: | ---: | ---: | ---: |
| **T+1** | 1,2728 | **1,1277** | **11,40%** | 1,4884 | 0,9691 |
| **T+3** | 2,3328 | **1,9836** | **14,97%** | 2,5495 | 0,9093 |
| **T+7** | 2,9112 | **2,3529** | **19,18%** | 2,9818 | 0,8759 |

**Értelmezés:** ezek a kiválasztott ERA5-rácshálózaton, az adott célváltozóra mért időben független teszteredmények. Nem bizonyítják, hogy a modellek minden más referenciát vagy a numerikus időjárás-előrejelző rendszereket is felülmúlják.

Kapcsolódó könyvtárak: [`sql/`](sql/), [`vertex_ai/training/`](vertex_ai/training/), [`vertex_ai/training_t3/`](vertex_ai/training_t3/), [`vertex_ai/training_t7/`](vertex_ai/training_t7/), [`vertex_ai/evaluation/`](vertex_ai/evaluation/) és [`vertex_ai/jobs/`](vertex_ai/jobs/).

**Még nem megvalósított üzemeltetési elem:** a modellek automatikus napi inferenciája és a rövid távú előrejelzések közvetlen Streamlit-kiszolgálása.

## CMIP6-éghajlati projekciók és Ridge-kísérlet

A klímaprojekciókhoz **10 NASA NEX-GDDP-CMIP6-modell**, **50 rácspont**, valamint **SSP2-4.5 és SSP5-8.5** kibocsátási forgatókönyvek adatai kerültek feldolgozásra. A **2027–2031** közötti hőmérsékleti ensemble-értékeket az **1995–2014-es ERA5 referencia-időszakhoz** igazítva állítottam elő, majd BigQuery Gold-táblában összesítettem.

| A 2027–2031-es időszak becsült átlaga | Hőmérséklet |
| --- | ---: |
| SSP2-4.5 | **8,138 °C** |
| SSP5-8.5 | **8,333 °C** |
| Az ötéves forgatókönyvátlagok különbsége | **+0,195 °C** |

A **0,195 °C** a **két forgatókönyv becsült ötéves átlagának különbsége**. Nem a 2027 és 2031 közötti felmelegedés mértékét, és nem a történeti referencia-időszakhoz képesti változást fejezi ki.

A külön historikus, klimatológiai hőmérséklet-korrekciós kísérlet eredményei:

| Historikus korrekciós eljárás | MAE (°C) |
| --- | ---: |
| Korrekció nélküli CMIP6-modellérték | 1,5512 |
| Ridge-regresszió | 0,7563 |
| Modellenkénti és rácspontonkénti referenciaeltérés-korrekció | **0,4566** |

A vizsgált historikus korrekciós feladatban az egyszerűbb referenciaeltérés-korrekció jobban teljesített a Ridge-regressziónál. **Ezek a hibák nem hasonlíthatók közvetlenül a T+1/T+3/T+7 előrejelzési MAE-értékekhez.**

Kapcsolódó könyvtárak: [`vertex_ai/cmip6/`](vertex_ai/cmip6/) és [`vertex_ai/annual_forecast/`](vertex_ai/annual_forecast/). A tízmodell-es eredmények a `vertex_ai/cmip6/ensemble_results_10_models/` könyvtárban találhatók.

## Interaktív Streamlit-alkalmazás

A magyar nyelvű webalkalmazás **megvalósult és külön Cloud Run-szolgáltatásként fut**. A történeti adatokhoz és az elemzésekhez az előkészített **BigQuery Gold** adatkészleteket használja, a térképi megjelenítéshez pedig Google Earth Engine-rétegeket is alkalmaz.

| Oldal | Funkció |
| --- | --- |
| Áttekintés (`pages/0_Attekintes.py`) | A projekt bemutatása, fontos mutatók |
| Történeti ERA5-térkép (`pages/1_ERA5_terkep.py`) | Idősorok és térbeli meteorológiai különbségek |
| Műholdas és klímatérkép (`pages/2_GEE_muholdas_terkep.py`) | Earth Engine műholdas, domborzati és földrajzi rétegek |
| Klímaprojekciók (`pages/08_CMIP6_Klimaprojekciok.py`) | A 2027–2031-es CMIP6-forgatókönyvek |

A közös felületi és térképi modulok a [`dashboard/`](dashboard/) könyvtárban találhatók, a felhőbeli telepítési csomag pedig a [`deploy/cloud_run_streamlit/`](deploy/cloud_run_streamlit/) mappában. Egyes funkciók helyi futtatáshoz megfelelő GCP- és Earth Engine-jogosultságokat igényelhetnek.

## Válogatott kutatási ábrák

A repozitórium reprodukálható kutatási diagramokat és térinformatikai validációs eredményeket is tartalmaz. Néhány példa:

![Az ERA5 éves átlaghőmérsékletének trendje, 1976–2025](reports/figures/era5_temperature_1976_2025_trend.png)

*Hosszú távú éves hőmérsékleti trend a kijelölt ERA5-mintaterületen.*

![Tizenkét validált meteorológiai referenciaállomás](reports/geospatial/stations/validation_12/validated_station_map_12.png)

*A regionális állomásvalidációba bevont mérőhelyek térképe.*

A további ábrák a [`reports/`](reports/figures/) könyvtárban találhatók.

## A repozitórium szerkezete

```text
dolomites-cds/
├── README.md                      # Angol dokumentáció
├── README_HU.md                   # Magyar dokumentáció
├── .gitignore
├── .gcloudignore
├── requirements.txt
├── config/                        # Adatpipeline-konfiguráció
├── app.py                         # Streamlit belépési pont
├── pages/                         # Streamlit-oldalak
├── dashboard/                     # Közös UI- és térképfunkciók
├── scripts/                       # ERA5 ETL, elemzés, validáció, térképek
├── sql/                           # BigQuery DDL, transzformációk és ML-nézetek
│   ├── export/
│   └── validation/
├── vertex_ai/
│   ├── training/                   # T+1 modelltréning
│   ├── training_t3/                # T+3 modelltréning
│   ├── training_t7/                # T+7 modelltréning
│   ├── evaluation/                 # Előrejelző modellek kiértékelése
│   ├── jobs/                       # Custom Job konfigurációk
│   ├── cmip6/                      # Ensemble és Ridge-kutatás
│   └── annual_forecast/            # Éves előrejelzési kísérlet
├── deploy/
│   ├── cloud_run_daily/           # Napi adatfeldolgozó konténer
│   └── cloud_run_streamlit/       # Webalkalmazás-konténer
├── tests/
├── docs/                          # Mintaterület és validációs dokumentáció
├── data/processed/                # Minták; nagy adatkészletek kizárva
└── reports/
    ├── data/
    ├── figures/
    ├── validation/
    └── geospatial/
```

Az ábra a fő komponenseket mutatja be, nem az összes kutatási szkriptet. A nagy méretű, reprodukálható adatok és a privát üzemeltetési konfigurációk nem feltétlenül szerepelnek a nyilvános repozitóriumban.

## Helyi telepítés és reprodukálhatóság

**Előfeltételek:** Python (a fejlesztés Python 3.12-vel történt), Git és a [`requirements.txt`](requirements.txt) által megadott függőségek. A felhőalapú funkciókhoz külön Google Cloud-projekt, megfelelő IAM-jogosultságok, engedélyezett API-k és az érintett adatokhoz való hozzáférés szükséges.

```bash
# Futtatás a repozitórium gyökérkönyvtárából.
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r deploy/cloud_run_streamlit/requirements.txt

# Streamlit indítása (felhőbeli jogosultságokat igényelhet).
streamlit run app.py
```

A helyi Google Cloud-hozzáféréshez megfelelően jogosított fiókkal **Application Default Credentials** szükséges (például `gcloud auth application-default login` használatával). A konfigurációt és az IAM-jogosultságokat futtatás előtt ellenőrizni kell. Hitelesítő adatot **tilos** a Git-repozitóriumba feltölteni. A speciális függőségek a `deploy/cloud_run_daily/requirements.txt`, `deploy/cloud_run_streamlit/requirements.txt` és a megfelelő `vertex_ai/` almappák követelményfájljaiban találhatók.

**Jellegzetes belépési pontok (futtatás előtt ellenőrizendő konfigurációval):**

| Feladat | Belépési pont |
| --- | --- |
| Historikus pipeline | `scripts/run_full_pipeline.sh` |
| Napi Cloud Run-vezérlés | `deploy/cloud_run_daily/scripts/run_cloud_daily_job.py` |
| ML-jellemzőképzés | `sql/create_ml_era5_features.sql` |
| Előrejelző nézetek | `sql/create_ml_era5_t1_training_view.sql`, `sql/create_ml_era5_t3_training_view.sql`, `sql/create_ml_era5_t7_training_view.sql` |
| Modellek tanítása | A horizontonkénti `vertex_ai/training*/train_t*.py` állományok |
| Modellek kiértékelése | A `vertex_ai/evaluation*/evaluate_t*.py` állományok |
| CMIP6 ensemble | `vertex_ai/cmip6/build_cmip6_ensemble.py` |
| Ridge historikus korrekció | `vertex_ai/cmip6/ridge_training/train_cmip6_ridge.py` |
| Webalkalmazás | `streamlit run app.py` |

Néhány szkript felhőbeli feladatot, adatletöltést vagy költséggel járó műveletet indít. **Futtatás előtt ellenőrizni kell a konfigurációt és az előfeltételeket**. A repozitórium kutatási implementáció, nem minden környezetben egyparancsos reprodukciós csomag.

A projekthez tartozik egy célzott teszt is a `tests/test_cmip6_overlay.py` útvonalon. További részletek: [`docs/study_area.md`](docs/study_area.md), [`docs/gee_cds_validation.md`](docs/gee_cds_validation.md) és [`reports/pipeline_run_summary.md`](reports/pipeline_run_summary.md).

## Adatok elérhetősége és biztonság

- A nyers ERA5-letöltések, a nagy történeti köztes állományok és egyes felhőben tárolt modellartefaktumok **nem részei** a Git-repozitóriumnak.
- Ahol rendelkezésre állnak, kiválasztott validációs eredmények és kutatási ábrák segítik az ellenőrizhetőséget.
- A felhőalapú munkafolyamatok reprodukálásához a megfelelő GCS-, BigQuery-, Earth Engine- és Vertex AI-erőforrások elérése szükséges; a GitHub-forráskód önmagában nem elegendő.
- `.env` fájlokat, szolgáltatásfiók-kulcsokat, API-tokeneket, privát kulcsokat és Streamlit-titkokat nem szabad commitolni. Privát repozitórium nyilvánossá tétele előtt a **teljes Git-előzményt** is ellenőrizni kell.
- A Google Cloud használata költségeket eredményezhet; a saját projekt, kvóták, jogosultságok és számlázás ellenőrzése szükséges.

## Megvalósított állapot és korlátok

A rendszerben **megvalósult** a historikus adatpipeline, a napi inkrementális feldolgozás, a klimatológiai elemzés, a felhőbeli modelltréning és kiértékelés, a CMIP6-projekciók és a Cloud Runon közzétett dashboard. Ugyanakkor:

- Az ERA5 0,25°-os felbontása nem írja le az alpesi völgyek és hegyoldalak teljes mikroklimatikus részletességét; a helyi állomási eltérések jelentősek lehetnek.
- Az ERA5-adatkinyerési útvonalak egyezősége nem azonos a független mérőállomási validációval.
- A historikus időszak és a 2026 novemberében indított inkrementális feldolgozás közötti lefedettségi rés ellenőrzött visszatöltése további feladat.
- A T+1/T+3/T+7 modellek automatikus napi inferenciája és közvetlen webes kiszolgálása még nem működik.
- A CMIP6 eredményei **forgatókönyvfüggő éghajlati projekciók**, nem napi időjárásra vonatkozó determinisztikus előrejelzések.
- A modellek hibamutatói feladatspecifikusak, különböző célváltozók és horizontok között nem csereszabatosak.

## Egyetemi háttér

A repozitórium a **Pannon Egyetem Műszaki Informatikai Karán, gazdaságinformatikus BSc-szakon 2026-ban készült szakdolgozat** fejlesztési anyagait tartalmazza. **Témavezető: Dr. Guzsvinecz Tibor.** A teljes módszertant, szakirodalmi hivatkozásokat, validációt és a bizonytalanságok értékelését a szakdolgozat dokumentálja. A rendszer oktatási és kutatási célú prototípus, **nem hivatalos meteorológiai riasztószolgáltatás**.

**Dokumentációs állapot:** 2026. december 1.  
**Nyelvek:** [English](README.md) · [Magyar](README_HU.md)
