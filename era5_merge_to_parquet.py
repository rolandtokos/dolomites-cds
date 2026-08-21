import pandas as pd
import xarray as xr

INSTANT = "data/raw/data_stream-oper_stepType-instant.nc"
ACCUM   = "data/raw/data_stream-oper_stepType-accum.nc"
OUT_PQ  = "data/processed/era5_passogiau_20250708_20250711.parquet"

def main():
    # 1) beolvasás + merge
    ds_i = xr.open_dataset(INSTANT, engine="netcdf4")
    ds_a = xr.open_dataset(ACCUM, engine="netcdf4")
    ds = xr.merge([ds_i, ds_a], compat="override")

    # 2) DataFrame (valid_time, lat, lon -> rows)
    df = ds.to_dataframe().reset_index()

    # 3) számolt mezők / egységek
    df["wind_speed_10m"] = (df["u10"] ** 2 + df["v10"] ** 2) ** 0.5
    df["t2m_c"] = df["t2m"] - 273.15        # K -> °C
    df["tp_mm"] = df["tp"] * 1000.0         # m -> mm

    # 4) idő oszlop rendbetétele
    df["valid_time"] = pd.to_datetime(df["valid_time"], utc=True)

    # 5) csak a lényeg
    keep = [
        "valid_time", "latitude", "longitude",
        "t2m_c", "sp", "u10", "v10", "wind_speed_10m",
        "tp_mm",
    ]
    df = df[keep].sort_values(["valid_time", "latitude", "longitude"])

    # 6) Parquet mentés
    import os
    os.makedirs("data/processed", exist_ok=True)
    df.to_parquet(OUT_PQ, index=False)

    print("Saved:", OUT_PQ)
    print(df.head(10))

if __name__ == "__main__":
    main()
