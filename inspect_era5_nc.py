import sys  # allows us to read command-line arguments
import xarray as xr  # library for working with NetCDF and multidimensional datasets

# Check that a file path was provided as a command-line argument
if len(sys.argv) < 2:
    print("Usage: python inspect_era5_nc.py <file.nc>")  # show the correct usage
    sys.exit(1)  # stop the script if no file was provided

file_path = sys.argv[1]  # get the NetCDF file path from the command-line argument

print("\n================")  # print a separator for readability
print("FILE:", file_path)  # print the file that will be inspected

# Open the NetCDF file using xarray with the netCDF4 engine
ds = xr.open_dataset(file_path, engine="netcdf4")

print(ds)  # print the full dataset structure

# Print the dimensions of the dataset
# ds.sizes is used instead of ds.dims to avoid the xarray FutureWarning
print("\nDimensions:", dict(ds.sizes))

# Print all data variables stored in the dataset
print("\nVariables:", list(ds.data_vars))

# Print all coordinate variables stored in the dataset
print("\nCoordinates:", list(ds.coords))

# ERA5 datasets often use "valid_time" as the time coordinate
if "valid_time" in ds.coords:
    t = ds["valid_time"].values  # extract the valid_time coordinate values

    print("\nvalid_time sample:", t[:3])  # print the first three timestamps
    print("valid_time total:", len(t))  # print the total number of time steps

# Some NetCDF datasets use "time" instead of "valid_time"
elif "time" in ds.coords:
    t = ds["time"].values  # extract the time coordinate values

    print("\ntime sample:", t[:3])  # print the first three timestamps
    print("time total:", len(t))  # print the total number of time steps