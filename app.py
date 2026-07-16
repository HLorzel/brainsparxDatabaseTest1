import streamlit as st
import pandas as pd
import math
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter

st.set_page_config(page_title="Brain Resource Database", page_icon="🧠", layout="wide")

st.title("🧠 BrainSparx Resource Database")
st.caption("Find vision, brain rehab, and performance resources")

# ====================== LOAD DATA ======================
DATA_FILE = "resources_geocoded.csv"

@st.cache_data(ttl=300)
def load_data():
    df = pd.read_csv(DATA_FILE)
    if "Type (Resource, Doctor, Rehabilitation)" in df.columns:
        df = df.rename(columns={"Type (Resource, Doctor, Rehabilitation)": "Type"})
    if "Cost (Free, Paid, Free and Paid Options)" in df.columns:
        df = df.rename(columns={"Cost (Free, Paid, Free and Paid Options)": "Cost"})
    return df

df = load_data()

df['type_list'] = df['Type'].fillna('').apply(
    lambda x: [t.strip() for t in str(x).split(',') if t.strip()]
)
df['people_list'] = df['Key People'].fillna('').apply(
    lambda x: [p.strip() for p in str(x).split(',') if p.strip()]
)
df['cost_list'] = df['Cost'].fillna('').apply(
    lambda x: [c.strip() for c in str(x).split(',') if c.strip()]
)

# ====================== FILTERS AT THE TOP ======================
st.markdown("### Filters")

# Search bar - full width
search_term = st.text_input(
    "🔍 Search by name or description", 
    placeholder="e.g. vision, concussion, brain, rehab...",
    label_visibility="collapsed"
)

st.write("")  # small spacer for breathing room

# Main filter row - now with Cost
col_type, col_cost, col_people, col_location = st.columns([1.2, 1.2, 1.3, 2.3])

with col_type:
    all_types = sorted({t for sublist in df['type_list'] for t in sublist})
    selected_types = st.multiselect(
        "Type", 
        options=all_types, 
        default=all_types,
        placeholder="All types"
    )

with col_cost:
    all_costs = sorted({c for sublist in df['cost_list'] for c in sublist})
    selected_costs = st.multiselect(
        "Cost", 
        options=all_costs, 
        default=all_costs,
        placeholder="All options"
    )

with col_people:
    all_people = sorted({p for sublist in df['people_list'] for p in sublist})
    selected_people = st.multiselect(
        "Key People", 
        options=all_people, 
        default=[],
        placeholder="Any person"
    )

with col_location:
    st.markdown("**Location**")
    location_enabled = st.checkbox("Filter by location", value=False)

    if location_enabled:
        loc_input_col, radius_col = st.columns([1.7, 1])
        with loc_input_col:
            loc_input = st.text_input(
                "City, State or ZIP", 
                placeholder="Provo, UT or 84604",
                label_visibility="collapsed"
            )
        with radius_col:
            radius_miles = st.slider(
                "Radius (miles)", 
                min_value=10, 
                max_value=1000,
                value=50, 
                step=10
            )
    else:
        loc_input = ""
        radius_miles = 0

# ====================== FILTER LOGIC ======================
if search_term:
    keyword_mask = (
        df['Name'].str.contains(search_term, case=False, na=False) |
        df['Description'].str.contains(search_term, case=False, na=False)
    )
else:
    keyword_mask = pd.Series([True] * len(df), index=df.index)

if selected_types:
    type_mask = df['type_list'].apply(lambda lst: any(t in selected_types for t in lst))
else:
    type_mask = pd.Series([True] * len(df), index=df.index)

if selected_costs:
    cost_mask = df['cost_list'].apply(lambda lst: any(c in selected_costs for c in lst))
else:
    cost_mask = pd.Series([True] * len(df), index=df.index)

if selected_people:
    people_mask = df['people_list'].apply(lambda lst: any(p in selected_people for p in lst))
else:
    people_mask = pd.Series([True] * len(df), index=df.index)

location_mask = pd.Series([True] * len(df), index=df.index)

if location_enabled and loc_input:
    @st.cache_data(ttl=3600)
    def geocode(address):
        geolocator = Nominatim(user_agent="brain_resource_db_v2")
        geocode_limited = RateLimiter(geolocator.geocode, min_delay_seconds=1)
        try:
            loc = geocode_limited(address)
            return (loc.latitude, loc.longitude) if loc else (None, None)
        except:
            return None, None

    with st.spinner("Finding location..."):
        user_lat, user_lon = geocode(loc_input)

    if user_lat:
        def haversine(lat1, lon1, lat2, lon2):
            if pd.isna(lat1) or pd.isna(lon1) or pd.isna(lat2) or pd.isna(lon2):
                return 9999.0
            R = 3958.8
            dlat = math.radians(lat2 - lat1)
            dlon = math.radians(lon2 - lon1)
            a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
            c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
            return R * c

        df['distance'] = df.apply(
            lambda r: haversine(user_lat, user_lon, r.get('latitude'), r.get('longitude')), axis=1
        )
        location_mask = df['distance'] <= radius_miles
    else:
        st.warning("Could not find that location. Try a different format.")

final_mask = keyword_mask & type_mask & cost_mask & people_mask & location_mask
filtered = df[final_mask].copy()

if location_enabled and 'distance' in filtered.columns:
    filtered = filtered.sort_values('distance')

# ====================== RESULTS ======================
st.subheader(f"📋 {len(filtered)} resources found")

# Show map when location filter is active
if location_enabled and len(filtered) > 0 and 'latitude' in filtered.columns:
    map_df = filtered[['latitude', 'longitude']].dropna()
    if len(map_df) > 0:
        st.map(map_df.rename(columns={'latitude': 'lat', 'longitude': 'lon'}), use_container_width=True)

# ====================== NICE CARD DISPLAY ======================
if len(filtered) == 0:
    st.info("No resources match your filters. Try broadening your search.")
else:
    for _, row in filtered.iterrows():
        with st.container(border=True):
            # Header row
            header_col, link_col = st.columns([5, 1])
            with header_col:
                st.markdown(f"### {row['Name']}")
                if pd.notna(row.get('distance')):
                    st.caption(f"📍 {row['distance']:.1f} miles away")

            with link_col:
                if pd.notna(row['Website']) and row['Website'] != "NA":
                    st.link_button("🔗 Visit Website", row['Website'], use_container_width=True)

            # Info row
            info_col1, info_col2 = st.columns(2)
            with info_col1:
                st.markdown(f"**Type:** {row['Type']}")
                st.markdown(f"**Cost:** {row['Cost']}")
                st.markdown(f"**Key People:** {row['Key People']}")
            with info_col2:
                st.markdown(f"**Phone:** {row['Phone']}")
                st.markdown(f"**Address:** {row['Address']}")

            # Description
            st.markdown(f"**Description:** {row['Description']}")

            st.divider()

# ====================== SUGGEST A RESOURCE (FOOTER) ======================
st.markdown("---")
st.subheader("Know a resource we should add?")

st.write(
    "If you know of a great vision therapy, brain rehab, or performance resource "
    "that’s not listed here, let us know. We’ll review it and may add it to the database."
)

st.link_button(
    "📝 Suggest a New Resource",
    "https://tally.so/r/ZjKbKe",
    use_container_width=True
)