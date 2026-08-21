import cdsapi

client  = cdsapi.Client() # create a client instance to interact with the CDS API

dataset = 'reanalysis-era5-single-levels' # specify the dataset to retrieve

request = {
    'product_type' : 'reanalysis', # specify the product type
    'variable' : [
        '2m_temperature', # specify the variable to retrieve
        'total_precipitation', 
        'surface_pressure', 
        '10m_u_component_of_wind',
        '10m_v_component_of_wind',
    ],
    'date' : '2025-07-08/2025-07-11', # specify the date range to retrieve
    'time' : [f"{h:02d}:00" for h in range(24)], # specify the time to retrieve (every hour)
    'area': [47.0, 11.5, 46.0, 12.7], # specify the area to retrieve (North, West, South, East)
    'data_format' : 'netcdf', # specify the data format to retrieve
}

client.retrieve(dataset, request, 'era5_passogiau.nc') # retrieve the data and save it to a file