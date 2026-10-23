from pathlib import Path
import pandas as pd
import re


INPUT_DIR = Path("reports/validation/historical_yearly")
OUTPUT_FILE = Path("reports/validation/historical_validation_summary.csv")


def extract_year(path: Path) -> int:
    match = re.search(r"(\d{4})", path.name)

    if not match:
        raise ValueError(f"Nem található év a fájlnévben: {path.name}")

    return int(match.group(1))


def main():
    summary_files = sorted(
        INPUT_DIR.glob("fresh_cds_vs_gee_*_summary.csv")
    )

    if not summary_files:
        raise FileNotFoundError(
            f"Nem találhatók summary fájlok itt: {INPUT_DIR}"
        )

    frames = []

    for file in summary_files:
        year = extract_year(file)

        df = pd.read_csv(file)
        df.insert(0, "year", year)

        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(OUTPUT_FILE, index=False)

    print(f"Elkészült: {OUTPUT_FILE}")
    print(f"Sorok száma: {len(combined)}")
    print()
    print(combined.to_string(index=False))


if __name__ == "__main__":
    main()