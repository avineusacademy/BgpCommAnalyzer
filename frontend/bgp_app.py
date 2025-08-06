import streamlit as st
import requests

API_URL = "http://backend:8000"  # Update this if backend runs on another host

st.set_page_config(page_title="BGP Community Analyzer")

st.title("BGP Community Analyzer")
st.markdown("🧠 Analyze BGP prefixes and decode known community values using a custom community DB.")

# Track DB update to trigger tag refresh
if "db_updated" not in st.session_state:
    st.session_state["db_updated"] = False

# -----------------------------
# Sidebar: Upload Community DB
# -----------------------------
st.sidebar.header("📤 Upload Community DB CSV")
uploaded_file = st.sidebar.file_uploader("Upload `community_db.csv`", type=["csv"])

if uploaded_file:
    if st.sidebar.button("Upload DB"):
        try:
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "text/csv")}
            response = requests.post(f"{API_URL}/upload_db_csv", files=files)
            if response.status_code == 200:
                msg = response.json().get("message", "")
                st.sidebar.success(f"✅ {msg}")
                st.session_state["db_updated"] = True  # Trigger tag refresh
            else:
                st.sidebar.error(f"❌ Upload failed: {response.text}")
        except Exception as e:
            st.sidebar.error(f"❌ Upload error: {e}")

# -----------------------------
# Community Tag Filters
# -----------------------------
@st.cache_data(ttl=300)
def get_community_tags():
    resp = requests.get(f"{API_URL}/get_community_tags")
    if resp.status_code == 200:
        return resp.json().get("tags", [])
    return []

# If DB was updated, refresh tags
if st.session_state["db_updated"]:
    get_community_tags.clear()  # Clear cache
    st.session_state["community_tags"] = get_community_tags()
    st.session_state["db_updated"] = False
elif "community_tags" not in st.session_state:
    st.session_state["community_tags"] = get_community_tags()

tags = st.sidebar.multiselect("🔎 Filter by community tags", st.session_state["community_tags"])

# -----------------------------
# Route Input
# -----------------------------
st.header("📥 Input BGP Routes")
st.markdown("Format: `prefix community1 community2 ...` (space-separated)\n\nExample:")
st.code("192.0.2.0/24 12345:666 3356:100")

# Sample test input
sample_routes = """192.0.2.0/24 12345:666 3356:100
203.0.113.0/24 3356:* 64512:999
198.51.100.0/24 6939:1337
"""

if st.button("📋 Load Sample Routes"):
    st.session_state["routes_input_box"] = sample_routes

route_input = st.text_area(
    "Enter BGP routes (one per line):",
    value=st.session_state.get("routes_input_box", ""),
    height=200,
    key="routes_input_box"
)

# -----------------------------
# Analyze Button
# -----------------------------
if st.button("🔍 Analyze"):
    if not route_input.strip():
        st.warning("Please enter at least one BGP route.")
    else:
        lines = [line.strip() for line in route_input.strip().splitlines() if line.strip()]
        payload = {
            "routes": lines,
            "filter_tags": tags
        }

        try:
            response = requests.post(f"{API_URL}/analyze_routes", json=payload)
            if response.status_code == 200:
                results = response.json().get("results", [])
                if not results:
                    st.info("No routes matched the selected community tags.")
                else:
                    st.success(f"Analyzed {len(results)} route(s):")
                    for route in results:
                        st.markdown(f"---\n### Prefix: `{route['prefix']}`")
                        for c in route["communities"]:
                            st.markdown(f"- `{c['community']}` → **{c['tag']}**")
            else:
                st.error(f"Error analyzing routes: {response.text}")
        except Exception as e:
            st.error(f"Exception during analysis: {e}")
