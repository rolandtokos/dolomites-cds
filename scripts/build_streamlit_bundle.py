"""A Dolomites Weather Cloud Run webes forráscsomagjának összeállítása."""

import ast
import shutil
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "app.py",
    "requirements.txt",
    ".streamlit/config.toml",
    (
        "reports/geospatial/stations/validation_12/"
        "validated_station_metadata_12.csv"
    ),
]

SOURCE_DIRECTORIES = [
    "pages",
    "dashboard",
]


def copy_file(relative_path: Path, destination: Path) -> None:
    source = PROJECT_ROOT / relative_path

    if not source.is_file():
        raise FileNotFoundError(
            f"Hiányzó forrásfájl: {source}"
        )

    target = destination / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)

    shutil.copy2(source, target)


def main() -> None:
    print("=" * 60)
    print("DOLOMITES WEATHER - CLOUD RUN WEB BUNDLE")
    print("=" * 60)

    bundle = Path(
        tempfile.mkdtemp(
            prefix="dolomites-weather-web-"
        )
    )

    # Alapvető webalkalmazás-fájlok.
    for filename in REQUIRED_FILES:
        copy_file(Path(filename), bundle)

    # A webalkalmazás saját függőségei.
    # Az adatpipeline és a Vertex AI könyvtárai
    # nem szükségesek a Cloud Run webes konténerben.
    web_requirements = (
        PROJECT_ROOT
        / "deploy/cloud_run_streamlit/requirements.txt"
    )

    requirements = web_requirements.read_text(
        encoding="utf-8"
    ).rstrip()

    requirements += (
        "\npydeck"
        "\ngoogle-auth"
        "\nbranca"
        "\n"
    )

    (bundle / "requirements.txt").write_text(
        requirements,
        encoding="utf-8",
    )

    # Csak Python-forrásfájlokat másolunk.
    for directory in SOURCE_DIRECTORIES:
        source_dir = PROJECT_ROOT / directory

        if not source_dir.is_dir():
            raise FileNotFoundError(source_dir)

        for source in sorted(source_dir.glob("*.py")):
            relative = source.relative_to(PROJECT_ROOT)
            copy_file(relative, bundle)

    # Python szintaxisellenőrzés melléktermékek nélkül.
    python_files = sorted(bundle.rglob("*.py"))

    for path in python_files:
        ast.parse(
            path.read_text(encoding="utf-8"),
            filename=str(path),
        )

    # Csak a szükséges fájlokat küldjük.
    (bundle / ".gcloudignore").write_text(
        "__pycache__/\n"
        "**/__pycache__/\n"
        "*.pyc\n"
        "**/*.pyc\n"
        "*.bak\n"
        "**/*.bak\n",
        encoding="utf-8",
    )

    files = [
        p for p in bundle.rglob("*")
        if p.is_file()
    ]

    total_bytes = sum(
        p.stat().st_size for p in files
    )

    print()
    print("Csomag:", bundle)
    print("Fájlok:", len(files))
    print("Python-fájlok:", len(python_files))
    print(
        "Forráscsomag mérete:",
        f"{total_bytes / (1024 * 1024):.2f} MB",
    )

    print()
    print("Fájlok:")

    for path in sorted(files):
        print(
            " -",
            path.relative_to(bundle),
        )

    # A következő telepítési lépéshez megőrizzük
    # a létrehozott könyvtár helyét.
    Path("/tmp/dolomites_web_bundle_path").write_text(
        str(bundle) + "\n",
        encoding="utf-8",
    )

    print()
    print("CLOUD RUN WEB BUNDLE: PASS")


if __name__ == "__main__":
    main()