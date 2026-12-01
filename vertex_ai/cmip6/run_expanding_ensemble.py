# ============================================================
# DOLOMITES WEATHER
# Dinamikusan bovitheto CMIP6 ensemble
#
# A korabban validalt build_cmip6_ensemble.py
# fuggvenyeit hasznalja ujra.
#
# Kizarolag a mar letoltott modelladatokat dolgozza fel.
# Nem indit uj Earth Engine-exportot.
#
# Az eredmenyeket modellszam szerint kulon konyvtarba
# menti, igy a korabbi eredmenyek megmaradnak.
# ============================================================

from pathlib import Path

import build_cmip6_ensemble as ensemble


BASE_DIR = Path(__file__).resolve().parent

# A 10 tervezett klimamodell pontos megfeleltetese.
MODEL_FILES = {
    "ACCESS-CM2": "access_cm2.csv",
    "MIROC6": "miroc6.csv",
    "MPI-ESM1-2-LR": "mpi_esm1_2_lr.csv",
    "MRI-ESM2-0": "mri_esm2_0.csv",
    "ACCESS-ESM1-5": "access_esm1_5.csv",
    "BCC-CSM2-MR": "bcc_csm2_mr.csv",
    "CESM2": "cesm2.csv",
    "CESM2-WACCM": "cesm2_waccm.csv",
    "CMCC-CM2-SR5": "cmcc_cm2_sr5.csv",
    "CMCC-ESM2": "cmcc_esm2.csv",
}


def main():

    print("=" * 65)
    print("DOLOMITES WEATHER - EXPANDING CMIP6 ENSEMBLE")
    print("=" * 65)

    # Csak a tenylegesen letoltott modelleket vesszuk be.
    available = {
        model: filename
        for model, filename in MODEL_FILES.items()
        if (ensemble.RAW_DIR / filename).is_file()
    }

    model_count = len(available)

    if model_count < 4:
        raise RuntimeError(
            "Legalabb negy klimamodell szukseges."
        )

    print("Elerheto klimamodellek:", model_count)
    print()

    for model in available:
        print("  +", model)

    missing = set(MODEL_FILES) - set(available)

    if missing:
        print()
        print("Meg nem elerheto modellek:")

        for model in sorted(missing):
            print("  -", model)

    # A teljes modellregiszter atadasa a mar
    # mukodo validacios es feldolgozo programnak.
    ensemble.MODEL_FILES = MODEL_FILES

    # Kulon konyvtar minden modellszamhoz.
    # Peldaul:
    #   ensemble_results_06_models
    #   ensemble_results_10_models
    ensemble.OUTPUT_DIR = (
        BASE_DIR
        / f"ensemble_results_{model_count:02d}_models"
    )

    print()
    print("Eredmenykonyvtar:", ensemble.OUTPUT_DIR)
    print()

    # A korabban ellenorzott feldolgozas:
    # - CSV-validacio
    # - bilinearis mintavetelezes
    # - ERA5-referenciaillesztes
    # - modellkozi ensemble
    # - regionalis osszesites
    ensemble.main()


if __name__ == "__main__":
    main()