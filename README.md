# Dolomites Weather

**Cloud-native meteorological data engineering, climate analytics, and machine learning for the Italian Dolomites and surrounding Alpine regions.**

[Magyar dokumentáció / Hungarian documentation](README_HU.md)

### 🌐 Live Application

**[Launch the Dolomites Weather Dashboard](https://dolomites-weather-web-uyisethwba-ew.a.run.app)**

Explore historical ERA5 meteorological data, interactive maps, climate trends, drought indicators, and CMIP6 climate projections.

> **BSc thesis project · University of Pannonia, Faculty of Information Technology · 2026**  
> **Author:** Tokos Roland  
> **Thesis:** *Development of a Scalable Cloud-Based Data Pipeline and Machine Learning-Based Weather Forecasting System*  
> **Project status:** Implemented and evaluated research prototype; see [Current scope and limitations](#current-scope-and-limitations).

## Overview

Dolomites Weather is an end-to-end Google Cloud-based platform for collecting, transforming, validating, analysing, and visualising meteorological data. It combines a historical ERA5 data warehouse, scheduled daily ingestion, climatological statistics, independently evaluated short-term temperature models, and scenario-based CMIP6 climate projections.

The project is both a BSc thesis deliverable and a technical portfolio project focused on **data engineering, cloud architecture, geospatial analytics, and applied machine learning**.

**Implemented capabilities**

- Historical **ERA5 Single Levels**, 1976–2025, processed for **50 grid points** using a Bronze–Silver–Gold architecture.
- Google Cloud Storage and BigQuery data layers, with Python and SQL transformations and validation.
- An operational **Google Earth Engine → Cloud Run Job → Cloud Storage → BigQuery** daily incremental workflow, scheduled with Cloud Scheduler.
- Cross-workflow ERA5 consistency checks and comparisons with **12 reference weather stations** in four Alpine regions.
- Long-term temperature, precipitation, heat-extreme, heatwave, SPI, and SPEI analyses.
- **Vertex AI** training and independent evaluation of **T+1, T+3, and T+7** temperature regression models.
- **10-model CMIP6 ensemble** for **2027–2031** under SSP2-4.5 and SSP5-8.5, plus a separate historical Ridge-regression correction experiment.
- A multi-page **Streamlit** dashboard deployed to **Cloud Run**, using BigQuery and Earth Engine.

## Study area and datasets

| Property | Value |
| --- | --- |
| Geographic scope | Italian Dolomites and neighbouring Alpine regions |
| Latitude | 45.75° N–46.75° N |
| Longitude | 10.75° E–13.00° E |
| ERA5 grid | 0.25°; 50 selected points |
| Historical period | 1976-01-01 to 2025-12-31 |
| Historical daily grid-point records | **913,150** |
| Historical meteorological source | ECMWF / Copernicus Climate Change Service, ERA5 Single Levels |
| Climate projection source | NASA NEX-GDDP-CMIP6 |
| Projection period | 2027–2031 |

The rectangular study area is a **reproducible sampling region**, not the exact geological boundary of the Dolomites. ERA5 is a **reanalysis**, not a direct observation at every grid location.

Main ERA5 variables: 2-m air temperature (`t2m`), total precipitation (`tp`), surface pressure (`sp`), and 10-m wind components (`u10`, `v10`). Processing includes Kelvin-to-Celsius and precipitation unit conversion, hourly-to-daily aggregation, and derived wind speed.

## System architecture

```mermaid
flowchart TD
    CDS[Copernicus CDS / historical ERA5] --> Bronze[GCS Bronze / source data]
    GEE[Google Earth Engine / daily ERA5] --> Daily[Cloud Run Job / daily ingestion]
    Scheduler[Cloud Scheduler] --> Daily
    Daily --> Bronze
    Bronze --> Silver[Python transformations / Silver]
    Silver --> Gold[BigQuery Gold tables]
    Gold --> Climate[Climatology and station validation]
    Gold --> Features[BigQuery feature engineering]
    Features --> Vertex[Vertex AI training and evaluation]
    CMIP[NASA NEX-GDDP-CMIP6] --> Projections[CMIP6 ensemble and historical correction]
    Projections --> Gold
    Gold --> App[Streamlit on Cloud Run]
    GEE --> App
    Climate --> Reports[Reports, figures and metrics]
    Vertex --> Reports
```

Cloud components are separated by responsibility: Cloud Storage preserves source/intermediate artefacts; BigQuery supports analytical access; Vertex AI performs model jobs; Cloud Run runs batch processing and the web application. Cloud Logging and Monitoring support operational visibility.

### Historical ERA5 pipeline

1. Retrieve historical ERA5 data from the Copernicus Climate Data Store.
2. Preserve raw inputs in the **Bronze** layer.
3. Standardise units, timestamps and fields in the **Silver** layer.
4. Produce daily grid-point, monthly, annual, and spatial **Gold** datasets.
5. Run completeness, uniqueness, aggregation, and independent source-workflow checks.
6. Publish analytical tables and research outputs.

For the 2025 technical baseline, the hourly Silver layer contains **438,000 records** (365 × 24 × 50), and its daily Gold grid contains **18,250 records** (365 × 50).

### Daily incremental workflow

The production-oriented batch workflow uses **Cloud Scheduler, a Docker-based Cloud Run Job, Earth Engine, GCS and BigQuery**. The thesis documents a daily **08:00 Europe/Budapest** schedule. Before loading a new UTC day, processing checks for **24 complete hourly observations at each of the 50 points**, then writes Bronze CSV, Silver Parquet and BigQuery Gold outputs. Duplicate or already-identical daily loads are handled idempotently.

**Scope note:** the daily workflow started in November 2026. Its existence does **not** imply that every missing day between the end of the historical 2025 dataset and the start of the incremental period has been backfilled.

Relevant source: [`deploy/cloud_run_daily/`](deploy/cloud_run_daily/) and [`scripts/run_cloud_daily_job.py`](scripts/run_cloud_daily_job.py).

## Data quality and climatological findings

The historical dataset was checked for date/grid completeness and duplicate date–grid pairs. The 2025 Earth Engine versus separately retrieved CDS ERA5 comparison reported a daily mean-temperature **MAE of 0.00255 °C**. This measures **consistency between two ERA5 retrieval/processing paths**, not agreement with ground-truth station measurements.

Independent observational comparisons included **12 stations** across **Trentino, South Tyrol, Friuli–Venezia Giulia and East Tyrol**. Mountain elevation and differing observation methodologies contribute to local discrepancies.

Selected findings for **1976–2025**:

| Indicator | Result | Interpretation |
| --- | ---: | --- |
| Mean annual temperature trend | **+0.651 °C/decade** | Statistically significant in the study |
| Extremely hot days | **+7.02 days/decade** | Statistically significant increase |
| Annual precipitation trend estimate | +26.75 mm/decade | **Not** statistically significant |
| SPI/SPEI drought indicators | No consistent significant linear trend | No general claim of increasing drought is supported |
| Detrended summer temperature–precipitation correlation | **r = −0.619** | Association, **not causation** |

See [`reports/validation/`](reports/validation/), [`reports/figures/`](reports/figures/), [`reports/data/`](reports/data/) and the research scripts under [`scripts/`](scripts/).

## Short-term forecasting on Vertex AI

Temperature prediction was framed as three separate supervised regression tasks: **next day (T+1)**, **three days ahead (T+3)** and **seven days ahead (T+7)**. The BigQuery feature table uses a `grid_id` identifier, date-based partitioning, and grid-based clustering, with lagged and rolling historical features. Split boundaries and feature computation were designed to respect time order.

### Time-based dataset split

| Split | Date range | Records |
| --- | --- | ---: |
| Training | 1976-01-30 to 2015-12-24 | 728,700 |
| Validation | 2016-01-01 to 2020-12-24 | 91,000 |
| Independent test | 2021-01-01 to 2025-12-24 | 90,950 |
| **Total** | | **910,650** |

Models were **successfully trained in Google Vertex AI Custom Jobs**. The documented short-term comparisons use **HistGradientBoosting regression**, evaluated against a persistence baseline on the **same 90,950 test samples per horizon**.

### Independent test results

| Horizon | Persistence MAE (°C) | ML MAE (°C) | MAE improvement | ML RMSE (°C) | ML R² |
| --- | ---: | ---: | ---: | ---: | ---: |
| **T+1** | 1.2728 | **1.1277** | **11.40%** | 1.4884 | 0.9691 |
| **T+3** | 2.3328 | **1.9836** | **14.97%** | 2.5495 | 0.9093 |
| **T+7** | 2.9112 | **2.3529** | **19.18%** | 2.9818 | 0.8759 |

**Interpretation:** these are out-of-time results for the selected ERA5 grid and target variable. They do not establish superiority over numerical weather prediction services or all possible forecasting baselines.

Relevant directories: [`sql/`](sql/) for ML views and exports, [`vertex_ai/training/`](vertex_ai/training/), [`vertex_ai/training_t3/`](vertex_ai/training_t3/), [`vertex_ai/training_t7/`](vertex_ai/training_t7/), [`vertex_ai/evaluation/`](vertex_ai/evaluation/), and [`vertex_ai/jobs/`](vertex_ai/jobs/).

**Not implemented as an operational service:** automatic daily model inference and direct serving of these short-term forecasts through Streamlit.

## CMIP6 climate projections and Ridge experiment

The climate-projection pipeline uses **10 NASA NEX-GDDP-CMIP6 models**, **50 grid points**, and two emissions scenarios: **SSP2-4.5** and **SSP5-8.5**. Annual ensemble temperatures for **2027–2031** were aligned to an **ERA5 1995–2014 historical reference** and aggregated into a BigQuery Gold output.

| 2027–2031 ensemble summary | Mean temperature |
| --- | ---: |
| SSP2-4.5 | **8.138 °C** |
| SSP5-8.5 | **8.333 °C** |
| Difference between five-year scenario means | **+0.195 °C** |

This **0.195 °C** is a **between-scenario difference in the estimated five-year averages**; it is **not** a 2027-to-2031 warming rate or a change from the historical reference.

A separate historical climatological temperature-correction experiment compared:

| Historical correction method | MAE (°C) |
| --- | ---: |
| Uncorrected CMIP6 historical values | 1.5512 |
| Ridge regression | 0.7563 |
| Model/grid-point reference-offset correction | **0.4566** |

The simpler offset baseline outperformed Ridge in this particular historical correction task. **These errors are not directly comparable to the T+1/T+3/T+7 forecast MAEs.**

Relevant sources: [`vertex_ai/cmip6/`](vertex_ai/cmip6/) and [`vertex_ai/annual_forecast/`](vertex_ai/annual_forecast/). The ten-model outputs are retained under `vertex_ai/cmip6/ensemble_results_10_models/`.

## Interactive Streamlit dashboard

The Hungarian-language dashboard is a working multi-page application, deployed as a separate **Cloud Run service**. It uses precomputed **BigQuery Gold** data and Google Earth Engine imagery/layers.

| Page | Purpose |
| --- | --- |
| Overview (`pages/0_Attekintes.py`) | Project overview and core indicators |
| Historical ERA5 map (`pages/1_ERA5_terkep.py`) | Historical meteorology, time-series and spatial comparisons |
| Satellite and climate map (`pages/2_GEE_muholdas_terkep.py`) | Earth Engine imagery, terrain and geographic layers |
| Climate projections (`pages/08_CMIP6_Klimaprojekciok.py`) | CMIP6 scenarios for 2027–2031 |

Supporting shared modules are in [`dashboard/`](dashboard/). The Cloud Run deployment bundle is in [`deploy/cloud_run_streamlit/`](deploy/cloud_run_streamlit/). Depending on permissions and credentials, some datasets and Earth Engine layers may not be accessible in an unauthenticated local environment.

## Selected research figures

The repository includes reproducible scientific figures and geospatial validation artefacts. A few examples:

![Annual ERA5 temperature trend, 1976–2025](reports/figures/era5_temperature_1976_2025_trend.png)

*Long-term annual temperature trend across the selected ERA5 study area.*

![Twelve validated meteorological reference stations](reports/geospatial/stations/validation_12/validated_station_map_12.png)

*Locations used for the regional station-validation analysis.*

More figures and datasets are available under [`reports/`](reports/figures/).

## Repository structure

```text
dolomites-cds/
├── README.md                      # English documentation
├── README_HU.md                   # Hungarian documentation
├── .gitignore
├── .gcloudignore
├── requirements.txt
├── config/                        # Pipeline configuration
├── app.py                         # Streamlit entry point
├── pages/                         # Streamlit pages
├── dashboard/                     # Shared UI and map logic
├── scripts/                       # ERA5 ETL, analysis, validation, maps
├── sql/                           # BigQuery DDL, transformations, ML views
│   ├── export/
│   └── validation/
├── vertex_ai/
│   ├── training/                   # T+1 training
│   ├── training_t3/                # T+3 training
│   ├── training_t7/                # T+7 training
│   ├── evaluation/                 # Forecast evaluations
│   ├── jobs/                       # Custom Job configurations
│   ├── cmip6/                      # Ensemble and Ridge research
│   └── annual_forecast/            # Annual forecast experiment
├── deploy/
│   ├── cloud_run_daily/           # Incremental batch container
│   └── cloud_run_streamlit/       # Web service container
├── tests/
├── docs/                          # Study-area and validation notes
├── data/processed/                # Selected samples; bulk data excluded
└── reports/
    ├── data/
    ├── figures/
    ├── validation/
    └── geospatial/
```

This tree highlights major components rather than every research script. The published repository may exclude large, reproducible datasets and private operational settings.

## Local setup and reproducibility

**Requirements:** Python (the project was developed with Python 3.12), Git, and suitable packages from [`requirements.txt`](requirements.txt). Cloud-backed operations additionally require a configured Google Cloud project, appropriate IAM permissions, enabled APIs, and access to the relevant datasets.

```bash
# Run inside the repository root.
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r deploy/cloud_run_streamlit/requirements.txt

# Start the web interface (cloud access may be required).
streamlit run app.py
```

For local Google Cloud access, configure **Application Default Credentials** with an authorised account (for example via `gcloud auth application-default login`), then verify the project's configuration and permissions. Do **not** commit credentials. Additional container-specific dependencies are specified in `deploy/cloud_run_daily/requirements.txt`, `deploy/cloud_run_streamlit/requirements.txt`, and the corresponding Vertex AI subdirectories.

**Suggested entry points (inspect their configuration before running):**

| Task | Entry point |
| --- | --- |
| Historical pipeline | `scripts/run_full_pipeline.sh` |
| Scheduled daily orchestration | `deploy/cloud_run_daily/scripts/run_cloud_daily_job.py` |
| Create ML features | `sql/create_ml_era5_features.sql` |
| Create forecast views | `sql/create_ml_era5_t{1,3,7}_training_view.sql` (three separate files) |
| Train forecast models | `vertex_ai/training*/train_t*.py` (horizon-specific directories) |
| Evaluate models | `vertex_ai/evaluation*/evaluate_t*.py` |
| Build CMIP6 ensemble | `vertex_ai/cmip6/build_cmip6_ensemble.py` |
| Run Ridge historical experiment | `vertex_ai/cmip6/ridge_training/train_cmip6_ridge.py` |
| Run dashboard | `streamlit run app.py` |

Some scripts trigger cloud jobs, downloads, or nontrivial costs. **Review the configuration and prerequisites before execution**; this repository is a research implementation, not a fully automated one-command reproduction environment.

The repository also includes a targeted test under `tests/test_cmip6_overlay.py`; it can be run with an appropriately configured Python test environment. See [`docs/study_area.md`](docs/study_area.md), [`docs/gee_cds_validation.md`](docs/gee_cds_validation.md), and [`reports/pipeline_run_summary.md`](reports/pipeline_run_summary.md) for supporting documentation.

## Data availability and security

- Raw ERA5 downloads, large historical intermediate files, and some cloud-stored model artefacts are **not included** in Git to avoid oversized repositories and to respect operational access boundaries.
- Small, selected validation outputs and research figures are included as supporting evidence where available.
- Reproducing cloud workflows requires access to the appropriate GCS buckets, BigQuery datasets, Earth Engine resources, and Vertex AI configuration; repository access alone is insufficient.
- Never commit `.env` files, service-account JSON keys, API tokens, private keys, or Streamlit secrets. Inspect both the working tree **and Git history** before changing a private repository to public.
- Cloud resources may generate charges. Use your own project and review permissions, quota, and billing settings.

## Current scope and limitations

This research prototype **has implemented** the historical pipeline, daily incremental workflow, climatological analysis, model training/evaluation, scenario-based projections, and a deployed dashboard. However:

- ERA5's 0.25° grid cannot resolve all Alpine valley- and slope-scale conditions; station comparisons show potentially substantial local errors.
- An ERA5-versus-ERA5 processing comparison does not constitute independent observational validation.
- The 2026 historical-to-incremental gap still needs controlled backfilling.
- The trained T+1/T+3/T+7 models are not yet operated as an automatically refreshed online forecasting service.
- CMIP6 scenarios are **conditional climate projections**, not deterministic daily weather forecasts.
- The forecast and correction metrics are task-specific and should not be compared across unrelated targets and horizons.

## Academic context

This repository accompanies a **2026 Business Informatics BSc thesis** at the **University of Pannonia** (supervisor: **Dr. Guzsvinecz Tibor**). The thesis contains the complete methodology, scientific references, validation discussions, and interpretation of uncertainties. The project is intended for educational and research use; it is **not an operational public weather-warning service**.

**Documentation snapshot:** 2026-12-01.  
**Language:** [English](README.md) · [Magyar](README_HU.md)
