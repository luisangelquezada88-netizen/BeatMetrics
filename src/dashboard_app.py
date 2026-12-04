"""BeatMetrics dashboard entrypoint.

Run locally:
    python -m streamlit run src/dashboard_app.py
"""

from __future__ import annotations

import sys
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src.dashboard import theme  # noqa: E402
from src.dashboard.components import footer, hero, sidebar_filters  # noqa: E402
from src.dashboard.data import load_tracks  # noqa: E402
from src.dashboard.pages import catalog, data_page, panorama  # noqa: E402

ASSETS = ROOT / "assets"
FAVICON = ASSETS / "favicon.svg"

st.set_page_config(
    page_title="BeatMetrics",
    page_icon=str(FAVICON) if FAVICON.exists() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(theme.CSS, unsafe_allow_html=True)

hero()

try:
    tracks = load_tracks()
except Exception as error:  # pragma: no cover - depends on external Mongo
    st.error(
        "No se pudo leer la base de datos. Revisa MONGO_URI/MONGO_DB_NAME "
        "y la conectividad del cluster. No se muestran detalles sensibles."
    )
    st.caption(
        f"Tipo de error: {type(error).__name__}. "
        "La conexión tiene un timeout de 6 s; no debería quedar cargando indefinidamente."
    )
    if st.button("Reintentar conexión", type="primary"):
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()
    st.stop()

if not tracks:
    st.warning("No hay documentos en analysis_tracks.")
    st.stop()

pages = [
    st.Page(
        partial(panorama, tracks),
        title="Panorama",
        icon=":material/dashboard:",
        url_path="panorama",
        default=True,
    ),
    st.Page(
        partial(catalog, tracks),
        title="Catálogo",
        icon=":material/hub:",
        url_path="catalogo",
    ),
    st.Page(
        partial(data_page, tracks),
        title="Datos y método",
        icon=":material/database:",
        url_path="datos",
    ),
]

pg = st.navigation(pages, position="sidebar")
st.session_state["bm_filters"] = sidebar_filters(tracks)
pg.run()
footer()
