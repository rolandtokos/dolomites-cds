import xarray as xr

FILES = [
    "data/raw/data_stream-oper_stepType-instant.nc",
    "data/raw/data_stream-oper_stepType-accum.nc",
]

for f in FILES:
    print(f"\n================")
    print("FILE:", f)
    ds = xr.open_dataset(f, engine="netcdf4") # open the NetCDF file using xarray
    print(ds) # print the dataset to inspect its contents

    print("\nDimsensions:", dict(ds.dims)) # print the dimensions of the dataset
    print("\nVariables:", list(ds.data_vars)) # print the variables in the dataset
    print("\nCoordinates:", list(ds.coords)) # print the coordinates in the dataset

    if "time" in ds.coords:
        t = ds ["time"].values # extract the time coordinate values
        print("time sample:", t[:3], ".... total:", len(t)) # print a sample of the time values and the total number of time steps