"""Dolomitok – Éghajlati Obszervatórium.

Központi, magyar nyelvű Streamlit-navigáció.
"""

import streamlit as st

from dashboard.alpine_theme import apply_alpine_theme


st.set_page_config(
    page_title="Dolomitok – Éghajlati Obszervatórium",
    page_icon="🏔️",
    layout="wide",
    initial_sidebar_state="expanded",
)


pages = [
    st.Page(
        "pages/0_Attekintes.py",
        title="Áttekintés",
        icon="🏠",
        default=True,
    ),
    st.Page(
        "pages/1_ERA5_terkep.py",
        title="Történeti éghajlati térkép",
        icon="🗺️",
        url_path="ERA5_terkep",
    ),
    st.Page(
        "pages/2_GEE_muholdas_terkep.py",
        title="Műholdas és klímatérkép",
        icon="🛰️",
        url_path="GEE_muholdas_terkep",
    ),
    st.Page(
        "pages/08_CMIP6_Klimaprojekciok.py",
        title="Jövőbeli klímaprojekciók",
        icon="🌍",
        url_path="CMIP6_Klimaprojekciok",
    ),
]

navigation = st.navigation(
    {"Obszervatórium": pages},
    position="sidebar",
)

# A közös alpesi dizájn minden oldalra érvényes.
apply_alpine_theme()

navigation.run()
