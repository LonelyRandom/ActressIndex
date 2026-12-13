import streamlit as st
from datetime import datetime, date
import time
import re
from upload_image import upload_to_database, delete_cloudinary_image, rename_cloudinary_image
import pandas as pd
from value_handling import values_handling, initial_load
from dateutil.relativedelta import relativedelta
from streamlit_scroll_to_top import scroll_to_here
import gspread
from google.oauth2.service_account import Credentials
from st_copy import copy_button
from bs4 import BeautifulSoup
from streamlit_float import *
import html

# ---------- Pengaturan skor ----------
SIZE = 100
LAYOUT = "samping"

RING_W      = max(3, round(SIZE * 0.08))
FONT_SKOR   = round(SIZE * 0.30)
FONT_LABEL  = max(8, round(SIZE * 0.11))
BAR_H       = max(3, round(SIZE * 0.06))
GAP         = round(SIZE * 0.18)
BAR_W       = round(SIZE * 1.5)
BAR_SPACE   = round(SIZE * 0.07)

WEIGHTS = {"Acting": 1.0, "Scene": 1.0, "Story": 1.0}

def parse_score(score_text):
    """'80/70/90' -> (scene, story, acting). Return None kalau format tidak valid."""
    try:
        parts = [float(x.strip()) for x in str(score_text).split('/')]
        if len(parts) != 3:
            return None
        return tuple(max(0, min(100, p)) for p in parts)
    except (ValueError, TypeError):
        return None

def hitung_skor(acting, scene, story):
    nilai = {"Acting": acting, "Scene": scene, "Story": story}
    total_bobot = sum(WEIGHTS.values())
    return sum(nilai[k] * WEIGHTS[k] for k in nilai) / total_bobot

def kategori(skor):
    if skor >= 90:
        return "Goat"
    elif skor >= 80:
        return "Great"
    elif skor >= 50:
        return "Decent"
    elif skor > 0:
        return "Bad"
    return "Unrated"

WARNA = {"Goat": "#9b59b6", "Great": "#5DADE2", "Decent": "#2ECC71", "Bad": "#E67E22", "Unrated": "#7f8c8d"}
EMOJI = {"Goat": "🐐", "Great": "🔥", "Decent": "😐", "Bad": "👎", "Unrated": "⚪"}

def rating_card(skor, scene, story, acting):
    hasil = kategori(skor)
    warna = WARNA[hasil]

    def bar(label, nilai):
        return (
            f'<div style="margin-bottom:{BAR_SPACE}px;">'
            f'<div style="display:flex;justify-content:space-between;font-size:{FONT_LABEL}px;opacity:.8;margin-bottom:2px;">'
            f'<span>{label}</span><span>{nilai:.0f}</span></div>'
            f'<div style="height:{BAR_H}px;border-radius:{BAR_H}px;background:rgba(128,128,128,.25);overflow:hidden;">'
            f'<div style="width:{nilai}%;height:100%;border-radius:{BAR_H}px;background:{warna};"></div>'
            '</div></div>'
        )

    arah = "row;align-items:center" if LAYOUT == "samping" else "column;align-items:flex-start"
    mask = f'radial-gradient(farthest-side,transparent calc(100% - {RING_W}px),#000 calc(100% - {RING_W}px))'

    html = (
        f'<div style="display:flex;flex-direction:{arah};gap:{GAP}px;">'
        f'<div style="position:relative;width:{SIZE}px;height:{SIZE}px;flex-shrink:0;">'
        f'<div style="width:{SIZE}px;height:{SIZE}px;border-radius:50%;'
        f'background:conic-gradient({warna} {skor*3.6}deg, rgba(128,128,128,.25) 0);'
        f'-webkit-mask:{mask};mask:{mask};"></div>'
        '<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;line-height:1;">'
        f'<span style="font-size:{FONT_SKOR}px;font-weight:700;">{skor:.0f}</span>'
        f'<span style="font-size:{FONT_LABEL}px;opacity:.7;margin-top:{round(SIZE*0.04)}px;">{EMOJI[hasil]} {hasil}</span>'
        '</div></div>'
        f'<div style="width:{BAR_W}px;max-width:100%;">'
        + bar("🎞️ Scene", scene)
        + bar("📖 Story", story)
        + bar("🎭 Acting", acting)
        + '</div></div>'
    )
    st.markdown(html, unsafe_allow_html=True)

radial_menu = st.components.v2.component(
    name="radial_menu",
    html="""
    <div class="radial-menu">
        <button class="menu-selector" id="selector">
            <span class="selector-icon" id="selector-icon">?</span>
        </button>

        <div class="menu-backdrop" id="backdrop"></div>

        <div class="menu-overlay" id="overlay">
            <div class="menu-ring" id="ring">
                <!-- Items generated dynamically from data.options -->
            </div>
        </div>
    </div>
    """,
    css="""
    .radial-menu {
    --scale: 0.7;
    position: relative;
    display: inline-block;
    font-family: var(--st-font);
    }

    /* The circular selector button and menu items*/
    .menu-selector,
    .menu-item {
    width: calc(3.25rem * var(--scale));
    height: calc(3.25rem * var(--scale));
    border-radius: 50%;
    border: 2px solid var(--st-border-color);
    cursor: pointer;
    background: var(--st-secondary-background-color);
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.2s ease;
    font-size: calc(1.5rem * var(--scale));
    }

    .menu-selector:hover {
    transform: scale(1.05);
    border-color: var(--st-primary-color);
    }

    /* Overlay container */
    .menu-overlay {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    z-index: 100;
    pointer-events: none;
    }

    /* The ring of menu items */
    .menu-ring {
    position: relative;
    width: calc(13rem * var(--scale));
    height: calc(13rem * var(--scale));
    transform: scale(0);
    opacity: 0;
    transition:
        transform 0.4s cubic-bezier(0.34, 1.56, 0.64, 1),
        opacity 0.2s ease;
    }

    .menu-ring.open {
    transform: scale(1);
    opacity: 1;
    pointer-events: auto;
    }

    /* Menu items arranged in a circle */
    .menu-item {
    --angle: calc(var(--i) * (360deg / var(--total)) - 90deg);
    --radius: calc(4rem * var(--scale));

    background: var(--st-background-color);
    position: absolute;
    top: 50%;
    left: 50%;
    margin: calc(-1.6125rem * var(--scale));
    transform: rotate(var(--angle)) translate(var(--radius))
        rotate(calc(-1 * var(--angle)));
    }

    .menu-item:hover {
    transform: rotate(var(--angle)) translate(var(--radius))
        rotate(calc(-1 * var(--angle))) scale(1.15);
    border-color: var(--st-primary-color);
    background: var(--st-secondary-background-color);
    }

    .menu-item.selected {
    border-color: var(--st-primary-color);
    background: var(--st-secondary-background-color);
    }

    /* Backdrop when menu is open (must be outside .menu-overlay to avoid
    its transform creating a containing block for position: fixed) */
    .menu-backdrop {
    display: none;
    position: fixed;
    inset: 0;
    background: var(--st-background-color);
    opacity: 0;
    transition: opacity 0.3s ease;
    z-index: 99;
    }

    .menu-backdrop.open {
    display: block;
    opacity: 0.7;
    }

    /* Center decoration */
    .menu-ring::after {
    content: "";
    position: absolute;
    top: 50%;
    left: 50%;
    width: calc(2rem * var(--scale));
    height: calc(2rem * var(--scale));
    transform: translate(-50%, -50%);
    border-radius: 50%;
    background: var(--st-secondary-background-color);
    border: 2px dashed var(--st-border-color);
    opacity: 0.6;
    box-sizing: border-box;
    }
    """,
    js="""
    export default function ({ parentElement, data, setStateValue }) {
    const selector = parentElement.querySelector("#selector");
    const selectorIcon = parentElement.querySelector("#selector-icon");
    const overlay = parentElement.querySelector("#overlay");
    const backdrop = parentElement.querySelector("#backdrop");
    const ring = parentElement.querySelector("#ring");

    let isOpen = false;
    const options = data?.options || {};
    let currentSelection = data?.selection || Object.keys(options)[0];
    const optionCount = Object.keys(options).length;

    // Set total item count for CSS angle calculation
    ring.style.setProperty("--total", optionCount);

    // Create the menu items from options
    Object.entries(options).forEach(([value, icon], index) => {
        const button = document.createElement("button");
        button.className = "menu-item";
        button.dataset.value = value;
        button.style.setProperty("--i", index);
        button.textContent = icon;

        button.onclick = () => {
        currentSelection = value;
        updateDisplay();
        toggleMenu();
        setStateValue("selection", currentSelection);
        };

        ring.appendChild(button);
    });

    // Update the selector icon and highlight selected item
    function updateDisplay() {
        selectorIcon.textContent = options[currentSelection] || "?";

        ring.querySelectorAll(".menu-item").forEach((item) => {
        item.classList.toggle(
            "selected",
            item.dataset.value === currentSelection,
        );
        });
    }

    // Calculate and apply viewport-safe position for the menu
    function updatePosition() {
        const selectorRect = selector.getBoundingClientRect();
        const menuRadius = ring.offsetWidth / 2;
        const toolbarHeight = 60; // Streamlit toolbar height

        // Center of selector in viewport
        const centerX = selectorRect.left + selectorRect.width / 2;
        const centerY = selectorRect.top + selectorRect.height / 2;

        // Calculate overflow on each side (account for toolbar at top)
        const overflowLeft = menuRadius - centerX;
        const overflowRight = centerX + menuRadius - window.innerWidth;
        const overflowTop = menuRadius - (centerY - toolbarHeight);
        const overflowBottom = centerY + menuRadius - window.innerHeight;

        // Apply offset to keep menu in viewport
        const offsetX = Math.max(0, overflowLeft) - Math.max(0, overflowRight);
        const offsetY = Math.max(0, overflowTop) - Math.max(0, overflowBottom);

        overlay.style.transform = `translate(calc(-50% + ${offsetX}px), calc(-50% + ${offsetY}px))`;
    }

    // Debounced resize handler for performance
    let resizeTimeout;
    function handleResize() {
        clearTimeout(resizeTimeout);
        resizeTimeout = setTimeout(updatePosition, 16); // ~60fps
    }

    // Toggle menu open/closed
    function toggleMenu() {
        isOpen = !isOpen;
        backdrop.classList.toggle("open", isOpen);
        overlay.classList.toggle("open", isOpen);
        ring.classList.toggle("open", isOpen);

        if (isOpen) {
        updatePosition();
        window.addEventListener("resize", handleResize);
        } else {
        window.removeEventListener("resize", handleResize);
        clearTimeout(resizeTimeout);
        // Reset position after close animation completes (400ms matches CSS transition)
        setTimeout(() => {
            if (!isOpen) overlay.style.transform = "";
        }, 400);
        }
    }

    // Initialize display
    updateDisplay();

    // Attach click handlers
    selector.onclick = toggleMenu;
    backdrop.onclick = () => toggleMenu();

    // Cleanup function
    return () => {
        clearTimeout(resizeTimeout);
        window.removeEventListener("resize", handleResize);
    };
    }
    """,
    )

def set_score_visibility():
    if st.session_state.show_score:
        st.session_state.show_score = False
    else:
        st.session_state.show_score = True

@st.cache_resource
def get_gsheet_client():
    scope = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]

    creds = Credentials.from_service_account_info(
        st.secrets["connections"]["gsheets"],
        scopes=scope
    )

    return gspread.authorize(creds)


@st.cache_resource()
def film_worksheet():
    client = get_gsheet_client()

    spreadsheet = client.open(
        st.secrets["indicators"]["spred_title"]
    )

    worksheet = spreadsheet.worksheet(
        st.secrets["indicators"]["USER_1_CODE"]
    )

    return worksheet

@st.cache_resource()
def actress_worksheet():
    client = get_gsheet_client()

    spreadsheet = client.open(
        st.secrets["indicators"]["spred_title"]
    )

    worksheet = spreadsheet.worksheet(
        st.secrets["indicators"]["USER_1_LIST"]
    )

    return worksheet

@st.cache_resource()
def tags_worksheet():
    client = get_gsheet_client()

    spreadsheet = client.open(
        st.secrets["indicators"]["spred_title"]
    )

    worksheet = spreadsheet.worksheet(
        st.secrets["indicators"]["USER_1_TAGS"]
    )

    return worksheet

@st.cache_resource()
def calendar_worksheet():
    client = get_gsheet_client()

    spreadsheet = client.open(
        st.secrets["indicators"]["spred_title"]
    )

    worksheet = spreadsheet.worksheet(
        st.secrets["indicators"]["USER_1_CALENDAR"]
    )

    return worksheet



REVIEW_OPTS = [
    'Not Checked',
    'S-Tier',
    'A-Tier',
    'B-Tier',
    'C-Tier',
    'D-Tier',
    'E-Tier',
    'F-Tier',
    'Drop',
]

STATUS_OPTS = [
    "Active",
    "Retired",
    "No Info",
    "Problem",
    "Slow Release"
]

SIZE_OPTS = [
    "?", # No Info
    "A",
    "B",
    "C",
    "D",
    "E",
    "F",
    "G",
    "H",
    "I",
    "J"
]

INFO_OPTS = [
    "🟣 Goat",
    "🔵 Great",
    "🟢 Decent",
    "🟠 Bad",
    "🔴 Not Watched"
]

PASS_OPTS = [
    'Not Checked',
    'Pass',
    'Unsure',
    'Drop'
]

def load_data_actress():
    try:
        actress_data = actress_worksheet().get_all_values()
        df = pd.DataFrame(actress_data[1:], columns=actress_data[0])
        df = values_handling(df,'actress')
        df = initial_load(df,'actress')
        return df
    except Exception as e:
        st.write(f'Error load data: {e}', e)
        st.stop()

def load_data_film():
    try:
        film_data = film_worksheet().get_all_values()
        df = pd.DataFrame(film_data[1:], columns=film_data[0])
        df = values_handling(df, 'film')
        df = initial_load(df, 'film')
        return df
    except Exception as e:
        return pd.DataFrame()
    
def load_data_tag():
    try:
        tag_data = tags_worksheet().get_all_values()
        df = pd.DataFrame(tag_data[1:], columns=tag_data[0])
        return df
    except Exception as e:
        return pd.DataFrame()
    
def update_google_sheets(data, type, idx):
    try:
        if type == 'add':
            actress_worksheet().append_row(data)
        else:
            row = idx + 2
            actress_worksheet().update(f'J{row}:J{row}', data)
            
        st.toast("✅ Google Sheets Updated Successfully!")
        time.sleep(.5)
        return True
    except:
        return False

def init_dataframe_actress():
    """Inisialisasi DataFrame di session state"""
    if "actress_df" not in st.session_state:
        df = load_data_actress()
        if df.empty:
            df = pd.DataFrame(columns=[
                'Review', 'Picture', 'Name (Alphabet)', 'Name (Kanji)',
                'Birthdate', 'Debut Date', 'Size', 'Measurement',
                'Height (cm)', 'Notes', 'Age', 'Debut Period',
                'Retire Date', 'Status', 'Page'
            ])
        
        st.session_state.actress_df = df
        st.session_state.data_loaded = True
        return df
    else:
        return st.session_state.actress_df

def init_dataframe_film():
    """Inisialisasi DataFrame di session state"""
    if "film_df" not in st.session_state:
        df = load_data_film()
        if df.empty:
            df = pd.DataFrame(columns=[
                'Actress', 'Code', 'Title', 'Release Date', 'Picture', 'Tags', 'Info',
                'Release Status', 'Link', 'Preview Picture', 'A-Detector', 'Score'
            ])
        
        st.session_state.film_df = df
        st.session_state.data_loaded = True
        return df
    else:
        return st.session_state.film_df

def init_dataframe_tags():
    """Inisialisasi DataFrame di session state"""
    if "tag_df" not in st.session_state:
        df = load_data_tag()
        if df.empty:
            df = pd.DataFrame(columns=[
                'Tags'
            ])
        
        st.session_state.tag_df = df
        st.session_state.data_loaded = True
        return df
    else:
        return st.session_state.tag_df

def check_domain(url):
    if "pics.dmm.co.jp" not in url and "image.mgstage.com" not in url and "sextb" not in url and 'No Picture' not in url:
        return '--'  # bukan domain DMM
    # ambil bagian sebelum '-' terakhir
    if "sextb" in url or 'No Picture' in url:
        return url
    elif "pics.dmm.co.jp" in url:
        parts = url.rsplit('-', 1)
        if len(parts) < 2:
            return url
        before_dash = parts[0]
        if before_dash.endswith('jp'):
            return url
        else:
            parts = url.rsplit('-', 1)  # ['.../aldn00293/aldn00293', '1.jpg']
            new_url = parts[0] + 'jp-' + parts[1]
            return new_url
    elif "image.mgstage.com" in url:
        url_fix = url.replace("_t1_", "_e_")
        return url_fix

def calculate_age(birthdate_str):
        try:
            if not birthdate_str or pd.isna(birthdate_str):
                return None
                
            # Handle format "30/09/1992"
            if '/' in str(birthdate_str):
                birth_date = datetime.strptime(str(birthdate_str), '%d/%m/%Y')
            else:
                birth_date = datetime.strptime(str(birthdate_str), '%B %d, %Y')
            
            today = datetime.now()
            age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            return age
        except:
            return None

def reset_search_by():
    if st.session_state.search_by != 'Actress':
        st.session_state.search_bar = ''
    else:
        st.session_state.search_bar = 'All'
    reset_page()

def reset_status_filter():
    st.session_state.status_pills = ["Goat", "Great", "Decent", "Bad", "Not Watched"]
    reset_page()
    

def reset_tag():
    st.session_state.tag_bar = []
    reset_page()
            
def display_film_card(df, tag_df):
    st.session_state.data_detailed_index = []
    """
    Menampilkan DataFrame aktris dalam bentuk card yang menarik
    
    Args:
        df: DataFrame dengan kolom: Actress Name, Code, Release Date, Picture, Tags, Status
    """

    actress_df = init_dataframe_actress()

    TAGS_OPTS = sorted(
        tag_df['Tags']
        .dropna()
        .unique()
        .tolist()
    )

    ACTRESS_OPTS = ['All', 'Not Found', 'Many', 'Not Listed'] + sorted(
        actress_df['Name (Alphabet)']
        .dropna()
        .unique()
        .tolist()
    )

    if 'film_page' not in st.session_state:
        st.session_state.film_page = 1
    
    if 'tag_text' not in st.session_state:
        st.session_state.tag_text = []
    
    if 'selected_date' not in st.session_state:
        st.session_state.selected_date = date.today()
    if 'show_date' not in st.session_state:
        st.session_state.show_date = date.today()
    if 'date_clicked' not in st.session_state:
        st.session_state.date_clicked = False
    if 'data_detailed_index' not in st.session_state:
        st.session_state.data_detailed_index = []
    if 'search_filter' not in st.session_state:
        st.session_state.search_filter = ''
    if 'info_filter' not in st.session_state:
        st.session_state.info_filter = []
    if 'tags_filter' not in st.session_state:
        st.session_state.tags_filter = []
    if 'filter_pop' not in st.session_state:
        st.session_state.filter_pop = False
    
    if st.session_state.width_option == 'Device 1':
        btn_width = 40
        btn_height = 45
        date_size = 14
        film_size = 9
    else:
        btn_width = 36
        btn_height = 35
        date_size = 10
        film_size = 7
    
    def set_month_year(p):
        st.session_state.selected_date = p
        st.session_state.calender_month = p.month
        st.session_state.calender_year = p.year
    def set_date(p):
        st.session_state.show_date = p
        st.session_state.calender_page = 1

    if df.empty:
        st.warning("📭 No film data available!")
        return
    else:
        filtered_df = df
    
    if st.session_state.get('set_tag', False):
        st.session_state.set_tag = False
        st.session_state.tag_bar = st.session_state.tag_text


    if st.session_state.get('set_search', False):
        st.session_state.set_search = False
        st.session_state.search_bar = st.session_state.search_text
        st.session_state.search_by = 'Actress'
        st.session_state.search_text = ''
    
    st.markdown(
        """
        <style>
        [class*="st-key-view_film_"] p {
            font-size: 13px !important;
        }
        [class*="st-key-recommend_film_"] p {
            font-size: 13px !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )
    
    with st.sidebar:
        search_by = st.radio(
            'Search By :', 
            options=['Code/Title', 'Actress'], 
            key='search_by', 
            width='content', 
            horizontal=True, 
            on_change=reset_search_by
        )
        with st.container(horizontal=True, vertical_alignment='bottom'):
            if search_by != 'Actress':
                search_name = st.text_input("🔍 Search Bar:", placeholder="Title or Code...", key='search_bar', on_change=reset_page)
            else:
                search_name = st.selectbox('🔍 Search Bar:', options=ACTRESS_OPTS, key='search_bar', on_change=reset_page)
            st.button('Clear', on_click=reset_search_by)

        with st.container(horizontal=True, vertical_alignment='bottom'):
            info_filter = st.pills('📊 Status Filter:', options=['Not Watched', 'Great', 'Goat', 'Bad', 'Decent'], default=['Not Watched', 'Great', 'Goat', 'Bad', 'Decent'], selection_mode='multi', on_change=reset_page, key='status_pills')
            st.button('🔃', on_click=reset_status_filter)
        with st.container(horizontal=True, vertical_alignment='bottom'):
            tags_filter = st.multiselect("Tags:", options=TAGS_OPTS, on_change=reset_page, key='tag_bar')
            st.button('Clear', on_click=reset_tag, key='tag_clear')
        with st.container(horizontal=True):
            if 'Downloaded' not in tags_filter:
                if st.button(':green-background[:green[Downloaded]]', on_click=reset_page, key='tag_download', type='tertiary', width='content'):
                    tag_text = []
                    st.session_state.set_tag = True
                    tag_text.append('Downloaded')
                    st.session_state.tag_text = tag_text
                    st.rerun()
            if 'Want to Watch' not in tags_filter:
                if st.button(':yellow-background[:yellow[Want to Watch]]', on_click=reset_page, key='tag_wtw', type='tertiary', width='content'):
                    tag_text = []
                    st.session_state.set_tag = True
                    tag_text.append('Want to Watch')
                    st.session_state.tag_text = tag_text
                    st.rerun()
            if 'Western' not in tags_filter:
                if st.button(':blue-background[:blue[Western]]', on_click=reset_page, key='tag_west', type='tertiary', width='content'):
                    tag_text = []
                    st.session_state.set_tag = True
                    tag_text.append('Western')
                    st.session_state.tag_text = tag_text
                    st.rerun()
            
        sort_type = st.selectbox(
            'Sort Type', 
            options=['🗓️ Newest', '🗓️ Oldest', '🔤 (A-Z)', '🔤 (Z-A)'], 
            key='sort_type', 
            on_change=reset_page
        ).split(' ',1)[1]
        # Filter data
        filtered_df = df.copy()

        if search_name:
            if search_by == 'Actress':
                if search_name == 'All':
                    mask = [True] * len(filtered_df)
                elif search_name == 'Not Found':
                    mask = []
                    for i in filtered_df.index:
                        data = filtered_df.loc[i]
                        flag = False
                        actresses = data['Actress Name'].split(', ')
                        for actress in actresses:
                            if actress not in ACTRESS_OPTS:
                                flag = True
                        mask.append(flag)
                else:
                    mask = filtered_df['Actress Name'].str.contains(search_name, case=False, na=False)
            else:
                search_words = search_name.split()

                mask = filtered_df.apply(
                    lambda row: all(
                        word.lower() in str(row['Title']).lower()
                        or word.lower() in str(row['Code']).lower()
                        for word in search_words
                    ),
                    axis=1
                )

            filtered_df = filtered_df[mask]
        
        if tags_filter and not filtered_df.empty:
            filtered_df = filtered_df[
                filtered_df["Tags"].apply(
                    lambda x: any(tag.strip() in tags_filter for tag in x.split(","))
                )
            ]

        if info_filter and 'Info' in filtered_df.columns and not filtered_df.empty:
            filtered_df = filtered_df[filtered_df['Info'].isin(info_filter)]

        if st.session_state.search_filter == '' and search_name != '' and search_name != 'All':
            st.session_state.search_filter = search_name
            st.session_state.filter_pop = True
        elif st.session_state.search_filter != '' and search_name != st.session_state.search_filter and search_name != '' and search_name != 'All':
            st.session_state.search_filter = search_name
            st.session_state.filter_pop = True

        if st.session_state.info_filter == [] and set(info_filter) != set(['Not Watched', 'Decent', 'Bad', 'Great', 'Goat']):
            st.session_state.info_filter = info_filter
            st.session_state.filter_pop = True
        elif st.session_state.info_filter != [] and set(info_filter) != set(st.session_state.info_filter):
            st.session_state.info_filter = info_filter
            st.session_state.filter_pop = True

        if st.session_state.tags_filter == [] and tags_filter:
            st.session_state.tags_filter = tags_filter
            st.session_state.filter_pop = True
        elif st.session_state.tags_filter != [] and set(st.session_state.tags_filter) != set(tags_filter):
            st.session_state.tags_filter = tags_filter
            st.session_state.filter_pop = True

        if st.session_state.filter_pop:
            st.toast(f':green[{len(filtered_df)} films found!]', icon='🔍')
            st.session_state.filter_pop = False


        if sort_type == '(A-Z)' and not filtered_df.empty:
            filtered_df = filtered_df.sort_values(by='Code', ascending=True)

        elif sort_type == '(Z-A)' and not filtered_df.empty:
            filtered_df = filtered_df.sort_values(by='Code', ascending=False)

        elif sort_type == 'Oldest' and not filtered_df.empty:
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )
            filtered_df = filtered_df.sort_values(by='release_date', ascending=True)

        elif sort_type == 'Newest' and not filtered_df.empty:
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )
            filtered_df = filtered_df.sort_values(by='release_date', ascending=False)

        with st.container(horizontal=True):
            st.toggle('Date filter', key='date_filter', on_change=reset_page)
            st.toggle('Released', key='date_release', on_change=reset_page)

        if st.session_state.date_filter:
            select_date_type = st.selectbox('Date Search', options=['Date', 'Month/Year', 'Year'], key='date_type',width='stretch', on_change=reset_page)
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )

            today_date = st.session_state.selected_date
            today_month = today_date.month
            today_year = today_date.year

            calender_month = today_month
            calender_year = today_year

            if select_date_type == 'Date':
                if calender_month and calender_year:
                    dates = date(calender_year, calender_month,1)
                    day_name = dates.replace(day=1).strftime("%a")
                    day_month = pd.to_datetime(dates).days_in_month

                    if day_name == 'Sun':
                        index= 0
                    elif day_name == 'Mon':
                        index = 1
                    elif day_name == 'Tue':
                        index = 2
                    elif day_name == 'Wed':
                        index = 3
                    elif day_name == 'Thu':
                        index = 4
                    elif day_name == 'Fri':
                        index = 5
                    elif day_name == 'Sat':
                        index = 6

                with st.container(horizontal=True, width='stretch'):
                    st.button('⬅️ Previous', width='stretch', on_click=set_month_year, args=(st.session_state.selected_date - relativedelta(months=1),))
                    st.button('➡️ Next', width='stretch', on_click=set_month_year, args=(st.session_state.selected_date + relativedelta(months=1),))
                st.markdown(f"<h1 style='text-align: center; margin-bottom: 30px;'>{dates.strftime('%B')} {calender_year}</h1>", unsafe_allow_html=True)
                with st.container(horizontal_alignment='center'):
                    with st.container(horizontal=True, width='stretch'):
                        st.button('Sun', type='tertiary', width=btn_width)
                        st.button('Mon', type='tertiary', width=btn_width)
                        st.button('Tue', type='tertiary', width=btn_width)
                        st.button('Wed', type='tertiary', width=btn_width)
                        st.button('Thu', type='tertiary', width=btn_width)
                        st.button('Fri', type='tertiary', width=btn_width)
                        st.button('Sat', type='tertiary', width=btn_width)

                    with st.container(horizontal=True, width='stretch'):
                        if index != 0:
                            for i in range(index):
                                st.button(' ', width=btn_width, key=f'blank_{i}', type='tertiary', disabled=True)

                        for i in range(1 ,day_month+1):
                            selected_date = date(calender_year, calender_month, i)
                            if len(filtered_df[filtered_df['release_date'].dt.date == selected_date]) > 0:
                                film_date = len(filtered_df[filtered_df["release_date"].dt.date == selected_date])
                                if selected_date == st.session_state.show_date:
                                    if st.button(f'{str(i)} :gray[{film_date}]', width=btn_width, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),), type='primary'):
                                        st.session_state.date_clicked = True
                                else:
                                    if st.button(f'{str(i)} :red[{film_date}]', width=btn_width, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),)):
                                        st.session_state.date_clicked = True
                            else:
                                st.button(str(i), width=btn_width, disabled=True, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),))
                        for i in range(1 ,day_month+1):
                            st.markdown(f"""<style>
                            .st-key-calender_dates_{i} span.stMarkdownColoredText {{
                                font-size: {film_size}px !important;
                            }}
                            .st-key-calender_dates_{i} p {{
                                font-size:{date_size}px !important;
                                height: {btn_height}px;
                            }}
                            </style>""", unsafe_allow_html=True)
                
                if st.session_state.date_clicked and select_date_type == 'Date':
                    if select_date_type == 'Date':
                        filtered_df = filtered_df[filtered_df['release_date'].dt.date == st.session_state.show_date]
                        with st.container(horizontal=True, vertical_alignment='bottom'):
                            with st.container(width='content'):
                                st.write(f'Filter by date : {st.session_state.show_date.strftime("%d %B %Y")} :green[({len(filtered_df)} Films)]')
            elif select_date_type == 'Month/Year':
                with st.container(horizontal=True):
                    st.number_input('Month', min_value=1, max_value=12, value=calender_month, key='filter_month')
                    st.number_input('Year', min_value=2000, max_value=calender_year, value=calender_year, key='filter_year')
                dates = date(st.session_state.filter_year, st.session_state.filter_month,1)
                filtered_df = filtered_df[
                    (filtered_df['release_date'].dt.month == dates.month) &
                    (filtered_df['release_date'].dt.year == dates.year)
                ]
                st.write(f'Filter by Month : {dates.strftime("%B %Y")} :green[({len(filtered_df)} Films)]')
            elif select_date_type == 'Year':
                st.number_input('Year', min_value=2000, max_value=calender_year, value=calender_year, key='filter_year')
                dates = date(st.session_state.filter_year, 1,1)
                filtered_df = filtered_df[
                    (filtered_df['release_date'].dt.year == dates.year)
                ]
                st.write(f'Filter by Year : {dates.strftime("%Y")} :green[({len(filtered_df)} Films)]')
                
        if st.session_state.date_release:
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )
            filtered_df = filtered_df[filtered_df['release_date'].dt.date <= date.today()]

    if st.session_state.width_option == 'Device 1': 
        img_card_height = 164
        img_card_width = 115
        actress_width = 81
    else:
        img_card_height = 151
        img_card_width = 106
        actress_width = 76
        
    st.markdown("---")
    
    if filtered_df.empty:
        st.info("🤔 No results found.")
        return
    
    items_per_page = 3 * 10
    
    total_pages = max(1, (len(filtered_df) + items_per_page - 1) // items_per_page)

    def set_page(p):
        st.session_state.film_page = p
    st.markdown(
        f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Page {st.session_state.film_page}</div>",
        unsafe_allow_html=True
    )

    if total_pages <= 6:
        with st.container(key='page_button', horizontal=True, horizontal_alignment='center'):
            for i in range(1, total_pages + 1):
                st.button(
                    str(i),
                    key=f'page_top_{i}',
                    disabled=(i == st.session_state.film_page),
                    on_click=set_page,
                    args=(i,)
                )
    else:
        with st.container(key='page_button_top', horizontal=True, horizontal_alignment='center'):
            st.button('⬅️',key='previous_top', disabled=(st.session_state.film_page == 1), on_click=set_page, args=(st.session_state.film_page-1,))
            
            start_page = max(1, st.session_state.film_page - 1)  
            end_page = min(total_pages, st.session_state.film_page + 2)  
            
            pages_to_show = range(start_page, end_page + 1)
            
            if len(pages_to_show) < 4:
                if start_page == 1:
                    pages_to_show = range(1, min(5, total_pages + 1))
                else:
                    pages_to_show = range(max(1, total_pages - 3), total_pages + 1)
            
            for i in pages_to_show:
                st.button(
                    str(i),
                    key=f'page_top_{i}',
                    disabled=(i == st.session_state.film_page),
                    on_click=set_page,
                    args=(i,)
                )
            
            st.button('➡️',key='next_top', disabled=(st.session_state.film_page == total_pages), on_click=set_page, args=(st.session_state.film_page+1,))
        with st.container(horizontal=True):
            if st.button('First Page', width='stretch', disabled=(st.session_state.film_page == 1), on_click=set_page, args=(1,)):
                st.session_state.scroll_to_here = True
                st.rerun()
            if st.button('Last Page', width='stretch', disabled=(st.session_state.film_page == total_pages), on_click=set_page, args=(total_pages,)):
                st.session_state.scroll_to_here = True
                st.rerun()
    st.markdown("---")
    
    filtered_df_data = filtered_df.copy()
    filtered_df_data = filtered_df_data.drop(columns=['filtered_date', 'release_date'], errors='ignore')
    
    page = st.session_state.film_page
    
    start_idx = (page - 1) * items_per_page
    end_idx = min(start_idx + items_per_page, len(filtered_df))
    
    st.caption(f"Showing {start_idx+1}-{end_idx} from {len(filtered_df)} films")
    
    rows_to_display = filtered_df.iloc[start_idx:end_idx] #[8,15]

    with st.container(horizontal=True, horizontal_alignment='center'):
        for i in range(0, len(rows_to_display)):
            actress = rows_to_display.iloc[i]
            real_index = rows_to_display.index[i]
            display_single_card('main', img_card_height, img_card_width, actress, real_index, filtered_df_data, i, start_idx)
    st.markdown('---')
    st.markdown(
        f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Page {st.session_state.film_page}</div>",
        unsafe_allow_html=True
    )
    if total_pages <= 6:
        with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
            for i in range(1, total_pages + 1):
                st.button(
                    str(i),
                    key=f'page_bottom_{i}',
                    disabled=(i == st.session_state.film_page),
                    on_click=set_page,
                    args=(i,)
                )
    else:
        with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
            st.button('⬅️',key='previous_bottom', disabled=(st.session_state.film_page == 1), on_click=set_page, args=(st.session_state.film_page-1,))
            
            start_page = max(1, st.session_state.film_page - 1)  
            end_page = min(total_pages, st.session_state.film_page + 2)  
            
            pages_to_show = range(start_page, end_page + 1)
            
            if len(pages_to_show) < 4:
                if start_page == 1:
                    pages_to_show = range(1, min(5, total_pages + 1))
                else:
                    pages_to_show = range(max(1, total_pages - 3), total_pages + 1)
            
            for i in pages_to_show:
                st.button(
                    str(i),
                    key=f'page_bottom_{i}',
                    disabled=(i == st.session_state.film_page),
                    on_click=set_page,
                    args=(i,)
                )
            st.button('➡️', key='next_bottom', disabled=(st.session_state.film_page == total_pages), on_click=set_page, args=(st.session_state.film_page+1,))
    st.markdown('---')
    actress_df = st.session_state.actress_df.copy()
    if 'random_actress' not in st.session_state:
        st.session_state.random_actress = None
        filtered_actress = actress_df[(actress_df['Review']!='Not Checked') & (actress_df['Review']!='Drop')]
        st.session_state.random_actress = filtered_actress.sample(n=8)
    
    random_df = st.session_state.random_actress.copy()
    st.markdown(
        f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Actress Recommendation</div>",
        unsafe_allow_html=True
    )
    with st.container(horizontal=True, horizontal_alignment='center'):
        for idx in random_df.index:
            with st.container(width=actress_width, key=f'bottom_actress_recommendation_{idx}'):
                # Display image as circle using HTML
                st.markdown(f"""
                    <div style="
                        width: {actress_width}px;
                        height: {actress_width}px;
                        border-radius: 50%;
                        overflow: hidden;
                        display: flex;
                        justify-content: center;
                        align-items: center;
                        margin: 0 auto 8px auto;
                        background: white;
                    ">
                        <img src="{random_df['Picture'][idx]}" 
                            style="
                                width: 100%;
                                height: 100%;
                                object-fit: cover;
                            ">
                    </div>
                """, unsafe_allow_html=True)
                
                # Button
                if st.button(random_df['Name (Alphabet)'][idx], width='stretch', type='tertiary', key=f"{random_df['Name (Alphabet)'][idx]}_{idx}", on_click=reset_page):
                    st.session_state.search_text = random_df['Name (Alphabet)'][idx]
                    st.session_state.set_search = True
                    st.session_state.scroll_to_top = True
                    st.rerun()
    st.markdown('---')
    st.markdown(
        f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Film Recommendation</div>",
        unsafe_allow_html=True
    )
    if 'random_film' not in st.session_state:
        filtered_film = df.copy()
        st.session_state.random_film = filtered_film.sample(n=6)
    random_film = st.session_state.random_film
    with st.container(horizontal=True, horizontal_alignment='center'):
        for i in range(len(random_film)):
            actress = random_film.iloc[i]
            real_index = random_film.index[i] 
            display_single_card('recommend', img_card_height, img_card_width, actress, real_index, random_film, i, 0)
    st.markdown('---')

STATUS_COLORS = {
    'Decent': '#4CAF50',
    'Not Watched': '#F44336',
    'Bad': '#E67E22',
    'Goat': '#9b59b6',
}

CARD_CSS = """
<style>
.fc-score{
    position:absolute; top:8px; left:8px;
    width:28px; height:28px;
    display:flex; align-items:center; justify-content:center;
    border-radius:50%;
    background:rgba(0,0,0,.45);
    backdrop-filter:blur(4px);
    color:#fff; font-size:11px; font-weight:700; line-height:1;
}
.fc-score::before{
    content:""; position:absolute; inset:0; border-radius:50%;
    background:conic-gradient(var(--c) var(--p), rgba(255,255,255,.3) 0);
    -webkit-mask:radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 3px));
    mask:radial-gradient(farthest-side, transparent calc(100% - 3px), #000 calc(100% - 3px));
}
.fc-score span{ position:relative; }

.fc-card {
    position: relative;
    overflow: hidden;
    border-radius: 14px;
    background: #1a1a1a;
    box-shadow: 0 4px 14px rgba(0,0,0,.25);
    transition: transform .2s ease, box-shadow .2s ease;
    margin-bottom: 10px;
}

.fc-card img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center;
    display: block;
    transition: transform .35s ease;
}
.fc-overlay {
    position: absolute;
    left: 0; right: 0; bottom: 0;
    padding: 10px 10px 12px;
    background: linear-gradient(to top, rgba(0,0,0,.88) 0%, rgba(0,0,0,.55) 55%, transparent 100%);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
}
.fc-code {
    color: #fff;
    padding: 2px 12px;
    border-radius: 12px;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: .5px;
}
.fc-date {
    color: rgba(255,255,255,.75);
    font-size: 11px;
    transform: translateY(7px);
}
.fc-tag {
    position: absolute;
    top: 8px; right: 8px;
    width: 28px; height: 28px;
    display: flex; align-items: center; justify-content: center;
    border-radius: 50%;
    background: rgba(0,0,0,.45);
    backdrop-filter: blur(4px);
    font-size: 14px;
}
.fc-bar {
    position: absolute;
    left: 0; right: 0; bottom: 0;
    height: 4px;
}
</style>
"""

def format_release_date(value):
    if pd.isna(value) or value == '?':
        return '?' if value == '?' else 'Unknown'
    try:
        return datetime.strptime(value, '%d/%m/%Y').strftime('%b %d, %Y')
    except ValueError:
        return str(value)


def build_card_html(actress, img_card_height, img_card_width):
    release_date = format_release_date(actress['Release Date'])

    # tag badge (pojok kanan atas)
    tags = actress['Tags']
    tag_html = ''
    if 'Downloaded' in tags:
        tag_html = '<div class="fc-tag">📥</div>'
    elif 'Want to Watch' in tags:
        tag_html = '<div class="fc-tag">👁️</div>'

    # skor (pojok kiri atas), warna mengikuti tier
    score_html = ''
    if st.session_state.show_score:
        parsed = parse_score(actress['Score'])
        if parsed:
            scene, story, acting = parsed
            nilai = int(hitung_skor(acting, scene, story) + 0.5)
            color = WARNA.get(actress['Info'], WARNA['Unrated'])
            score_html = (
                f'<div class="fc-score" style="--p:{nilai * 3.6}deg;--c:{color};">'
                f'<span>{nilai if actress["Info"] != "Not Watched" else "--"}</span></div>'
            )

    return (
        f'<div class="fc-card" style="width:{img_card_width}px;height:{img_card_height}px;">'
        f'<img src="{actress["Picture"]}">'
        f'{score_html}'
        f'{tag_html}'
        f'<div class="fc-overlay">'
        f'<span class="fc-date">{release_date}</span>'
        f'</div>'
        f'</div>'
    )


def display_single_card(keys, img_card_height, img_card_width, actress, card_id, filtered_df, i, start_idx):
    """Menampilkan single card untuk satu aktris"""

    card_html = build_card_html(actress, img_card_height, img_card_width)
    status_color = STATUS_COLORS.get(actress['Info'], '#3498db')
    if actress['A-Detector'] == 1:
        code_bg = f'linear-gradient(90deg, {status_color}, #FFD700)'
    else:
        code_bg = status_color
    with st.container(width=img_card_width):
        st.markdown(CARD_CSS + card_html, unsafe_allow_html=True)

        if st.session_state.a_pass == st.secrets.indicators.USER_1_DEL_PASS:
            prefix = 'del_film_' if keys == 'main' else 'rec_del_film_'
            if st.checkbox('Delete', key=f'{prefix}{card_id}', value=card_id in st.session_state.del_index):
                if card_id not in st.session_state.del_index:
                    st.session_state.del_index.append(int(card_id))

        btn_prefix = 'view_film_' if keys == 'main' else 'recommend_film_'
        btn_key = f'{btn_prefix}{card_id}'

        st.html(f"""
        <style>
        .st-key-{btn_key} button {{
            background: {code_bg};
            border: none;
            color: #fff;
            font-weight: 600;
            transition: filter .15s, transform .15s;
            margin-bottom: 10px;
        }}
        .st-key-{btn_key} button p {{ color: #fff; }}
        .st-key-{btn_key} button:hover {{
            filter: brightness(1.12);
            transform: translateY(-1px);
            color: #fff;
        }}
        .st-key-{btn_key} button:active {{
            filter: brightness(.95);
            color: #fff;
        }}
        </style>
        """)

        if st.button(actress['Code'], key=btn_key, width='stretch', type='secondary'):
            st.session_state.viewing_film_index = card_id
            st.session_state.filtered_film_data = filtered_df
            st.session_state.filtered_data_position = start_idx + i
            st.session_state.editing_film_index = None
            st.rerun()

def reset_calender_page():
    """Reset halaman ke 1"""
    st.session_state.calender_page = 1

def set_calender_flag(index):
    edit_flag = st.session_state.get(f'{index}_pills')
    
    if edit_flag == '🟢 P':
        edit_flag = 'Pass'
    elif edit_flag == '🔴 D':
        edit_flag = 'Drop'
    elif edit_flag == '🟡 U':
        edit_flag = 'Unsure'
    else:
        edit_flag = 'Not Checked'
    st.toast(f"{st.session_state.calender_data.at[index, 'Code']} Flag changed to {edit_flag}")
    st.session_state.calender_data.at[index, 'Flag'] = edit_flag
    row = index+2
    calendar_worksheet().update(f'F{row}:F{row}', [[edit_flag]])

def set_calender_a(index):
    st.toast(f"✨️ {st.session_state.calender_data.at[index, 'Code']} A-Detector Flag changed to {st.session_state.get(f'{index}_a_toggle')}")
    st.session_state.calender_data.at[index, 'A-Detector'] = st.session_state.get(f'{index}_a_toggle')
    row = index+2
    calendar_worksheet().update(f'G{row}:G{row}', [[st.session_state.get(f'{index}_a_toggle')]])

def set_calender_debut(index):
    st.toast(f"🆕 {st.session_state.calender_data.at[index, 'Code']} Debut Flag changed to {st.session_state.get(f'{index}_debut_toggle')}")
    st.session_state.calender_data.at[index, 'is_Debut'] = st.session_state.get(f'{index}_debut_toggle')
    row = index+2
    calendar_worksheet().update(f'H{row}:H{row}', [[st.session_state.get(f'{index}_debut_toggle')]])

def set_calender_wtw(index):
    st.toast(f"👁️ {st.session_state.calender_data.at[index, 'Code']} WtW Flag changed to {st.session_state.get(f'{index}_wtw_toggle')}")
    st.session_state.calender_data.at[index, 'is_WantToWatch'] = st.session_state.get(f'{index}_wtw_toggle')
    row = index+2
    calendar_worksheet().update(f'I{row}:I{row}', [[st.session_state.get(f'{index}_wtw_toggle')]])

def display_film_calender(df):
    if 'search_cal_filter' not in st.session_state:
        st.session_state.search_cal_filter = ''
    if 'flag_cal_filter' not in st.session_state:
        st.session_state.flag_cal_filter = 'All'
    if 'scroll_to_date' not in st.session_state:
        st.session_state.scroll_to_date = False
    if 'calender_data' not in st.session_state:
        calender_data = calendar_worksheet().get_all_values()
        calender_df = pd.DataFrame(calender_data[1:], columns=calender_data[0])
        calender_df = values_handling(calender_df, "calender")
        st.session_state.calender_data = calender_df
    
    if 'calender_page' not in st.session_state:
        st.session_state.calender_page = 1
    
    if 'width_option' not in st.session_state:
        st.session_state.width_option = 'Device 1'
    
    if 'edit_mode' not in st.session_state:
        st.session_state.edit_mode = False

    if st.session_state.width_option == 'Device 1':
        image_width = 181
        btn_width = 40
        btn_height = 45
        date_size = 14
        film_size = 9
    else:
        image_width = 168
        btn_width = 36
        btn_height = 35
        date_size = 10
        film_size = 6.7
    
    if 'selected_date' not in st.session_state:
        st.session_state.selected_date = date.today()
    if 'show_date' not in st.session_state:
        st.session_state.show_date = date.today()
    if 'date_clicked' not in st.session_state:
        st.session_state.date_clicked = False
    
    if st.session_state.get('calender_search_reset', False):
        st.session_state.calender_search_reset = False
        st.session_state.calender_search_bar = ''

    calender_df = st.session_state.calender_data

    filtered_df = calender_df.copy()

    with st.container(horizontal=True, vertical_alignment='bottom'):
        calender_search = st.text_input("🔍 Search (Actress Name / Code):", 
                                placeholder="Name or Code...", 
                                key='calender_search_bar', on_change=reset_page)
        if st.button('Clear', on_click=reset_calender_page):
            st.session_state.calender_search_reset = True
            st.rerun()
        
    filtered_df['filtered_date'] = pd.to_datetime(
        filtered_df['Month'],
        format='%d/%m/%Y',
        errors='coerce'
    )
    selected_flag = st.selectbox('Flag', options=['🔵 All', '🟢 Pass','🔴 Drop', '⚪️ Not Checked', '🟡 Unsure'], width='stretch', on_change=reset_calender_page, key='calender_flag')
    selected_flag = selected_flag.split(" ",1)[1]
    if selected_flag != 'All':
        filtered_df = filtered_df[filtered_df['Flag'] == selected_flag]
    
    def set_month_year(p):
        st.session_state.selected_date = p
        st.session_state.calender_month = p.month
        st.session_state.calender_year = p.year
    def set_date(p):
        st.session_state.show_date = p
        st.session_state.calender_page = 1

    today_date = st.session_state.selected_date
    today_month = today_date.month
    today_year = today_date.year

    calender_month = today_month
    calender_year = today_year
    if calender_month and calender_year:
        dates = date(calender_year, calender_month,1)
        day_name = dates.replace(day=1).strftime("%a")
        day_month = pd.to_datetime(dates).days_in_month

        if day_name == 'Sun':
            index= 0
        elif day_name == 'Mon':
            index = 1
        elif day_name == 'Tue':
            index = 2
        elif day_name == 'Wed':
            index = 3
        elif day_name == 'Thu':
            index = 4
        elif day_name == 'Fri':
            index = 5
        elif day_name == 'Sat':
            index = 6
    
    if st.session_state.scroll_to_date:
        scroll_to_here(0,key='here')  # Scroll to the top of the page
        st.session_state.scroll_to_date = False
    st.markdown('---')
    with st.container(horizontal=True, width='stretch'):
        st.button('⬅️ Previous', width='stretch', on_click=set_month_year, args=(st.session_state.selected_date - relativedelta(months=1),))
        st.button('➡️ Next', width='stretch', on_click=set_month_year, args=(st.session_state.selected_date + relativedelta(months=1),))
    st.markdown(f"<h1 style='text-align: center; margin-bottom: 30px;'>{dates.strftime('%B')} {calender_year}</h1>", unsafe_allow_html=True)
    with st.container(horizontal_alignment='center'):
        with st.container(horizontal=True, width='stretch'):
            st.button('Sun', type='tertiary', width=btn_width)
            st.button('Mon', type='tertiary', width=btn_width)
            st.button('Tue', type='tertiary', width=btn_width)
            st.button('Wed', type='tertiary', width=btn_width)
            st.button('Thu', type='tertiary', width=btn_width)
            st.button('Fri', type='tertiary', width=btn_width)
            st.button('Sat', type='tertiary', width=btn_width)

        with st.container(horizontal=True, width='stretch'):
            if index != 0:
                for i in range(index):
                    st.button(' ', width=btn_width, key=f'blank_{i}', type='tertiary', disabled=True)

            for i in range(1 ,day_month+1):
                selected_date = date(calender_year, calender_month, i)
                if len(filtered_df[filtered_df['filtered_date'].dt.date == selected_date]) > 0:
                    film_date = len(filtered_df[filtered_df["filtered_date"].dt.date == selected_date])
                    if selected_date == st.session_state.show_date:
                        if st.button(f'{str(i)} \\\n:gray[{film_date}]', width=btn_width, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),), type='primary', wrap=True):
                            st.session_state.date_clicked = True
                    else:
                        if st.button(f'{str(i)}\\\n:red[{film_date}]', width=btn_width, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),), wrap=True):
                            st.session_state.date_clicked = True
                else:
                    st.button(str(i), width=btn_width, disabled=True, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),))
            for i in range(1 ,day_month+1):
                st.markdown(f"""<style>
                span.stMarkdownColoredText {{
                    font-size: {film_size}px !important;
                }}
                .st-key-calender_dates_{i} p {{
                    font-size:{date_size}px !important;
                    height: {btn_height}px;
                }}
                </style>""", unsafe_allow_html=True)
                
    if calender_search:
        calender_search = calender_search.split(' ')
        mask = filtered_df.apply(
            lambda row: all(
                word.lower() in str(row['Code']).lower()
                for word in calender_search
            ),
            axis=1
        )
        filtered_df = filtered_df[mask].copy()

    if st.session_state.search_cal_filter == [] and calender_search != '':
        st.session_state.search_cal_filter = calender_search
        st.session_state.filter_pop = True
    elif st.session_state.search_cal_filter != [] and calender_search != st.session_state.search_cal_filter:
        st.session_state.search_cal_filter = calender_search
        st.session_state.filter_pop = True

    if st.session_state.flag_cal_filter == 'All' and selected_flag != 'All':
        st.session_state.flag_cal_filter = selected_flag
        st.session_state.filter_pop = True
    elif st.session_state.flag_cal_filter != 'All' and selected_flag != st.session_state.flag_cal_filter:
        st.session_state.flag_cal_filter = selected_flag
        st.session_state.filter_pop = True

    if st.session_state.filter_pop:
        st.toast(f'{len(filtered_df)} films found!')
        st.session_state.filter_pop = False
    
    if st.session_state.date_clicked:
        filtered_df = filtered_df[filtered_df['filtered_date'].dt.date == st.session_state.show_date]
        with st.container(horizontal=True, vertical_alignment='bottom'):
            with st.container(width='content'):
                st.write(f'Filter by date : {st.session_state.show_date.strftime("%d %B %Y")}')

    def set_all_drop():
        calender_df.loc[calender_df['Flag'] == 'Not Checked', 'Flag'] = 'Drop'
        st.session_state.calender_data = calender_df
        batch_data = [
            {
                "range": f"F{row+2}",
                "values": [['Drop']]
            }
            for row in calender_df[calender_df['Flag'] == 'Not Checked'].index.to_list()
        ]
        calendar_worksheet().batch_update(batch_data)
        st.toast('✅ Succesfully drop all not checked data!')
        time.sleep(.5)
    
    def set_unset_clicked():
        st.session_state.date_clicked = False
        st.toast('✅ Succesfully unclicked date!')
        time.sleep(.5)
    
    def set_this_drop(filtered_df, filter):
        filtered_df = calender_df.copy()
        filtered_df['filtered_date'] = pd.to_datetime(
                    filtered_df['Month'],
                    format='%d/%m/%Y',
                    errors='coerce'
                )

        if filter == 'Month':
            filtered_df = filtered_df[
                    (filtered_df['filtered_date'].dt.month == calender_month) &
                    (filtered_df['filtered_date'].dt.year == calender_year) &
                    (~filtered_df['Flag'].isin(['Pass', 'Unsure', 'Drop']))
                    ]
        elif filter == 'Date':
            filtered_df = filtered_df[
                    (filtered_df['filtered_date'].dt.date == st.session_state.show_date) &
                    (~filtered_df['Flag'].isin(['Pass', 'Unsure', 'Drop']))
                    ]
            
        index = filtered_df.index.to_list()
        calender_df_copy = calender_df.copy()
        calender_df_copy.loc[index, 'Flag'] = 'Drop'
        st.session_state.calender_data = calender_df_copy
        batch_data = [
            {
                "range": f"F{row+2}",
                "values": [['Drop']]
            }
            for row in index
        ]

        calendar_worksheet().batch_update(batch_data)
        st.toast('✅ Succesfully drop this months not checked data!')
        time.sleep(.5)
        st.rerun()
    
    def set_match():
        calender_df.loc[calender_df['Code'].isin(df['Code'].values), 'Flag'] = 'Pass'
        start_row = 2
        end_row = start_row + len(calender_df)
        calendar_worksheet().update(f'A{start_row}:H{end_row}', calender_df.values.tolist())
        st.session_state.calender_data = calender_df
        st.toast('✅ Succesfully match data!')
        time.sleep(.5)
    
    def set_sent_data():
        pass_data = calender_df[calender_df['Flag'] == 'Pass']
        pass_data['A-Detector'].map({
            1 : True,
            0 : False,
            'TRUE': True,
            'FALSE' : False,
            '1' : True,
            '0' : False
        })
        new_rows = []
        for i in range(len(pass_data)):
            data = pass_data.iloc[i]
            if '-HZGD' in data['Code']:
                data['Code'] = data['Code'][1:]
            
            if data['is_Debut'] == True and data['is_WantToWatch'] == True:
                tags = 'AV Debut, Want to Watch'
            elif data['is_Debut'] == True:
                tags = 'AV Debut'
            elif data['is_WantToWatch'] == True:
                tags = 'Want to Watch'
            else:
                tags = 'No Tags'
            
            if not data['Picture'] is None:
                pic = data['Picture']
            else:
                pic = st.secrets.indicators.PLACEHOLDER_IMG_POSTER

            today = pd.to_datetime(date.today())

            if datetime.strptime(data['Month'], '%d/%m/%Y') <= today:
                status = 1
            else:
                status = 0


            if data['Code'] not in df['Code'].values:
                new_rows.append([
                    'Not Listed',
                    data['Code'],
                    data['Title'],
                    data['Month'],
                    pic,
                    tags,
                    'Not Watched',
                    status,
                    data['Link'],
                    '--',
                    bool(data['A-Detector']),
                    '0/0/0'
                ])
        
        new_row_df = pd.DataFrame(new_rows, columns=df.columns)
        final_df = pd.concat([df,new_row_df], ignore_index=True)
        film_worksheet().append_rows(new_rows)
        st.session_state.film_df = final_df
        st.toast('✅ Succesfully sent data to database!')
        time.sleep(.5)        

    if st.toggle('Drop this month'):  
        if st.button(f'Drop this month -- {dates.strftime("%B").upper()}', width='stretch', type='primary'):
            set_this_drop(filtered_df, 'Month')
    if st.button(f'Drop this date -- {st.session_state.show_date.strftime("%d %B %Y").upper()}', width='stretch', type='primary'):
        set_this_drop(filtered_df, 'Date')
    with st.container(horizontal=True):
        # st.button('Drop All', on_click=set_all_drop, width='stretch')
        st.button('Match', on_click=set_match, width='stretch')
        st.button('Reset Clicked', on_click=set_unset_clicked, width='stretch')
    
    st.subheader('Sent "Pass" to database?')
    st.button('Send ⏭️', on_click=set_sent_data, width='stretch')
    if st.session_state.scroll_to_here:
        scroll_to_here(0,key='here')  # Scroll to the top of the page
        st.session_state.scroll_to_here = False
    
    st.markdown('---')
    
    total_calender_pages = max(1, (len(filtered_df) + 60 - 1) // 60)

    def set_calender_page(p):
        st.session_state.calender_page = p
    
    if not filtered_df.empty:
        st.markdown(
            f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Page {st.session_state.calender_page}</div>",
            unsafe_allow_html=True
        )

        if total_calender_pages <= 6:
            with st.container(key='page_button', horizontal=True, horizontal_alignment='center'):
                for i in range(1, total_calender_pages + 1):
                    if st.button(
                        str(i),
                        key=f'page_top_{i}',
                        disabled=(i == st.session_state.calender_page),
                        on_click=set_calender_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
        else:
            with st.container(key='page_button_top', horizontal=True, horizontal_alignment='center'):
                if st.button('⬅️',key='previous_top', disabled=(st.session_state.calender_page == 1), on_click=set_calender_page, args=(st.session_state.calender_page-1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                
                start_page = max(1, st.session_state.calender_page - 1)  
                end_page = min(total_calender_pages, st.session_state.calender_page + 2)  
                
                pages_to_show = range(start_page, end_page + 1)
                
                if len(pages_to_show) < 4:
                    if start_page == 1:
                        pages_to_show = range(1, min(5, total_calender_pages + 1))
                    else:
                        pages_to_show = range(max(1, total_calender_pages - 3), total_calender_pages + 1)
                
                for i in pages_to_show:
                    if st.button(
                        str(i),
                        key=f'page_top_{i}',
                        disabled=(i == st.session_state.calender_page),
                        on_click=set_calender_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
                
                if st.button('➡️',key='next_top', disabled=(st.session_state.calender_page == total_calender_pages), on_click=set_calender_page, args=(st.session_state.calender_page+1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()

            with st.container(horizontal=True):
                if st.button('First Page', width='stretch', disabled=(st.session_state.calender_page == 1), on_click=set_calender_page, args=(1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                if st.button('Last Page', width='stretch', disabled=(st.session_state.calender_page == total_calender_pages), on_click=set_calender_page, args=(total_calender_pages,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                
        page = st.session_state.calender_page
        
        start_idx = (page - 1) * 60 
        end_idx = min(start_idx + 60, len(filtered_df)) 
        st.markdown("---")
        st.caption(f"Showing {start_idx+1}-{end_idx} from {len(filtered_df)} films")
        
        rows_to_display = filtered_df.iloc[start_idx:end_idx] 

        with st.container(horizontal=True, horizontal_alignment='center'):
            for i in range(len(rows_to_display)):
                with st.container(width=image_width, horizontal_alignment='center'):
                    film = rows_to_display.iloc[i]
                    real_index = rows_to_display.index[i]

                    if film['Flag'] == 'Not Checked':
                        flag_idx = '⚪️ ?'
                    elif film['Flag'] == 'Drop':
                        flag_idx = '🔴 D'
                    elif film['Flag'] == 'Unsure':
                        flag_idx = '🟡 U'
                    else:
                        flag_idx = '🟢 P'
                    if 'null' in film['Picture']:
                        url = st.secrets.indicators.PLACEHOLDER_IMG_POSTER
                    else:
                        url = film['Picture']
                    
                    st.image(url, caption=film['Code'], width=image_width)
                    with st.container(horizontal=True):
                        st.toggle('✨', key=f'{real_index}_a_toggle', value=film['A-Detector'], on_change=set_calender_a, args=(real_index,))
                        st.toggle('🆕', key=f'{real_index}_debut_toggle', value=film['is_Debut'], on_change=set_calender_debut, args=(real_index,))
                        st.toggle('👁️', key=f'{real_index}_wtw_toggle', value=film['is_WantToWatch'], on_change=set_calender_wtw, args=(real_index,))
                    # st.radio('Flag', options=['🟢 P','🔴 D','⚪️ ?', '🟡 U'], index=flag_idx, key=f'{real_index}_radio', horizontal=True, on_change=set_calender_flag, args=(real_index,))
                    st.pills('Flag', options=['🟢 P','🔴 D','⚪️ ?', '🟡 U'], default=flag_idx, key=f'{real_index}_pills', on_change=set_calender_flag, args=(real_index,))
                    st.markdown("""
                    <style>
                    [class*="st-key-"][class*="_pills"] button {
                        min-width: 80px;
                        justify-content: center;

                        /* state terpilih, warna sesuai urutan opsi */
                        [class*="st-key-"][class*="_pills"] button[data-variant="pills"][data-selected="true"]:nth-child(1) {
                            border-color: #2ecc71 !important;
                            background-color: rgba(46, 204, 113, 0.15) !important;
                        }
                        [class*="st-key-"][class*="_pills"] button[data-variant="pills"][data-selected="true"]:nth-child(2) {
                            border-color: #e74c3c !important;
                            background-color: rgba(231, 76, 60, 0.15) !important;
                        }
                        [class*="st-key-"][class*="_pills"] button[data-variant="pills"][data-selected="true"]:nth-child(3) {
                            border-color: #9e9e9e !important;
                            background-color: rgba(158, 158, 158, 0.15) !important;
                        }
                        [class*="st-key-"][class*="_pills"] button[data-variant="pills"][data-selected="true"]:nth-child(4) {
                            border-color: #f1c40f !important;
                            background-color: rgba(241, 196, 15, 0.15) !important;
                        }
                    }
                    </style>
                    """, unsafe_allow_html=True)
                    st.link_button('Preview', film['Link'], width='stretch', type='primary')
                    st.markdown('---')
        st.markdown('---')
        if total_calender_pages <= 6:
            with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
                for i in range(1, total_calender_pages + 1):
                    if st.button(
                        str(i),
                        key=f'page_bottom_{i}',
                        disabled=(i == st.session_state.calender_page),
                        on_click=set_calender_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
        else:
            with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
                if st.button('⬅️',key='previous_bottom', disabled=(st.session_state.calender_page == 1), on_click=set_calender_page, args=(st.session_state.calender_page-1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                
                start_page = max(1, st.session_state.calender_page - 1)  
                end_page = min(total_calender_pages, st.session_state.calender_page + 2)  
                
                pages_to_show = range(start_page, end_page + 1)
                
                if len(pages_to_show) < 4:
                    if start_page == 1:
                        pages_to_show = range(1, min(5, total_calender_pages + 1))
                    else:
                        pages_to_show = range(max(1, total_calender_pages - 3), total_calender_pages + 1)
                
                for i in pages_to_show:
                    if st.button(
                        str(i),
                        key=f'page_bottom_{i}',
                        disabled=(i == st.session_state.calender_page),
                        on_click=set_calender_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
                
                if st.button('➡️',key='next_bottom', disabled=(st.session_state.calender_page == total_calender_pages), on_click=set_calender_page, args=(st.session_state.calender_page+1,)):
                    st.session_state.scroll_to_here = True    
                    st.rerun()             
    else:
        st.info('No film match the filter')
    if st.button('⬆️ Back to top', width='stretch'):
        st.session_state.scroll_to_date = True  
        st.rerun()                 

def set_prev_pic(pic, total):
    if pic < total and pic >=0:
        st.session_state.prev_pic = pic

def reset_page():
    """Reset halaman ke 1"""
    st.session_state.film_page = 1

def reset_page_actress():
    """Reset halaman ke 1"""
    st.session_state.actress_page = 1

def uncheck_all():
    st.session_state.actress_page = 1
    st.session_state.show_review_not_checked = False
    st.session_state.show_review_s = False
    st.session_state.show_review_a = False
    st.session_state.show_review_b = False
    st.session_state.show_review_c = False
    st.session_state.show_review_d = False
    st.session_state.show_review_e = False
    st.session_state.show_review_f = False
    st.session_state.show_review_drop = False

def check_all():
    st.session_state.actress_page = 1
    st.session_state.show_review_not_checked = True
    st.session_state.show_review_s = True
    st.session_state.show_review_a = True
    st.session_state.show_review_b = True
    st.session_state.show_review_c = True
    st.session_state.show_review_d = True
    st.session_state.show_review_e = True
    st.session_state.show_review_f = True
    st.session_state.show_review_drop = True

def reset_check():
    st.session_state.actress_page = 1
    st.session_state.show_review_not_checked = False
    st.session_state.show_review_s = True
    st.session_state.show_review_a = True
    st.session_state.show_review_b = True
    st.session_state.show_review_c = True
    st.session_state.show_review_d = True
    st.session_state.show_review_e = True
    st.session_state.show_review_f = True
    st.session_state.show_review_drop = False

def close_dialog():
    st.session_state.scrap_dialog = False
    st.session_state.viewing_film_index = None
    st.session_state.editing_film_index = None
    st.session_state.first_load_a = True
    st.session_state.quick_del_dialog = False
    st.session_state.simple_edit = False

# --- FUNGSI ALTERNATIF: Grid Layout tanpa Pagination ---
def display_film_grid(df, tag_df):
    """
    Menampilkan semua card sekaligus dalam grid
    """
    actress_df = init_dataframe_actress()
    ACTRESS_OPTS = ['All', 'Many', 'Not Listed'] + sorted(
        actress_df['Name (Alphabet)']
        .dropna()
        .unique()
        .tolist()
    )

    TAGS_OPTS = sorted(
        tag_df['Tags']
        .dropna()
        .unique()
        .tolist()
    )

    if 'film_page' not in st.session_state:
        st.session_state.film_page = 1
    if 'width_option' not in st.session_state:
        st.session_state.width_option = 'Device 1'
    if 'selected_date' not in st.session_state:
        st.session_state.selected_date = date.today()
    if 'show_date' not in st.session_state:
        st.session_state.show_date = date.today()
    if 'date_clicked' not in st.session_state:
        st.session_state.date_clicked = False
    
    if st.session_state.width_option == 'Device 1':
        btn_width = 40
        btn_height = 45
        date_size = 14
        film_size = 9
    else:
        btn_width = 36
        btn_height = 35
        date_size = 10
        film_size = 7
    
    def set_month_year(p):
        st.session_state.selected_date = p
        st.session_state.calender_month = p.month
        st.session_state.calender_year = p.year
    def set_date(p):
        st.session_state.show_date = p
        st.session_state.calender_page = 1
    
    st.markdown(
        """
        <style>
        [class*="st-key-film_edit_"] p {
            font-size: 13px !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    if st.session_state.get('set_tag', False):
        st.session_state.set_tag = False
        st.session_state.tag_bar = st.session_state.tag_text

    if st.session_state.get('set_search', False):
        st.session_state.set_search = False
        st.session_state.search_bar = st.session_state.search_text
        st.session_state.search_text = ''
        st.session_state.search_by = 'Actress'

    if st.session_state.width_option == 'Device 1':
        image_width = 115
        image_heigth = 164
        actress_width = 81
    else:
        image_width = 106
        image_heigth = 151
        actress_width = 76
    with st.sidebar:
        with st.container(horizontal=True):
            filters = st.radio(
                    "Type :",
                    ["🔴 Not Watched", "🟢 Watched"],
                    horizontal=True,
                    on_change=reset_page,
                    width='content'
                ).split(' ',1)[1]
            
            search_by = st.radio(
                'Search By :', 
                options=['Code', 'Actress', 'Title'], 
                key='search_by', 
                width='content', 
                horizontal=True, 
                on_change=reset_search_by
            )
                

        # Filter data dan simpan index asli
        if filters == 'Watched':
            filtered_df = df[df['Info'] != 'Not Watched'].copy()
            filtered_df['badge_icon'] = filtered_df['Info'].map({
                'Decent': '🟢',
                'Great': '🔵',
                'Goat': '🟣',
                'Bad': '🟠'
            }).fillna('⚪')
            filtered_df['badge_color'] = filtered_df['Info'].map({
                'Watched': 'green',
                'Great': 'blue',
                'Goat': 'violet',
                'Bad': 'orange'
            }).fillna('⚪')
        elif filters == 'Not Watched':
            filtered_df = df[df['Info'] == 'Not Watched'].copy()
            filtered_df['is_release'] = filtered_df['Release Status'].map({
                1: 'Released',
                0: 'Not Released'
            }).fillna('Unknown')
            filtered_df['badge_icon'] = filtered_df['Release Status'].map({
                1: '🟢',
                0: '🔴'
            }).fillna('⚪')
            filtered_df['badge_color'] = filtered_df['Release Status'].map({
                1: 'green',
                0: 'red'
            }).fillna('grey')

        with st.container(horizontal=True, vertical_alignment='bottom'):
            if st.session_state.search_by != 'Actress':
                search_name = st.text_input("🔍 Search (Actress Name / Code):", 
                                    placeholder="Name or Code...", 
                                    key='search_bar', on_change=reset_page)
            else:
                search_name = st.selectbox('🔍 Search Bar:', options=ACTRESS_OPTS, key='search_bar', on_change=reset_page)
            st.button('Clear', on_click=reset_search_by)

        with st.container(horizontal=True, vertical_alignment='bottom'):
            tags_filter = st.multiselect(
                "Tags:", 
                options=TAGS_OPTS, 
                on_change=reset_page,
                key='tag_bar')
            st.button('Clear', on_click=reset_tag, key='tag_clear')
        with st.container(horizontal=True):
            if 'Downloaded' not in tags_filter:
                if st.button(':green-background[:green[Downloaded]]', on_click=reset_page, key='tag_download', type='tertiary', width='content'):
                    tag_text = []
                    st.session_state.set_tag = True
                    tag_text.append('Downloaded')
                    st.session_state.tag_text = tag_text
                    st.rerun()
            if 'Want to Watch' not in tags_filter:
                if st.button(':yellow-background[:yellow[Want to Watch]]', on_click=reset_page, key='tag_wtw', type='tertiary', width='content'):
                    tag_text = []
                    st.session_state.set_tag = True
                    tag_text.append('Want to Watch')
                    st.session_state.tag_text = tag_text
                    st.rerun()
            if 'Western' not in tags_filter:
                if st.button(':blue-background[:blue[Western]]', on_click=reset_page, key='tag_west', type='tertiary', width='content'):
                    tag_text = []
                    st.session_state.set_tag = True
                    tag_text.append('Western')
                    st.session_state.tag_text = tag_text
                    st.rerun()
            
        sort_type = st.selectbox(
            'Sort Type', 
            options=['🗓️ Newest', '🗓️ Oldest', '🔤 (A-Z)', '🔤 (Z-A)'], 
            key='sort_type', 
            on_change=reset_page
        ).split(' ',1)[1]

        # Filter data
        if sort_type == '(A-Z)':
            filtered_df = filtered_df.sort_values(by='Code', ascending=True)

        elif sort_type == '(Z-A)':
            filtered_df = filtered_df.sort_values(by='Code', ascending=False)

        elif sort_type == 'Oldest':
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )
            filtered_df = filtered_df.sort_values(by='release_date', ascending=True)

        elif sort_type == 'Newest':
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )
            filtered_df = filtered_df.sort_values(by='release_date', ascending=False)
            
        with st.container(horizontal=True):
            st.toggle('Date filter', key='date_filter',on_change=reset_page)
            st.toggle('Released', key='date_release',on_change=reset_page)

        if st.session_state.date_filter:
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )
            select_date_type = st.selectbox('Date Search', options=['Date', 'Month/Year', 'Year'], key='date_type',width='stretch', on_change=reset_page)
           
            today_date = st.session_state.selected_date
            today_month = today_date.month
            today_year = today_date.year

            calender_month = today_month
            calender_year = today_year
            if calender_month and calender_year:
                dates = date(calender_year, calender_month,1)
                day_name = dates.replace(day=1).strftime("%a")
                day_month = pd.to_datetime(dates).days_in_month

                if day_name == 'Sun':
                    index= 0
                elif day_name == 'Mon':
                    index = 1
                elif day_name == 'Tue':
                    index = 2
                elif day_name == 'Wed':
                    index = 3
                elif day_name == 'Thu':
                    index = 4
                elif day_name == 'Fri':
                    index = 5
                elif day_name == 'Sat':
                    index = 6

            with st.container(horizontal=True, width='stretch'):
                st.button('⬅️ Previous', width='stretch', on_click=set_month_year, args=(st.session_state.selected_date - relativedelta(months=1),))
                st.button('➡️ Next', width='stretch', on_click=set_month_year, args=(st.session_state.selected_date + relativedelta(months=1),))
            st.markdown(f"<h1 style='text-align: center; margin-bottom: 30px;'>{dates.strftime('%B')} {calender_year}</h1>", unsafe_allow_html=True)
            with st.container(horizontal_alignment='center'):
                with st.container(horizontal=True, width='stretch'):
                    st.button('Sun', type='tertiary', width=btn_width)
                    st.button('Mon', type='tertiary', width=btn_width)
                    st.button('Tue', type='tertiary', width=btn_width)
                    st.button('Wed', type='tertiary', width=btn_width)
                    st.button('Thu', type='tertiary', width=btn_width)
                    st.button('Fri', type='tertiary', width=btn_width)
                    st.button('Sat', type='tertiary', width=btn_width)

                with st.container(horizontal=True, width='stretch'):
                    if index != 0:
                        for i in range(index):
                            st.button(' ', width=btn_width, key=f'blank_{i}', type='tertiary', disabled=True)

                    for i in range(1 ,day_month+1):
                        selected_date = date(calender_year, calender_month, i)
                        if len(filtered_df[filtered_df['release_date'].dt.date == selected_date]) > 0:
                            film_date = len(filtered_df[filtered_df["release_date"].dt.date == selected_date])
                            if selected_date == st.session_state.show_date:
                                if st.button(f'{str(i)} :gray[{film_date}]', width=btn_width, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),), type='primary'):
                                    st.session_state.date_clicked = True
                            else:
                                if st.button(f'{str(i)} :red[{film_date}]', width=btn_width, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),)):
                                    st.session_state.date_clicked = True
                        else:
                            st.button(str(i), width=btn_width, disabled=True, key=f'calender_dates_{i}', on_click=set_date, args=(date(calender_year, calender_month, i),))
                    for i in range(1 ,day_month+1):
                        st.markdown(f"""<style>
                        .st-key-calender_dates_{i} span.stMarkdownColoredText {{
                            font-size: {film_size}px !important;
                        }}
                        .st-key-calender_dates_{i} p {{
                            font-size:{date_size}px !important;
                            height: {btn_height}px;
                        }}
                        </style>""", unsafe_allow_html=True)
            
            if st.session_state.date_clicked and select_date_type == 'Date':
                if select_date_type == 'Date':
                    filtered_df = filtered_df[filtered_df['release_date'].dt.date == st.session_state.show_date]
                    with st.container(horizontal=True, vertical_alignment='bottom'):
                        with st.container(width='content'):
                            st.write(f'Filter by date : {st.session_state.show_date.strftime("%d %B %Y")} :green[({len(filtered_df)} Films)]')
            elif select_date_type == 'Month/Year':
                filtered_df = filtered_df[
                    (filtered_df['release_date'].dt.month == st.session_state.selected_date.month) &
                    (filtered_df['release_date'].dt.year == st.session_state.selected_date.year)
                ]
                with st.container(horizontal=True, vertical_alignment='bottom'):
                    with st.container(width='content'):
                        st.write(f'Filter by Month : {st.session_state.selected_date.strftime("%B %Y")} :green[({len(filtered_df)} Films)]')
            elif select_date_type == 'Year':
                filtered_df = filtered_df[
                        filtered_df['release_date'].dt.year == st.session_state.selected_date.year
                    ]
                st.write(f'Filter by Year : {st.session_state.selected_date.strftime("%B %Y")} :green[({len(filtered_df)} Films)]')
        
        if st.session_state.date_release:
            filtered_df['release_date'] = pd.to_datetime(
                filtered_df['Release Date'],
                format='%d/%m/%Y',
                errors='coerce'
            )
            filtered_df = filtered_df[filtered_df['release_date'].dt.date <= date.today()]


    if search_name:
        if search_by == 'Code':
            search_name = search_name.split(' ')
            search_name = '-'.join(search_name)
            mask = filtered_df['Code'].str.contains(search_name, case=False, na=False)
        elif search_by == 'Actress':
            if search_name != 'All':
                mask = filtered_df['Actress Name'].str.contains(search_name, case=False, na=False)
            else:
                mask = [True] * len(filtered_df)
        else:
            mask = filtered_df['Title'].str.contains(search_name, case=False, na=False)
        filtered_df = filtered_df[mask].copy()

    if tags_filter:
        filtered_df = filtered_df[
            filtered_df["Tags"].apply(
                lambda x: any(tag.strip() in tags_filter for tag in x.split(","))
            )
        ]
    
    total_pages = max(1, (len(filtered_df) + 30 - 1) // 30)

    def set_page(p):
        st.session_state.film_page = p
    
    filtered_df_data = filtered_df.copy()
    filtered_df_data = filtered_df_data.drop(columns=['original_index', 'badge_color', 'badge_icon', 'is_release', 'release_date', 'filtered_date'], errors='ignore')
    if st.session_state.scroll_to_here:
        scroll_to_here(0,key='here')  # Scroll to the top of the page
        st.session_state.scroll_to_here = False
    st.space('small')
    st.markdown('---')
    if not filtered_df.empty:
        st.markdown(
            f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Page {st.session_state.film_page}</div>",
            unsafe_allow_html=True
        )

        if total_pages <= 6:
            with st.container(key='page_button', horizontal=True, horizontal_alignment='center'):
                for i in range(1, total_pages + 1):
                    if st.button(
                        str(i),
                        key=f'page_top_{i}',
                        disabled=(i == st.session_state.film_page),
                        on_click=set_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
        else:
            with st.container(key='page_button_top', horizontal=True, horizontal_alignment='center'):
                if st.button('⬅️',key='previous_top', disabled=(st.session_state.film_page == 1), on_click=set_page, args=(st.session_state.film_page-1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                
                start_page = max(1, st.session_state.film_page - 1)  
                end_page = min(total_pages, st.session_state.film_page + 2)  
                
                pages_to_show = range(start_page, end_page + 1)
                
                if len(pages_to_show) < 4:
                    if start_page == 1:
                        pages_to_show = range(1, min(5, total_pages + 1))
                    else:
                        pages_to_show = range(max(1, total_pages - 3), total_pages + 1)
                
                for i in pages_to_show:
                    if st.button(
                        str(i),
                        key=f'page_top_{i}',
                        disabled=(i == st.session_state.film_page),
                        on_click=set_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
                
                if st.button('➡️',key='next_top', disabled=(st.session_state.film_page == total_pages), on_click=set_page, args=(st.session_state.film_page+1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()

            with st.container(horizontal=True):
                if st.button('First Page', width='stretch', disabled=(st.session_state.film_page == 1), on_click=set_page, args=(1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                if st.button('Last Page', width='stretch', disabled=(st.session_state.film_page == total_pages), on_click=set_page, args=(total_pages,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                
        page = st.session_state.film_page
        
        start_idx = (page - 1) * 30 
        end_idx = min(start_idx + 30, len(filtered_df)) 
        st.markdown("---")
        st.caption(f"Showing {start_idx+1}-{end_idx} from {len(filtered_df)} films")
        
        rows_to_display = filtered_df.iloc[start_idx:end_idx] 
        with st.container(horizontal=True, horizontal_alignment='center'):
            for i in range(0, len(rows_to_display)):
                with st.container(width=image_width):
                    if i < len(rows_to_display):
                        film = rows_to_display.iloc[i]
                        real_index = rows_to_display.index[i]

                        with st.container(horizontal_alignment='center', horizontal=True):
                            if film['A-Detector'] == 1:
                                film['badge_color'] = 'yellow'
                            
                            if film['Release Date'] == '?':
                                release = '?'
                            else:
                                release = datetime.strptime(film['Release Date'], "%d/%m/%Y").strftime("%d %b %Y")
                            
                            if 'Downloaded' in film['Tags']:
                                release += ' ✅'
                            elif 'Want to Watch' in film['Tags']:
                                release += ' 👁️'

                            if filters == 'Not Watched':
                                st.badge(film['is_release'], icon=film['badge_icon'], color=film['badge_color'])
                            else:
                                st.badge(film['Info'], icon=film['badge_icon'], color=film['badge_color'])

                        # Tambahkan wrapper dengan fixed height
                        st.markdown(f"""
                            <div style="
                                height: {image_heigth}px;  /* Atur tinggi tetap */
                                width: 100%;
                                overflow: hidden;
                                display: flex;
                                justify-content: center;
                                align-items: center;
                                margin-bottom: 10px;
                                border-radius: 5px;
                            ">
                                <img src="{film['Picture']}" 
                                    style="
                                        width: 100%;
                                        height: 100%;
                                        object-fit: cover;
                                        object-position: center;
                                    ">
                            </div>
                            <div style="
                                text-align: center;
                                font-size: 12px;
                                color: gray;
                                margin-bottom: 10px;
                            ">
                                {release}
                            </div>
                        """, unsafe_allow_html=True)

                        if st.session_state.a_pass == st.secrets.indicators.USER_1_DEL_PASS:
                            if st.checkbox('Delete', key=f'del_film_{real_index}', value=real_index in st.session_state.del_index):
                                if real_index not in st.session_state.del_index:
                                    st.session_state.del_index.append(int(real_index))

                        if st.button(film['Code'], key=f'film_edit_{real_index}', width='stretch', type='primary'):
                            st.session_state.viewing_film_index = real_index
                            st.session_state.filtered_film_data = filtered_df_data
                            st.session_state.filtered_data_position = start_idx + i
                            st.rerun()
                        st.space('small')
        st.markdown('---')
        if total_pages <= 6:
            with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
                for i in range(1, total_pages + 1):
                    if st.button(
                        str(i),
                        key=f'page_bottom_{i}',
                        disabled=(i == st.session_state.film_page),
                        on_click=set_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
        else:
            with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
                if st.button('⬅️',key='previous_bottom', disabled=(st.session_state.film_page == 1), on_click=set_page, args=(st.session_state.film_page-1,)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                
                start_page = max(1, st.session_state.film_page - 1)  
                end_page = min(total_pages, st.session_state.film_page + 2)  
                
                pages_to_show = range(start_page, end_page + 1)
                
                if len(pages_to_show) < 4:
                    if start_page == 1:
                        pages_to_show = range(1, min(5, total_pages + 1))
                    else:
                        pages_to_show = range(max(1, total_pages - 3), total_pages + 1)
                
                for i in pages_to_show:
                    if st.button(
                        str(i),
                        key=f'page_bottom_{i}',
                        disabled=(i == st.session_state.film_page),
                        on_click=set_page,
                        args=(i,)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
                
                if st.button('➡️',key='next_bottom', disabled=(st.session_state.film_page == total_pages), on_click=set_page, args=(st.session_state.film_page+1,)):
                    st.session_state.scroll_to_here = True    
                    st.rerun() 
        st.markdown('---')
        actress_df = st.session_state.actress_df.copy()
        if 'random_actress' not in st.session_state:
            st.session_state.random_actress = None
            filtered_actress = actress_df[(actress_df['Review']!='Not Checked') & (actress_df['Review']!='Drop')]
            st.session_state.random_actress = filtered_actress.sample(n=8)
        
        random_df = st.session_state.random_actress.copy()
        st.markdown(
            f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Actress Recommendation</div>",
            unsafe_allow_html=True
        )
        with st.container(horizontal=True,horizontal_alignment='center'):
            for idx in random_df.index:
                with st.container(width=actress_width, key=f'bottom_actress_recommendation_{idx}'):
                    # Display image as circle using HTML
                    st.markdown(f"""
                        <div style="
                            width: {actress_width}px;
                            height: {actress_width}px;
                            border-radius: 50%;
                            overflow: hidden;
                            display: flex;
                            justify-content: center;
                            align-items: center;
                            margin: 0 auto 8px auto;
                            background: white;
                        ">
                            <img src="{random_df['Picture'][idx]}" 
                                style="
                                    width: 100%;
                                    height: 100%;
                                    object-fit: cover;
                                ">
                        </div>
                    """, unsafe_allow_html=True)
                    # Button
                    if st.button(random_df['Name (Alphabet)'][idx], width='stretch', type='tertiary', key=f"recommend_{random_df['Name (Alphabet)'][idx]}_{idx}", on_click=reset_page):
                        st.session_state.search_text = random_df['Name (Alphabet)'][idx]
                        st.session_state.set_search = True
                        st.session_state.scroll_to_top = True
                        st.rerun()
        st.markdown('---')
        st.markdown(
            f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Film Recommendation</div>",
            unsafe_allow_html=True
        )
        if 'random_film' not in st.session_state:
            filtered_film = df.copy()
            st.session_state.random_film = filtered_film.sample(n=6)
        random_film = st.session_state.random_film
        with st.container(horizontal=True, horizontal_alignment='center'):
            for i in range(len(random_film)):
                with st.container(width=image_width):
                    if i < len(random_film):
                        film = random_film.iloc[i]
                        real_index = random_film.index[i]


                        # Tambahkan wrapper dengan fixed height
                        st.markdown(f"""
                            <div style="
                                height: {image_heigth}px;  /* Atur tinggi tetap */
                                width: 100%;
                                overflow: hidden;
                                display: flex;
                                justify-content: center;
                                align-items: center;
                                margin-bottom: 10px;
                                border-radius: 5px;
                            ">
                                <img src="{film['Picture']}" 
                                    style="
                                        width: 100%;
                                        height: 100%;
                                        object-fit: cover;
                                        object-position: center;
                                    ">
                            </div>
                        """, unsafe_allow_html=True)

                        if st.session_state.a_pass == st.secrets.indicators.USER_1_DEL_PASS:
                            if st.checkbox('Delete', key=f'rec_del_film_{real_index}'):
                                if real_index not in st.session_state.del_index:
                                    st.session_state.del_index.append(int(real_index))

                        if film['A-Detector'] == 1:
                            if st.button(f'⭐ {film["Code"]}', key=f'recommend_film_{real_index}', width='stretch', type='primary'):
                                st.session_state.viewing_film_index = real_index
                                st.session_state.filtered_film_data = random_film
                                st.session_state.filtered_data_position = i
                                st.rerun()
                        else:
                            if st.button(f'{film["Code"]}', key=f'recommend_film_{real_index}', width='stretch', type='primary'):
                                st.session_state.viewing_film_index = real_index
                                st.session_state.filtered_film_data = random_film
                                st.session_state.filtered_data_position = i
                                st.rerun()

                        st.space('small')

        st.markdown('---')   
        st.write(st.session_state.del_index)         
    else:
        st.info('No film match the filter')
    if st.button('⬆️ Back to top', width='stretch'):
        st.session_state.scroll_to_here = True                   

@st.dialog('Scrap', width='small', on_dismiss=close_dialog)
def display_scrap_manual():
    df = init_dataframe_film()
    actress_df = init_dataframe_actress()
    def reset_scrap():
        st.session_state.start_scrap = False
        st.session_state.input_info = 'Not Watched'
        st.session_state.input_a = False
        st.session_state.prev_pic = 0

    def background_text(text, color):
        st.write(f':{color}-background[{text}]')

    if 'scrap_new' not in st.session_state:
        st.session_state.scrap_new = []
    
    if 'actress_new' not in st.session_state:
        st.session_state.actress_new = []
    
    if 'start_scrap' not in st.session_state:
        st.session_state.start_scrap = False

    if 's_type' not in st.session_state:
        st.session_state.s_type = None

    scrap_new = []
    if st.session_state.get('html_reset', False):
        st.session_state.html_reset = False
        st.session_state.html_bar = ''
        st.session_state.input_info = 'Not Watched'
        st.session_state.input_a = False
        st.session_state.prev_pic = 0
        st.session_state.start_scrap = False


    st.markdown("<h1 style='text-align: center; margin-bottom: 30px;'>Scrap Manual</h1>", unsafe_allow_html=True)
    scrap_mode = st.pills('Scrap Mode', options=['New Film/Actress', 'Fill Film Actresses'], default=['New Film/Actress'])
    if scrap_mode == 'Fill Film Actresses':
        fill_type = st.pills('Fill Type', options=['Japanese', 'Western'], default=['Japanese'])

    st.text_area("HTML TEXT", placeholder="Paste your html here...", key='html_bar', on_change=reset_scrap)
    if st.button('Clear HTML', width='stretch', type='primary'):
        st.session_state.html_reset = True
        st.rerun()
    if st.button('Close', width='stretch', key='close_scrap'):
        st.session_state.scrap_dialog = False
        st.rerun()
    st.markdown('---')
    with st.container(horizontal=True):
        st.button('Show Scrap', width='stretch', key='show_scrap')
        st.button('Save Scrap', width='stretch', type='primary', key='save_scrap')
    st.markdown('---')
        
    if scrap_mode == 'New Film/Actress':
        # ==============================
        #         SAVE SCRAP
        # ==============================
        if st.session_state.save_scrap:
            if st.session_state.s_type == "film-single": # Film
                if st.session_state.scrap_new[1] in df['Code'].values:
                    index = df.loc[df['Code'] == st.session_state.scrap_new[1]].index
                    df.loc[index] = st.session_state.scrap_new
                    
                    row = index[0] + 2
                    film_worksheet().update(f'A{row}:L{row}', [st.session_state.scrap_new])
                    st.toast('ℹ️ Existing Film')
                else:
                    film_worksheet().append_row(st.session_state.scrap_new)
                    df.loc[len(df)] = st.session_state.scrap_new
                    st.toast('ℹ️ New Film')

                st.session_state.film_df = df
                
                if st.session_state.actress_new:
                    actress_worksheet().append_rows(st.session_state.actress_new)
                    new_df = pd.DataFrame(st.session_state.actress_new, columns=actress_df.columns)
                    final_df = pd.concat([actress_df, new_df], ignore_index=True)
                    st.session_state.actress_df = final_df

            elif st.session_state.s_type == "film-multiple":
                if st.session_state.film_layout not in 'Calendar':
                    scrap_df = pd.DataFrame(st.session_state.scrap_new, columns=df.columns)
                    new_df = pd.concat([df,scrap_df], ignore_index=True)
                    st.session_state.film_df = new_df
                    film_worksheet().append_rows(st.session_state.scrap_new)
                else:
                    scrap_df = pd.DataFrame(st.session_state.scrap_new, columns=st.session_state.calender_data.columns)
                    new_df = pd.concat([st.session_state.calender_data,scrap_df], ignore_index=True)
                    st.session_state.calender_data = new_df
                    calendar_worksheet().append_rows(st.session_state.scrap_new)
            else: # Cast
                if st.session_state.scrap_new[3] in actress_df['Name (Kanji)'].values:
                    index = actress_df.loc[actress_df['Name (Kanji)'] == st.session_state.scrap_new[3]].index
                    actress_df.loc[index[0]] = st.session_state.scrap_new
                    row = index[0] + 2
                    actress_worksheet().update(f'A{row}:O{row}', [st.session_state.scrap_new])
                else:
                    actress_df.loc[len(actress_df)] = st.session_state.scrap_new
                    actress_worksheet().append_row(st.session_state.scrap_new)

                st.session_state.actress_df = actress_df

            st.session_state.html_reset = True
            st.toast("✅ Scrap Saved Successfully!")
            time.sleep(.5)
            st.rerun()
        
        # ========================
        #      SHOW SCRAPPING
        # ========================
        elif st.session_state.show_scrap:
            st.session_state.start_scrap = False
            if st.session_state.s_type == "film-single":
                st.write("Isi Scrap Film")
                st.write(st.session_state.scrap_new)
                st.space("small")
                st.write("Actress New")
                st.write(st.session_state.actress_new)
            elif st.session_state.s_type == "film-multiple":
                st.write("Isi Scrap Film")
                st.write(st.session_state.scrap_new)
                st.space("small")
            else:
                st.write("Isi scrap Cast")
                st.write(st.session_state.scrap_new)

        # =======================
        #    START SCRAPPING
        # =======================
        if st.session_state.html_bar:
            try:
                soup = BeautifulSoup(st.session_state.html_bar, "html.parser")
                if soup.find():
                    multiple = soup.select_one("div.col-4.col-md-3.col-lg-2")
                    if multiple:
                        st.session_state.s_type = 'film-multiple'
                    else:
                        st.session_state.s_type = 'film-single'
                else:
                    st.session_state.s_type = 'cast'

                if st.session_state.s_type == 'film-single':
                    film_title = soup.find('h1').get_text(strip=True)

                    section = soup.find("div", class_="col-md-9")
                    all_p = section.find_all("p")

                    casts = []
                    actress_list = []
                    for p in all_p:
                        span = p.find("span")

                        if span and "DVD ID:" in span.text:
                            dvd_id = p.get_text(strip=True).replace(span.get_text(strip=True), "").strip()
                            st.markdown(f"# :orange-background[{dvd_id}]")
                        
                        if span and "Release Date" in span.text:
                            release_date = datetime.strptime(p.get_text(strip=True).replace(span.get_text(strip=True), "").strip(), "%d %b %Y")
                            formatted_date = release_date.strftime("%d/%m/%Y")
                            if release_date.date() <= datetime.today().date():
                                release_status = 1
                            else:
                                release_status = 0

                        if span and "Cast(s):" in span.text:

                            for a in p.find_all("a"):
                                cast = a.get_text(strip=True)
                                kanji = re.findall(r'[\u3005\u3040-\u30FF\u4E00-\u9FFF]+', cast)
                                latins = re.findall(r'[A-Za-z ]+', cast)
                                latins = latins[0].split(' ')
                                latin = latins[1] + ' ' + latins[0]

                                if kanji not in actress_df['Name (Kanji)'].values:
                                    casts.append([
                                        'Not Checked',
                                        st.secrets.indicators.PLACEHOLDER_IMG,
                                        latin.strip(),
                                        kanji[0].strip(),
                                        '?',
                                        '?',
                                        '?',
                                        '?',
                                        '? cm',
                                        '--',
                                        '?',
                                        '?',
                                        '?',
                                        'Active',
                                        "https://javtrailers.com" + a.get("href")
                                    ])

                                actress_list.append(latin.strip())
                    
                    if actress_list:
                        actress_name = ', '.join(actress_list)
                    else:
                        actress_name = 'Not Listed'

                    thumbnail = soup.find("div", id="thumbnailContainer").find("img").get("src")
                    film_link = soup.find("link", rel="canonical")
                    film_ref = film_link.get("href") if film_link else '--'

                    if dvd_id in df["Code"].values:
                        st.write(':blue-background[ℹ️ Film exist in database!]')
                        match_film_data = df[df["Code"] == dvd_id]

                        tags = match_film_data["Tags"].iloc[0]
                        input_info = match_film_data["Info"].iloc[0]
                
                        a_index = match_film_data["A-Detector"].iloc[0]
                        rating_val = match_film_data["Score"].iloc[0]
                    else:
                        st.write(':blue-background[ℹ️ New Film!]')
                        input_info = "Not Watched"
                        tags = 'No Tags'
                        a_index = False
                        rating_val = '0/0/0'
                    
                    st.space('small')
                    input_a = st.toggle('✨ A-Detector', value=a_index)
                    
                    st.space('small')
                    background_text('Gallery:', 'yellow')
                    try:
                        gallery = soup.find("div", id="gallery-wrapper")
                        # ambil semua img di dalamnya
                        img_tags = gallery.find_all("img")

                        # ambil src
                        img_srcs = ', '.join([img.get("src") for img in img_tags])
                        if img_srcs:
                            if 'prev_pic' not in st.session_state:  
                                st.session_state.prev_pic = 0
                            
                            pics = [img.get("src") for img in img_tags]
                            count = len(pics)

                            st.markdown(
                                """
                                <style>
                                div[data-testid="stVerticalBlock"] { padding-top: 0rem; padding-bottom: 0rem; }

                                .img-fit {
                                    margin-top: -13px; 
                                    padding-top: 0; 
                                    display: flex;             /* gunakan flexbox */
                                    justify-content: center;   /* horizontal center */
                                    align-items: center;       /* vertical center jika container tinggi ditentukan */
                                    background-color: #ffffff;
                                    border-radius: 5px;
                                    margin-bottom: 15px;
                                }

                                .img-fit img {
                                    max-width: 100%;
                                    height: 400px;
                                    width: auto;
                                    object-fit: contain;
                                    display: none;  /* default hidden semua gambar */
                                }

                                .img-fit img.active {
                                    display: block; /* hanya gambar active yang terlihat */
                                }
                                </style>
                                """,
                                unsafe_allow_html=True
                            )

                            # HTML untuk semua gambar, preload semuanya
                            img_html = '<div class="img-fit">'
                            for i, pic in enumerate(pics):
                                active_class = 'active' if i == st.session_state.prev_pic else ''
                                img_html += f'<img src="{pic}" class="{active_class}" id="img_{i}">'
                            img_html += '</div>'

                            st.markdown(img_html, unsafe_allow_html=True)

                            with st.container(horizontal=True):
                                # Tombol navigasi
                                st.button('⬅️ Previous', disabled=(st.session_state.prev_pic == 0), args=(st.session_state.prev_pic - 1,count), on_click=set_prev_pic, width='stretch')
                                st.button('➡️ Next', disabled=(st.session_state.prev_pic == count-1), args=(st.session_state.prev_pic + 1,count), on_click=set_prev_pic, width='stretch')
                    except Exception as e:
                        st.error('Gallery Not Found! ❌')
                        img_srcs = 'No Picture'

                    st.space('small')
                    background_text('Thumbnail:', 'yellow')
                    with st.container(horizontal_alignment='center'):
                        st.image(thumbnail, width=180)
                    st.space('small')
                    background_text('Release Date:', 'yellow')
                    st.write(f"{formatted_date} ({release_date.date()})")
                    st.space('small')
                    background_text('Link:', 'yellow')
                    st.write(film_ref)
                    st.space('small')
                    background_text('Title:', 'yellow')
                    st.write(film_title)
                    st.space('small')
                    background_text('Preview Image:', 'yellow')
                    if img_srcs != 'No Picture':
                        st.write(img_srcs)
                    else:
                        st.error('Gallery Not Found! ❌')
                    st.space('small')
                    background_text('Actress Name:', 'yellow')
                    st.write(actress_name)
                    st.space('small')
                    st.markdown('### :orange-background[New Actress:]')
                    st.write(casts)
                        
                    scrap_new = [
                        actress_name,
                        dvd_id,
                        film_title,
                        formatted_date,
                        thumbnail,
                        tags,
                        input_info,
                        release_status,
                        film_ref,
                        img_srcs,
                        input_a,
                        rating_val
                    ]

                    st.session_state.actress_new = casts
                    st.session_state.scrap_new = scrap_new

                elif st.session_state.s_type == 'film-multiple':
                    if 'width_option' not in st.session_state:
                        st.session_state.width_option = 'Device 1'

                    if st.session_state.width_option == 'Device 1':
                        image_width = 157
                    else:
                        image_width = 144

                    films = soup.select("div.col-4.col-md-3.col-lg-2")
                    with st.container(horizontal=True):
                        for film in films:
                            img = film.find("div", class_="card-img-container").find("img").get("src")
                            title = film.select_one("p.vid-title").get_text(strip=True)
                            code = title.split()[0]
                            dates = film.select_one("small.text-muted").get_text(strip=True)
                            formatted_date = datetime.strptime(dates, "%d %b %Y").strftime("%d/%m/%Y")

                            status_date = datetime.strptime(dates, "%d %b %Y")
                            if status_date.today().date() > date.today():
                                status = 0
                            else:
                                status = 1
                            link = film.select_one("a.video-link").get("href")
                            url = 'https://javtrailers.com' + link

                            if st.session_state.film_layout not in 'Calendar':
                                if code not in df['Code'].values:
                                    with st.container(width=image_width):
                                        st.image(img, caption=formatted_date)
                                        st.link_button(code, url, width='stretch', type='primary')
                                        st.checkbox('Append', key=f'checkbox_{code}', value=True)
                                        st.space('small')

                                    if st.session_state[f'checkbox_{code}']:
                                        scrap_new.append([
                                            'Not Listed',
                                            code,
                                            title,
                                            formatted_date,
                                            img,
                                            'No Tags',
                                            'Not Watched',
                                            status,
                                            url,
                                            '--',
                                            False
                                        ])
                            else:
                                if code not in st.session_state.calender_data['Code'].values:
                                    with st.container(width=image_width):
                                        st.image(img, caption=formatted_date)
                                        st.link_button(code, url, width='stretch', type='primary')
                                        st.checkbox('Append', key=f'checkbox_{code}', value=True)
                                        st.space('small')

                                    if st.session_state[f'checkbox_{code}']:
                                        scrap_new.append([
                                            code,
                                            title,
                                            formatted_date,
                                            img,
                                            url,
                                            'Not Checked',
                                            False,
                                            False
                                        ])

                        st.session_state.scrap_new = scrap_new
                else: # Cast
                    def extract_field(field, text):
                        pattern = rf"{field}:\s*(.*?)\s*(?=\s*-\s*[A-Za-z ]+:|\n|$)"
                        match = re.search(pattern, text)
                        return match.group(1).strip() if match else None
                    
                    dob = extract_field("DOB", st.session_state.html_bar)
                    debut = extract_field("Debut", st.session_state.html_bar)
                    name_alpha_temp = st.session_state.html_bar.split('-')[0].split(' ')
                    name_alpha = name_alpha_temp[1] + ' ' + name_alpha_temp[0]
                    if debut != '?' and debut != '':
                        debut = datetime.strptime(debut, "%Y-%m-%d")
                        debut_date = debut.strftime("%d/%m/%Y")
                        period = relativedelta(date.today(), debut.date())

                        if period.months == 0:
                            debut_period = f'{period.years} Year'
                        else:
                            debut_period = f'{period.years} Year {period.months} Month'
                    else:
                        debut_date = '?'
                        debut_period = '?'
                    
                    height = extract_field("Height", st.session_state.html_bar)
                    if height == '?':
                        height = '? cm'

                    data = {
                        "DOB": datetime.strptime(dob, "%Y-%m-%d").strftime("%d/%m/%Y") if '?' not in dob else '?',
                        "Debut": debut_date,
                        "Measurements": extract_field("Measurements", st.session_state.html_bar),
                        "Cup": extract_field("Cup", st.session_state.html_bar),
                        "Height": height,
                        "JP": extract_field("JP", st.session_state.html_bar),
                        "Alphabet": name_alpha
                    }

                    age = calculate_age(data['DOB'])
                    size_char = ['B','W','H']
                    measurement = ' / '.join([f"{size_char[i]}{num}" for i, num in enumerate(data["Measurements"].split("-"))]) if '?' not in data['Measurements'] else '?'

                    st.markdown("## Picture")
                    new_pic = st.text_input('New Pic Url', width='stretch', placeholder='Input pic url...')

                    if data['JP'] in actress_df['Name (Kanji)'].values:
                        st.write(':blue-background[ℹ️ Actress found in database!]')
                        match_data = actress_df.loc[actress_df['Name (Kanji)'] == data['JP']]
                        idx = match_data.index

                        with st.container(horizontal_alignment='center'):
                            if new_pic != '':
                                st.image(new_pic, width=120)
                            elif data['JP'] in actress_df['Name (Kanji)'].values:
                                new_pic = match_data['Picture'].iloc[0]
                                st.image(match_data['Picture'].iloc[0], width=120)
                            else:
                                new_pic = st.secrets.indicators.PLACEHOLDER_IMG
                                st.image(new_pic, width=120)

                        if match_data['Retire Date'].iloc[0] != '?' and debut != '?':
                            retire = datetime.strptime(match_data['Retire Date'].iloc[0], "%d/%m/%Y")
                            period = relativedelta(retire.date(), debut.date())

                            if period.months == 0:
                                debut_period = f'{period.years} Year'
                            else:
                                debut_period = f'{period.years} Year {period.months} Month'

                        st.markdown("## Comparison Table")
                        after_data = {
                            "Field": [
                                "Review",
                                "Latin",
                                "Kanji",
                                "Birthdate",
                                "Debut Date",
                                "Debut Period",
                                "Cup",
                                "Measurement",
                                "Height (cm)"
                            ],
                            "Before": [
                                match_data['Review'].iloc[0],
                                match_data['Name (Alphabet)'].iloc[0],
                                match_data['Name (Kanji)'].iloc[0],
                                match_data['Birthdate'].iloc[0],
                                match_data['Debut Date'].iloc[0],
                                match_data['Debut Period'].iloc[0],
                                match_data['Size'].iloc[0],
                                match_data['Measurement'].iloc[0],
                                match_data['Height (cm)'].iloc[0]
                            ],
                            "After": [
                                match_data['Review'].iloc[0],
                                match_data['Name (Alphabet)'].iloc[0],
                                match_data['Name (Kanji)'].iloc[0],
                                data['DOB'],
                                data['Debut'],
                                debut_period,
                                data['Cup'],
                                measurement,
                                data['Height']
                            ]
                        }

                        row = idx + 2
                        new_value = [
                            match_data['Review'].iloc[0],
                            new_pic,
                            match_data['Name (Alphabet)'].iloc[0],
                            match_data['Name (Kanji)'].iloc[0],
                            data['DOB'],
                            data['Debut'],
                            data['Cup'],
                            measurement,
                            data['Height'],
                            match_data['Notes'].iloc[0],
                            age,
                            debut_period,
                            match_data['Retire Date'].iloc[0],
                            match_data['Status'].iloc[0],
                            match_data['Page'].iloc[0],
                        ]

                        df_compare = pd.DataFrame(after_data)
                        st.dataframe(df_compare, hide_index=True)

                        st.session_state.scrap_new = new_value
                    else:
                        st.error('Actress not found in database! ❌')  
                        act_page = st.text_input('Actress Page URL', placeholder='Input Trailer URL...', width='stretch')
                        if act_page == '':
                            act_page = '--' 
                        st.markdown("## Comparison Table")
                        after_data = {
                            "Field": [
                                "Review",
                                "Latin",
                                "Kanji",
                                "Birthdate",
                                "Debut Date",
                                "Debut Period",
                                "Cup",
                                "Measurement",
                                "Height (cm)"
                            ],
                            "Before": [
                                '-',
                                '-',
                                '-',
                                '-',
                                '-',
                                '-',
                                '-',
                                '-',
                                '-'
                            ],
                            "After": [
                                'Not Checked',
                                data['Alphabet'],
                                data['JP'],
                                data['DOB'],
                                data['Debut'],
                                debut_period,
                                data['Cup'],
                                measurement,
                                data['Height']
                            ]
                        } 

                        new_value = [
                            'Not Checked',
                            new_pic,
                            data['Alphabet'],
                            data['JP'],
                            data['DOB'],
                            data['Debut'],
                            data['Cup'],
                            measurement,
                            data['Height'],
                            '--',
                            age,
                            debut_period,
                            '?',
                            'Active',
                            act_page,
                        ]

                        df_compare = pd.DataFrame(after_data)
                        st.dataframe(df_compare, hide_index=True)
                        st.session_state.scrap_new = new_value
            except Exception as e:
                st.error('Error HTML not readable!')
                st.write(e)                    
        else:
            st.warning('⚠️ HTML Empty')

    else:
        if fill_type == 'Japanese':
            if 'fill_scrap' not in st.session_state:
                st.session_state.fill_scrap = []
            if 'edit_data_scrap' not in st.session_state:
                st.session_state.edit_data_scrap = False
            if 'change_image' not in st.session_state:
                st.session_state.change_image = []

            def change_edit_scrap():
                st.session_state.edit_data_scrap = not st.session_state.edit_data_scrap

            actress_list = []
            st.session_state.actress_new = []
            KANJI_ACTRESS_OPTS = sorted(
                actress_df['Name (Kanji)']
                .dropna()
                .unique()
                .tolist()
            )
            if 'show_scrap_gallery' not in st.session_state:
                st.session_state.show_scrap_gallery = False

            def reset_pic():
                st.session_state.prev_pic = 0

            code = None
            soup = BeautifulSoup(st.session_state.html_bar, "html.parser")
            dt_code = soup.find("dt", string=lambda t: t and "品番(Code)" in t)
            if dt_code:
                dd_code = dt_code.find_next_sibling("dd")
                code = dd_code.get_text(strip=True) if dd_code else None

            # --- Actress (出演女優) ---
            actresses = []
            dt_act = soup.find("dt", id=re.compile(r"^actress(es)?$"))
            if dt_act:
                dd_act = dt_act.find_next_sibling("dd")
                if dd_act:
                    for li in dd_act.select("li.entity-card"):
                        a = li.select_one("a")                 # nama Jepang + link
                        small = li.select_one("small")   
                        img = li.select_one("img")    
                        if a:
                            actresses.append({
                                "name": a.get_text(strip=True),
                                "romaji": small.get_text(strip=True) if small else None,
                                "image": img.get("src") if img else None
                            })

            if code:
                st.session_state.fill_scrap = []
                st.session_state.change_image = []
                try:
                    code_match_df = df[df['Code'] == code].iloc[0]
                    index = df[df['Code'] == code].index

                    if st.session_state.show_scrap_gallery:
                        if 'prev_pic' not in st.session_state:  
                            st.session_state.prev_pic = 0

                        pics = [code_match_df['Picture']]
                        if code_match_df['Preview Picture'] != 'No Picture' and code_match_df['Preview Picture'] != '--':
                            pics.extend(code_match_df['Preview Picture'].split(', '))
                        count = len(pics)

                        st.markdown(
                            """
                            <style>
                            div[data-testid="stVerticalBlock"] { padding-top: 0rem; padding-bottom: 0rem; }

                            .img-fit {
                                margin-top: -13px; 
                                padding-top: 0; 
                                display: flex;             /* gunakan flexbox */
                                justify-content: center;   /* horizontal center */
                                align-items: center;       /* vertical center jika container tinggi ditentukan */
                                background-color: #ffffff;
                                border-radius: 5px;
                                margin-bottom: 15px;
                            }

                            .img-fit img {
                                max-width: 100%;
                                height: 350px;
                                width: auto;
                                object-fit: contain;
                                display: none;  /* default hidden semua gambar */
                            }

                            .img-fit img.active {
                                display: block; /* hanya gambar active yang terlihat */
                            }
                            </style>
                            """,
                            unsafe_allow_html=True
                        )

                        # HTML untuk semua gambar, preload semuanya
                        img_html = '<div class="img-fit">'
                        for i, pic in enumerate(pics):
                            active_class = 'active' if i == st.session_state.prev_pic else ''
                            img_html += f'<img src="{pic}" class="{active_class}" id="img_{i}">'
                        img_html += '</div>'

                        st.markdown(img_html, unsafe_allow_html=True)


                        with st.container(horizontal=True):
                            # Tombol navigasi
                            st.button('⬅️ Previous', disabled=(st.session_state.prev_pic == 0), args=(st.session_state.prev_pic - 1, count), on_click=set_prev_pic, width='stretch')
                            st.button('➡️ Next', disabled=(st.session_state.prev_pic == count-1), args=(st.session_state.prev_pic + 1, count), on_click=set_prev_pic, width='stretch')
                    else:
                        with st.container(horizontal_alignment='center'):
                            st.image(code_match_df['Picture'], width=200)
                    
                    with st.container(horizontal_alignment='center'):
                        st.toggle('Gallery', on_change=reset_pic, key='show_scrap_gallery')

                    st.divider()

                    st.write(f'Actress in database : **{code_match_df["Actress Name"]}**')
                    for actress in actresses:
                        name_alpha = actress['romaji']
                        check_kanji = actress['name'].replace('（',' ').replace('）','').split(' ')
                        name_kanji = actress['name']

                        last_name = name_alpha.split(' ')[1]
                        first_name = name_alpha.split(' ')[0]

                        database_name = last_name + ' ' + first_name

                        if any(n.strip() in KANJI_ACTRESS_OPTS for n in check_kanji):
                            match_actress = actress_df[actress_df['Name (Kanji)'].isin(check_kanji)]
                            st.write(f'- :green[{match_actress["Name (Alphabet)"].iloc[0]} Found in database!]')
                            if st.secrets.indicators.PLACEHOLDER_IMG == match_actress['Picture'].iloc[0] and actress['image']:
                                st.image(actress['image'], width=80)
                                st.session_state.change_image.append({
                                    "idx" : match_actress.index[0],
                                    "pic" : actress['image']
                                })
                            else:
                                st.image(match_actress['Picture'].iloc[0], width=80)
                            st.session_state.fill_scrap.append(match_actress["Name (Alphabet)"].iloc[0])
                        else:
                            st.write(f'- :red[{database_name} Not Found in database!]')
                            if actress['image']:
                                st.image(actress['image'], width=80)
                            else:
                                st.image(st.secrets.indicators.PLACEHOLDER_IMG, width=80)
                            st.session_state.actress_new.append({
                                'romaji' : name_kanji,
                                'name' : database_name,
                                'picture' : actress['image'] if actress['image'] else st.secrets.indicators.PLACEHOLDER_IMG
                            })
                            st.session_state.fill_scrap.append(database_name)

                    st.divider()
                    if "actresses" not in st.session_state:
                        st.session_state.actresses = actresses
                    with st.expander('New Actress Data'):
                        @st.fragment
                        def actress_data_func():
                            data = st.session_state.actress_new

                            if not st.session_state.edit_data_scrap:
                                st.write(data)
                                st.button('✏️ Edit data', width='stretch', on_click=change_edit_scrap)
                            else:
                                with st.form("form_edit_actresses"):
                                    for i, actress in enumerate(data):
                                        with st.container(horizontal=True):
                                            with st.container():
                                                if actress.get("image"):
                                                    st.image(actress["image"], width=60)
                                            with st.container():
                                                st.text_input("Nama (kanji)", value=actress["name"], key=f"act_name_{i}")
                                                st.text_input("Romaji", value=actress["romaji"] or "", key=f"act_romaji_{i}")

                                    col_save, col_cancel = st.columns(2)
                                    save_clicked = col_save.form_submit_button("💾 Simpan", width="stretch", type="primary")
                                    cancel_clicked = col_cancel.form_submit_button("❌ Cancel Edit Data", width="stretch")

                                # di luar `with st.form`, tapi masih di dalam else
                                if save_clicked:
                                    for i, actress in enumerate(st.session_state.actresses):
                                        actress["name"] = st.session_state[f"act_name_{i}"].strip()
                                        actress["romaji"] = st.session_state[f"act_romaji_{i}"].strip()
                                    st.session_state.edit_data_scrap = False
                                    st.rerun(scope="fragment")
                                elif cancel_clicked:
                                    st.session_state.edit_data_scrap = False
                                    st.rerun(scope="fragment")

                        actress_data_func()    

                except Exception as e:
                    st.warning('Film not found in database!', e)

            if st.session_state.save_scrap:
                if st.session_state.actress_new:
                    actress_new_row = []
                    for actress in st.session_state.actress_new:
                        actress_new_row.append([
                            'Not Checked',
                            actress['picture'],
                            actress['name'],
                            actress['romaji'],
                            '?',
                            '?',
                            '?',
                            '?',
                            '? cm',
                            '--',
                            '?',
                            '?',
                            '?',
                            'Active',
                            '--'
                        ])
                    actress_worksheet().append_rows(actress_new_row)
                    new_df = pd.DataFrame(actress_new_row, columns=actress_df.columns)
                    final_df = pd.concat([actress_df, new_df], ignore_index=True)
                    st.session_state.actress_df = final_df

                if st.session_state.fill_scrap:
                    actress_list = ', '.join(st.session_state.fill_scrap)
                    match_df_index = df[df['Code'] == code].index[0]
                    row = 2 + match_df_index
                    film_worksheet().update(f'A{row}:A{row}', [[actress_list]])
                    df.at[match_df_index, 'Actress Name'] = actress_list   
                    st.session_state.film_df = values_handling(df,'film')
                    st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                    st.session_state.filtered_film_data.at[match_df_index, 'Actress Name'] = actress_list

                if st.session_state.change_image:
                    changes = st.session_state.change_image

                    batch_data = [
                        {
                            "range": f"B{int(c['idx']) + 2}",
                            "values": [[c['pic']]]
                        }
                        for c in changes
                    ]

                    actress_worksheet().batch_update(batch_data)

                    for c in changes:
                        actress_df.at[c['idx'], 'Picture'] = c['pic']
                    st.session_state.actress_df = values_handling(df, 'film')

                st.session_state.html_reset = True
                st.toast("✅ Scrap Saved Successfully!")
                time.sleep(.5)
                st.rerun()

        else:
            if st.session_state.html_bar:
                mask = df["Tags"].fillna("").str.contains("Western", case=False, regex=False)
                options = df.loc[mask, "Title"].dropna().unique()

                film_title = st.selectbox("Pilih Title", options)
                soup = BeautifulSoup(st.session_state.html_bar, "html.parser")
                imgs = soup.select(".photo-grid .photo-thumb img.content-grid-image")
                urls = [img["src"] for img in imgs if img.get("src")]
                for url in urls:
                    st.image(url)

                if st.session_state.save_scrap:
                    film_data = df[df['Title'] == film_title]
                    row = film_data.index[0] + 2
                    film_worksheet().update(f'J{row}:J{row}', [[', '.join(urls)]])
                    df.at[film_data.index[0], 'Preview Picture'] = ', '.join(urls)
                    st.session_state.film_df = values_handling(df,'film')
                    st.session_state.html_reset = True
                    st.toast("✅ Scrap Saved Successfully!")
                    time.sleep(.5)
                    st.rerun()

def set_tags():
    tag_bar = st.session_state.tag_bar
    if st.session_state.pill_tag not in tag_bar:
        tag_bar.append(st.session_state.pill_tag)
        st.session_state.tag_bar = tag_bar
    st.session_state.viewing_film_index = None
    st.rerun()
    

def complex_home():
    if 'log_out_btn' not in st.session_state:
        st.session_state.log_out_btn = False
    if 'first_load_film' not in st.session_state:
        st.session_state.first_load_film = True
    if 'first_load_actress' not in st.session_state:
        st.session_state.first_load_actress = True
    if 'film_layout' not in st.session_state:
        st.session_state.film_layout = 'Detailed'
    if 'display_actress' not in st.session_state:
        st.session_state.display_actress = 'Gallery' 
    if 'a_pass' not in st.session_state:
        st.session_state.a_pass = '1'
    df_actress = init_dataframe_actress()
    df_film = init_dataframe_film()

    st.markdown("<h1 style='text-align: center; margin-bottom: 30px;'>Home Page</h1>", unsafe_allow_html=True)
    dummy_container = st.container()
    with dummy_container:
        st.write('')

    col1, col2 = st.columns(2)
    with col1:
        with st.container(key='ActressList'):
            st.header('🌟 Actress List')
            with st.container(horizontal=True):
                with st.container(key='Actress Info 1', horizontal=False):
                    st.metric('Actress Count' , len(df_actress))
                    st.metric('Pass',len(df_actress[(df_actress['Review'] != 'Not Check') & (df_actress['Review'] != 'Drop')]))
                with st.container(key='Actress Info 2', horizontal=False):
                    st.metric('Not Checked', len(df_actress[df_actress['Review'] == 'Not Checked']))
                    st.metric('Drop', len(df_actress[df_actress['Review'] == 'Drop']))
            if st.button('Go To Actress →'):
                st.session_state.actress_page = 1
                st.session_state.display_actress = 'Gallery'
                return 'actress'
    
    with col2:
        with st.container(key='FilmList'):
            st.header('🎬 Film List')
            with st.container(horizontal=True):
                with st.container(key='Film Info 1', horizontal=False):
                    st.metric('Film Count', len(df_film))
                    st.metric('Watched', len(df_film[(df_film['Info'] == 'Decent') | (df_film['Info'] == 'Great')]))
                with st.container(key='Film Info 2', horizontal=False):
                    st.metric('Not Watched', len(df_film[df_film['Info'] == 'Not Watched']))
                    st.metric('Goat', len(df_film[df_film['Info'] == 'Goat']))
            if st.button('Go To Film →'):
                st.session_state.first_load_film = True
                st.session_state.film_layout = 'Detailed'
                return 'film'
    
    if st.session_state.log_out_btn == False:
        if st.button('🔐 Logout', width='stretch', type='primary'):
            st.session_state.log_out_btn = True
            st.rerun()
    else:
        st.warning('Are you sure want to logout?')
        with st.container(horizontal=True):
            if st.button('Yes', width='stretch'):
                st.session_state.clear()
                return 'login'
            if st.button('No', width='stretch'):
                st.session_state.log_out_btn = False
                st.rerun()
    
    # CSS custom untuk container tertentu
    st.markdown("""
    <style>
    /* Container dengan key ActressList */
    .st-key-ActressList {
        background-color: #ffc629; /* Pink soft */
        padding: 30px 20px 50px 20px;
        border-radius: 10px;
    }
                
    .st-key-Title {
        background-color: #ffc629; /* Pink soft */
        padding: 30px 20px 50px 20px;
        border-radius: 10px;
    }

    /* Container dengan key FilmList */
    .st-key-FilmList {
        background-color: #40b3ff; /* Pink soft */
        padding: 30px 20px 50px 20px;
        border-radius: 10px;
    }
    </style>
    """, unsafe_allow_html=True)

def esc(x) -> str:
    return html.escape(str(x))

def _badge(text, c):
    return ('<span style="display:inline-flex;align-items:center;gap:4px;padding:2px 9px;'
            f'border-radius:6px;font-weight:500;color:{c};background:{c}26;">{text}</span>')

def info_row(label, nilai, icon=None, color=None, star=False):
    BADGE_COLORS = {
        'red': '#ff4b4b', 'orange': '#ff8c00', 'yellow': '#e6b800',
        'green': '#21c354', 'blue': '#1c83e1', 'violet': '#a259ff',
        'gray': '#808495', 'grey': '#808495',
    }
    if color:
        c = BADGE_COLORS.get(str(color).lower(), '#808495')
        badges = _badge(f'{icon + " " if icon else ""}{esc(nilai)}', c)
        if star:
            badges += _badge('⭐', BADGE_COLORS['yellow'])
        value_html = f'<div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;">{badges}</div>'
    else:
        value_html = esc(nilai)

    return ('<div style="display:flex;gap:12px;padding:7px 0;'
            'border-bottom:1px solid rgba(128,128,128,.18);font-size:13px;">'
            f'<span style="flex:0 0 80px;opacity:.6;">{label}</span>'
            f'<span style="flex:1;min-width:0;font-weight:500;text-align:left;word-break:break-word;">{value_html}</span></div>')

def complex_film(device):
    # Inisialisasi variabel kontrol
    if 'log_out_btn' not in st.session_state:
        st.session_state.log_out_btn = False
    if 'first_load_film' not in st.session_state:
        st.session_state.first_load_film = True
    if 'first_load_actress' not in st.session_state:
        st.session_state.first_load_actress = True
    if 'film_layout' not in st.session_state:
        st.session_state.film_layout = 'Detailed'
    if 'display_actress' not in st.session_state:
        st.session_state.display_actress = 'Gallery' 
    if 'a_pass' not in st.session_state:
        st.session_state.a_pass = '1'
    if "editing_film_index" not in st.session_state:
        st.session_state.editing_film_index = None
    if "viewing_film_index" not in st.session_state:
        st.session_state.viewing_film_index = None
    if 'scroll_to_top' not in st.session_state:
        st.session_state.scroll_to_top = False
    if 'scroll_to_here' not in st.session_state:
        st.session_state.scroll_to_here = False
    if 'film_simple_edit' not in st.session_state:
        st.session_state.film_simple_edit = False
    if 'prev_pic_page' not in st.session_state:
        st.session_state.prev_pic_page = 1
    if 'width_option' not in st.session_state:
        st.session_state.width_option = device
    if 'filtered_film_data' not in st.session_state:
        st.session_state.filtered_film_data = None
    if 'filtered_data_position' not in st.session_state:
        st.session_state.filtered_data_position = None
    if 'scrap_dialog' not in st.session_state:
        st.session_state.scrap_dialog = False
    if 'quick_del_dialog' not in st.session_state:
        st.session_state.quick_del_dialog = False
    if 'simple_edit' not in st.session_state:
        st.session_state.simple_edit = False
    if 'first_load_a' not in st.session_state:
        st.session_state.first_load_a = True
    if 'rating_film' not in st.session_state:
        st.session_state.rating_film = False
    if 'show_score' not in st.session_state:
        st.session_state.show_score = True
    

    if st.session_state.scroll_to_top:
        scroll_to_here(0,key='top')  # Scroll to the top of the page
        st.session_state.scroll_to_top = False  # Reset the state after scrolling

    df = init_dataframe_film()
    actress_df = init_dataframe_actress()
    tag_df = init_dataframe_tags()

    TAGS_OPTS = sorted(
        tag_df['Tags']
        .dropna()
        .unique()
        .tolist()
    )

    ACTRESS_OPTS = ['Many', 'Not Listed'] + sorted(
        actress_df.loc[~actress_df['Name (Alphabet)'].isin(['Many', 'Not Listed']), 'Name (Alphabet)']
        .dropna()
        .unique()
        .tolist()
    )


    def reset_pic():
        st.session_state.prev_pic = 0
    

    def set_film_data(p, total):
        if p < total and p >= 0:
            st.session_state.filtered_data_position = p
            st.session_state.prev_pic = 0
    
    def set_edit():
        st.session_state.simple_edit = True
        st.session_state.show_gallery = True
    
    def set_a_button_type():
        if st.session_state.a_button == 'primary':
            st.session_state.a_button = 'secondary'
        else:
            st.session_state.a_button = 'primary'

    @st.dialog("🎬 Film Details", width='small', on_dismiss=close_dialog)
    def show_film_details():
        index = st.session_state.viewing_film_index
        
        if "show_gallery" not in st.session_state:
            st.session_state.show_gallery = False

        filtered_data = st.session_state.filtered_film_data
        pos = st.session_state.filtered_data_position

        film = filtered_data.iloc[pos]
        idx = filtered_data.index[pos]

        if 'flag' not in st.session_state:
            st.session_state.flag = film['Info']
        st.markdown(f"<h1 style='text-align: center;'>{film['Code']}</h1>", unsafe_allow_html=True)
        with st.container(horizontal=True):
            st.button('◀', width='stretch', disabled=(st.session_state.filtered_data_position==0), on_click=set_film_data, args=(st.session_state.filtered_data_position-1,len(filtered_data)))
            st.button('▶', width='stretch', disabled=(st.session_state.filtered_data_position==len(filtered_data)-1), on_click=set_film_data, args=(st.session_state.filtered_data_position+1,len(filtered_data)))
   
        if index is None or index >= len(df):
            st.warning("No film selected")
            st.stop()
        
        if st.session_state.editing_film_index == index:
            show_edit_film(film, idx)
        else:
            show_view_film(film, idx)

    def show_view_film(film, filtered_index):
        if st.session_state.show_gallery:
            if 'prev_pic' not in st.session_state:  
                st.session_state.prev_pic = 0


            pics = [film['Picture']]
            if film['Preview Picture'] != 'No Picture' and film['Preview Picture'] != '--':
                pics.extend(film['Preview Picture'].split(', '))
            count = len(pics)

            st.markdown(
                """
                <style>
                div[data-testid="stVerticalBlock"] { padding-top: 0rem; padding-bottom: 0rem; }

                .img-fit {
                    margin-top: -13px; 
                    padding-top: 0; 
                    display: flex;             /* gunakan flexbox */
                    justify-content: center;   /* horizontal center */
                    align-items: center;       /* vertical center jika container tinggi ditentukan */
                    background-color: #ffffff;
                    border-radius: 5px;
                    margin-bottom: 15px;
                }

                .img-fit img {
                    max-width: 100%;
                    height: 350px;
                    width: auto;
                    object-fit: contain;
                    display: none;  /* default hidden semua gambar */
                }

                .img-fit img.active {
                    display: block; /* hanya gambar active yang terlihat */
                }
                </style>
                """,
                unsafe_allow_html=True
            )

            # HTML untuk semua gambar, preload semuanya
            img_html = '<div class="img-fit">'
            for i, pic in enumerate(pics):
                active_class = 'active' if i == st.session_state.prev_pic else ''
                img_html += f'<img src="{pic}" class="{active_class}" id="img_{i}">'
            img_html += '</div>'

            st.markdown(img_html, unsafe_allow_html=True)


            with st.container(horizontal=True):
                # Tombol navigasi
                st.button('⏪', disabled=(st.session_state.prev_pic == 0), args=(st.session_state.prev_pic - 1, count), on_click=set_prev_pic, width='stretch')
                st.button('⏩', disabled=(st.session_state.prev_pic == count-1), args=(st.session_state.prev_pic + 1, count), on_click=set_prev_pic, width='stretch')
        else:
            with st.container(horizontal_alignment='center'):
                st.image(film['Picture'], width=200)
        
        with st.container(horizontal_alignment='center'):
            st.toggle('Gallery', on_change=reset_pic, key='show_gallery')

        with st.container(horizontal=True, horizontal_alignment='center', width='stretch'):
            if st.session_state.show_gallery:
                if not st.session_state.simple_edit:
                    a_options = {
                        "a_true": "✨",
                        "a_false": "🚫"
                    }

                    debut_options = {
                        "AV Debut": "🆕",
                        "Not Debut": "❎"
                    }

                    if 'Want to Watch' in film['Tags'] or 'Downloaded' in film['Tags']:
                        flag_options = {
                            "Downloaded": "📥",
                            "Want to Watch": "👁️",
                            "Delete Both": "🧹"
                        }
                    else:
                        flag_options = {
                            "Downloaded": "📥",
                            "Want to Watch": "👁️",
                            "Not Both": "❌"
                        }

                    if film['A-Detector']:
                        a_select = 'a_true'
                    else:
                        a_select = 'a_false'
                    a_result = radial_menu(
                        data={"options": a_options, "selection": a_select},
                        default={"selection": a_select},
                        on_selection_change=lambda: None,
                        key=f"a_menu_{filtered_index}",
                    )

                    if 'AV Debut' in film['Tags']:
                        debut_select = 'AV Debut'
                    else:
                        debut_select = 'Not Debut'
                    debut_result = radial_menu(
                        data={"options": debut_options, "selection": debut_select},
                        default={"selection": debut_select},
                        on_selection_change=lambda: None,
                        key=f"debut_menu_{filtered_index}",
                    )

                    if 'Want to Watch' in film['Tags']:
                        flag_select = 'Want to Watch'
                    elif 'Downloaded' in film['Tags']:
                        flag_select = 'Downloaded'
                    else:
                        flag_select = 'Not Both'
                    flag_result = radial_menu(
                        data={"options": flag_options, "selection": flag_select},
                        default={"selection": flag_select},
                        on_selection_change=lambda: None,
                        key=f"flag_menu_{filtered_index}",
                    )

                    if a_result.selection:
                        if a_result.selection == 'a_true':
                            a_value = True
                        else:
                            a_value = False
                        if a_value != film['A-Detector']:
                            row = filtered_index + 2
                            film_worksheet().update(f'K{row}:K{row}', [[a_value]])
                            df.at[filtered_index, 'A-Detector'] = a_value   
                            st.session_state.film_df = values_handling(df,'film')
                            st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                            st.session_state.filtered_film_data.at[filtered_index, 'A-Detector'] = a_value
                            st.toast(f'✨ {film["Code"]} is {a_value}!')
                            time.sleep(.5)
                            st.rerun()
                            
                    if debut_result.selection:
                        row = filtered_index + 2
                        if debut_result.selection == 'AV Debut' and 'AV Debut' not in film['Tags']:
                            if film['Tags'] == 'No Tags':
                                tag_text = 'AV Debut'
                            else:
                                tag_text = film['Tags'] + ', AV Debut'
                            film_worksheet().update(f'F{row}:F{row}', [[tag_text]])
                            df.at[filtered_index, 'Tags'] = tag_text
                            st.session_state.film_df = values_handling(df,'film')
                            st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                            st.session_state.filtered_film_data.at[filtered_index, 'Tags'] = tag_text
                            st.toast(f'👁️ {film["Code"]} is listed to watch!')
                            time.sleep(.5)
                            st.rerun()
                        elif debut_result.selection == 'Not Debut' and 'AV Debut' in film['Tags']:
                            tags = film['Tags'].split(', ')
                            tag_text = ', '.join(tag for tag in tags if tag not in {'AV Debut'}) or 'No Tags'

                            film_worksheet().update(f'F{row}:F{row}', [[tag_text]])
                            df.at[filtered_index, 'Tags'] = tag_text
                            st.session_state.film_df = values_handling(df,'film')
                            st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                            st.session_state.filtered_film_data.at[filtered_index, 'Tags'] = tag_text
                            st.toast(f'🧹🆕 {film["Code"]} tags removed!')
                            time.sleep(.5)
                            st.rerun()
                    
                    if flag_result.selection:
                        row = filtered_index + 2
                        if flag_result.selection == 'Want to Watch' and "Want to Watch" not in film['Tags']:
                            if film['Tags'] == 'No Tags':
                                tag_text = 'Want to Watch'
                            elif 'Downloaded' in film['Tags']:
                                tag_text = film['Tags'].replace('Downloaded', 'Want to Watch')
                            else:
                                tag_text = film['Tags'] + ', Want to Watch'
                            film_worksheet().update(f'F{row}:F{row}', [[tag_text]])
                            df.at[filtered_index, 'Tags'] = tag_text
                            st.session_state.film_df = values_handling(df,'film')
                            st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                            st.session_state.filtered_film_data.at[filtered_index, 'Tags'] = tag_text
                            st.toast(f'👁️ {film["Code"]} is listed to Want to watch!')
                            time.sleep(.5)
                            st.rerun()
                        elif flag_result.selection == 'Downloaded' and "Downloaded" not in film['Tags']:
                            if film['Tags'] == 'No Tags':
                                tag_text = 'Downloaded'
                            elif 'Want to Watch' in film['Tags']:
                                tag_text = film['Tags'].replace('Want to Watch', 'Downloaded')
                            else:
                                tag_text = film['Tags'] + ', Downloaded'
                            film_worksheet().update(f'F{row}:F{row}', [[tag_text]])
                            df.at[filtered_index, 'Tags'] = tag_text
                            st.session_state.film_df = values_handling(df,'film')
                            st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                            st.session_state.filtered_film_data.at[filtered_index, 'Tags'] = tag_text
                            st.toast(f'📥 {film["Code"]} is listed to Downloaded!')
                            time.sleep(.5)
                            st.rerun()
                        elif flag_result.selection == 'Delete Both' and ( "Want to Watch" in film['Tags'] or "Downloaded" in film['Tags']):
                            tags = film['Tags'].split(', ')
                            tag_text = ', '.join(tag for tag in tags if tag not in {'Downloaded', 'Want to Watch'}) or 'No Tags'
                            film_worksheet().update(f'F{row}:F{row}', [[tag_text]])
                            df.at[filtered_index, 'Tags'] = tag_text
                            st.session_state.film_df = values_handling(df,'film')
                            st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                            st.session_state.filtered_film_data.at[filtered_index, 'Tags'] = tag_text
                            st.toast(f'🧹📥👁️ {film["Code"]} tags removed!')
                            time.sleep(.5)
                            st.rerun()

        if film['Release Date'] != '?':
            release_date_text = datetime.strptime(film['Release Date'], '%d/%m/%Y').strftime("%b, %d %Y")
        else:
            release_date_text = '?'

        st.markdown(info_row('', ''), unsafe_allow_html=True)
        st.markdown(info_row('Title', film['Title']), unsafe_allow_html=True)
        st.markdown(info_row('Release Date', release_date_text), unsafe_allow_html=True)

        icons = ''
        colors = ''
        if film['Info'] == 'Goat':
            icons = '🟣'
            colors = 'violet'
        elif film['Info'] == 'Decent':
            icons = '🟢'
            colors = 'green'
        elif film['Info'] == 'Great':
            icons = '🔵'
            colors = 'blue'
        elif film['Info'] == 'Bad':
            icons = '🟠'
            colors = 'orange'
        else:
            icons = '🔴'
            colors = 'red'

        st.markdown(
            info_row('Status', film['Info'], icon=icons, color=colors,
                    star=film['A-Detector'] == 1),
            unsafe_allow_html=True
        )
        st.markdown('### Actress')
        if st.session_state.simple_edit:
            selected_actress = st.multiselect(
                'Actress:red[*]', 
                options = ACTRESS_OPTS, 
                default = [
                    j.strip() for j in film['Actress Name'].split(',')
                    if j.strip() in ACTRESS_OPTS
                ]
            )

            edited_actress = ", ".join(selected_actress)

            matched_selected = actress_df[actress_df['Name (Alphabet)'].isin(selected_actress)]
            if "Not Listed" not in matched_selected['Name (Alphabet)'] and "Many" not in matched_selected['Name (Alphabet)']:
                if len(matched_selected)>2:
                    is_center = 'center'
                else:
                    is_center = 'left'
                with st.container(horizontal=True, horizontal_alignment=is_center):
                    for idx in matched_selected.index:
                        actress_name = matched_selected['Name (Alphabet)'].loc[idx]
                        container_key = f"{actress_name}_{st.session_state.filtered_data_position}_{idx}"
                        status_color = "#FFD700" if matched_selected['Review'].loc[idx] == 'S-Tier' else "#9b59b6" if matched_selected['Review'].loc[idx] == 'A-Tier' else "#3498db" if matched_selected['Review'].loc[idx] == 'B-Tier' else "#2ecc71" if matched_selected['Review'].loc[idx] == 'C-Tier' else '#e67e22' if matched_selected['Review'].loc[idx] == 'D-Tier' else "#ff8c42" if matched_selected['Review'].loc[idx] == 'E-Tier' else "#e74c3c" if matched_selected['Review'].loc[idx] == 'F-Tier' else "#8b0000" if matched_selected['Review'].loc[idx] == 'Drop' else '#7f8c8d'

                        with st.container(width=80, key=container_key):
                            # Display image as circle using HTML
                            st.markdown(f"""
                                <div style="
                                    width: 70px;
                                    height: 70px;
                                    border-radius: 50%;
                                    overflow: hidden;
                                    display: flex;
                                    justify-content: center;
                                    align-items: center;
                                    margin: 0 auto 8px auto;
                                    background: white;
                                    border: 1.5px solid {status_color};
                                ">
                                    <img src="{matched_selected['Picture'][idx]}" 
                                        style="
                                            width: 100%;
                                            height: 100%;
                                            object-fit: cover;
                                        ">
                                </div>
                                <div style="
                                    color: #9B9EA8;
                                    text-align: center;
                                    font-size: 12px;
                                    line-height: 1;
                                    margin-bottom: 3px;
                                    margin-top: 0px;
                                ">
                                    {matched_selected['Name (Alphabet)'][idx]}
                                </div>
                            """, unsafe_allow_html=True)
                            
        
        else:
            unmatched_actress_list = []
            actress_list = film['Actress Name'].split(', ')
            matching_actresses = actress_df[actress_df['Name (Alphabet)'].isin(actress_list)]
            for actress in actress_list:
                if actress not in matching_actresses['Name (Alphabet)'].values and actress not in ['Not Listed', 'Many']:
                    unmatched_actress_list.append(actress)

            if len(actress_list)>2:
                is_center = 'center'
            else:
                is_center = 'left'

            st.markdown(f"""
                <style>
                [class*="st-key-actress_scroll"] {{
                    flex-wrap: nowrap !important;
                    overflow-x: auto !important;
                    overflow-y: hidden;
                    justify-content: {'safe center' if is_center == 'center' else 'flex-start'} !important;
                    padding-bottom: 6px;
                    scrollbar-width: thin;
                }}
                [class*="st-key-actress_scroll"] > * {{
                    flex: 0 0 auto !important;
                }}
                </style>
                </style>
            """, unsafe_allow_html=True)

            with st.container(horizontal=True, horizontal_alignment=is_center, key=f'actress_scroll_{st.session_state.filtered_data_position}'):
                if not matching_actresses.empty:
                    for idx in matching_actresses.index:
                        actress_name = matching_actresses['Name (Alphabet)'][idx]
                        container_key = f"{actress_name}_{st.session_state.filtered_data_position}_{idx}"
                        status_color = "#FFD700" if matching_actresses['Review'][idx] == 'S-Tier' else "#9b59b6" if matching_actresses['Review'][idx] == 'A-Tier' else "#3498db" if matching_actresses['Review'][idx] == 'B-Tier' else "#2ecc71" if matching_actresses['Review'][idx] == 'C-Tier' else '#e67e22' if matching_actresses['Review'][idx] == 'D-Tier' else "#ff8c42" if matching_actresses['Review'][idx] == 'E-Tier' else "#e74c3c" if matching_actresses['Review'][idx] == 'F-Tier' else "#8b0000" if matching_actresses['Review'][idx] == 'Drop' else '#7f8c8d'

                        with st.container(width=80, key=container_key):
                            # Display image as circle using HTML
                            st.markdown(f"""
                                <div style="
                                    width: 70px;
                                    height: 70px;
                                    border-radius: 50%;
                                    overflow: hidden;
                                    display: flex;
                                    justify-content: center;
                                    align-items: center;
                                    margin: 0 auto 8px auto;
                                    background: white;
                                    border: 1.5px solid {status_color};
                                ">
                                    <img src="{matching_actresses['Picture'][idx]}" 
                                        style="
                                            width: 100%;
                                            height: 100%;
                                            object-fit: cover;
                                        ">
                                </div>
                            """, unsafe_allow_html=True)
                            
                            # Button
                            if st.button(actress_name, width='stretch', type='tertiary', key=f"actress_matched_{actress_name}_{idx}", on_click=reset_page):
                                st.session_state.viewing_film_index = None
                                st.session_state.editing_film_index = None
                                st.session_state.search_text = actress_name
                                st.session_state.set_search = True
                                st.session_state.scroll_to_top = True
                                st.rerun()
                    
                if unmatched_actress_list:
                    for actress in unmatched_actress_list:
                        with st.container(width=80, key=actress):
                            # Display image as circle using HTML
                            st.markdown(f"""
                                <div style="
                                    width: 70px;
                                    height: 70px;
                                    border-radius: 50%;
                                    overflow: hidden;
                                    display: flex;
                                    justify-content: center;
                                    align-items: center;
                                    margin: 0 auto 8px auto;
                                    background: white;
                                    border: 1.5px solid #7f8c8d;
                                ">
                                    <img src="{st.secrets.indicators.PLACEHOLDER_IMG}" 
                                        style="
                                            width: 100%;
                                            height: 100%;
                                            object-fit: cover;
                                        ">
                                </div>
                            """, unsafe_allow_html=True)
                            
                            # Button
                            if st.button(f':violet[{actress}]', width='stretch', type='tertiary', key=f"actress_unmatched_{actress}", on_click=reset_page):
                                st.session_state.viewing_film_index = None
                                st.session_state.editing_film_index = None
                                st.session_state.search_text = actress
                                st.session_state.set_search = True
                                st.session_state.scroll_to_top = True
                                st.rerun()

                if 'Many' in film['Actress Name']:
                    with st.container(width=80):
                        st.markdown(f"""
                            <div style="
                                width: 70px;
                                height: 70px;
                                border-radius: 50%;
                                overflow: hidden;
                                display: flex;
                                justify-content: center;
                                align-items: center;
                                margin: 0 auto 8px auto;
                                background: white;
                            ">
                                <img src="{st.secrets.indicators.PLACEHOLDER_IMG}" 
                                    style="
                                        width: 100%;
                                        height: 100%;
                                        object-fit: cover;
                                    ">
                            </div>
                        """, unsafe_allow_html=True)
                        if st.button('Many', width='stretch', type='tertiary', key="actress_matched_many_profile", on_click=reset_page):
                            st.session_state.viewing_film_index = None
                            st.session_state.editing_film_index = None
                            st.session_state.search_text = 'Many'
                            st.session_state.set_search = True
                            st.session_state.scroll_to_top = True
                            st.rerun()
                if 'Not Listed' in film['Actress Name']:
                    with st.container(width=80):
                        st.markdown(f"""
                            <div style="
                                width: 70px;
                                height: 70px;
                                border-radius: 50%;
                                overflow: hidden;
                                display: flex;
                                justify-content: center;
                                align-items: center;
                                margin: 0 auto 8px auto;
                                background: white;
                            ">
                                <img src="{st.secrets.indicators.PLACEHOLDER_IMG}" 
                                    style="
                                        width: 100%;
                                        height: 100%;
                                        object-fit: cover;
                                    ">
                            </div>
                        """, unsafe_allow_html=True)
                        if st.button('Not Listed', width='stretch', type='tertiary', key="actress_matched_not_listed_profile", on_click=reset_page):
                            st.session_state.viewing_film_index = None
                            st.session_state.editing_film_index = None
                            st.session_state.search_text = 'Not Listed'
                            st.session_state.set_search = True
                            st.session_state.scroll_to_top = True
                            st.rerun()

        st.markdown('### Score')
        parsed = parse_score(film['Score'])
        if parsed:
            scene, story, acting = parsed
            if st.session_state.rating_film or st.session_state.simple_edit:
                new_scene = st.slider("🎬 Scene", 0, 100, int(scene))
                new_story = st.slider("📝 Story", 0, 100, int(story))
                new_acting = st.slider("👩‍🎤 Acting", 0, 100, int(acting))
                new_value = f'{new_scene}/{new_story}/{new_acting}'
                skor = hitung_skor(new_acting, new_scene, new_story)
                if not st.session_state.simple_edit:
                    if skor>=90:
                        edited_info = 'Goat'
                    elif skor >= 80:
                        edited_info = 'Great'
                    elif skor >= 50:
                        edited_info = 'Decent'
                    elif skor > 0:
                        edited_info = 'Bad'
                    else:
                        edited_info = 'Not Watched'
                    with st.container(horizontal=True):
                        if st.button('💾', key='save_rating', width='stretch'):
                            df.at[filtered_index, 'Score'] = new_value
                            df.at[filtered_index, 'Info'] = edited_info
                            st.session_state.film_df = values_handling(df,'film')
                            st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                            st.session_state.filtered_film_data.at[filtered_index, 'Score'] = new_value
                            st.session_state.filtered_film_data.at[filtered_index, 'Info'] = edited_info
                            row = filtered_index + 2
                            new_row = df.loc[filtered_index].tolist()
                            new_row[-2] = bool(new_row[-2])
                            film_worksheet().update(f'A{row}:L{row}', [new_row])
                            st.session_state.rating_film = False
                            st.toast(f'✨ {film["Code"]} is {new_value}!')
                            time.sleep(.5)
                            st.rerun()
                        if st.button('❌', key='cancel_rating', width='stretch'):
                            st.session_state.rating_film = False
                            st.rerun()
            else:
                skor = hitung_skor(acting, scene, story)
                if st.session_state.show_gallery:
                    st.markdown("""
                        <style>
                        .st-key-rating_row {
                            align-items: stretch !important;
                        }
                        .st-key-rating_row > div {
                            display: flex;
                        }
                        .st-key-rating_row .stButton,
                        .st-key-rating_row .stButton > button {
                            height: 100% !important;
                        }
                        </style>
                    """, unsafe_allow_html=True)

                    with st.container(horizontal=True, key='rating_row'):
                        rating_card(skor, scene, story, acting)
                        if st.button('✏️', key='rating_edit'):
                            st.session_state.rating_film = True
                            st.rerun()
                else:
                    rating_card(skor, scene, story, acting)

        else:
            st.caption('No score yet')

        if st.session_state.simple_edit:
            if 'a_button' not in st.session_state:
                st.session_state.a_button = None
            
            if st.session_state.first_load_a:
                if film['A-Detector']:
                    st.session_state.a_button = 'primary'
                else:
                    st.session_state.a_button = 'secondary'
                st.session_state.first_load_a = False

            if skor>=90:
                edited_info = 'Goat'
                icon = '🟣'
                color = 'violet'
            elif skor >= 80:
                edited_info = 'Great'
                icon = '🔵'
                color = 'blue'
            elif skor >= 50:
                edited_info = 'Decent'
                icon = '🟢'
                color = 'green'
            elif skor > 0:
                edited_info = 'Bad'
                icon = '🟠'
                color = 'orange'
            else:
                edited_info = 'Not Watched'
                icon = '🔴'
                color = 'red'

            st.write(f':{color}-background[:{color}[{icon} {edited_info}]]')
            st.button('✨', type=st.session_state.a_button, on_click=set_a_button_type, width='stretch')
            
            if edited_info != 'Not Watched':
                new_review = []
                actress_list = [
                    a for a in selected_actress
                    if a.strip().lower() not in ['Many', 'Not Listed']
                ]
                matching_actresses = actress_df[actress_df['Name (Alphabet)'].isin(actress_list)]

                for i in matching_actresses.index:
                    review_index = REVIEW_OPTS.index(actress_df['Review'].iloc[i]) if actress_df['Review'].iloc[i] in REVIEW_OPTS else 0
                    with st.container(horizontal=True):
                        with st.container(width=80):
                            st.image(actress_df['Picture'].iloc[i],width=80)
                        with st.container():
                            new_review.append((i,st.selectbox(f'Review "{actress_df["Name (Alphabet)"].iloc[i]}"', options=REVIEW_OPTS, index=review_index, key=f'review_actress_{i}')))
        
        st.markdown('### Tags')
        if st.session_state.simple_edit:
            if film['Tags'] == 'No Tags':
                tags = []
            else:
                tags = [
                    j.strip() for j in film['Tags'].split(',')
                    if j.strip() in TAGS_OPTS
                ]

            edited_selected_tags = st.multiselect(
                'Tags', 
                options=TAGS_OPTS, 
                default=tags, 
                key=f'film_Tags_{filtered_index}'
            )

            if edited_selected_tags:
                edited_tags = ', '.join(edited_selected_tags)
            else:
                edited_tags = 'No Tags'

            st.write(edited_tags)
        else:
            tags = film['Tags'].split(', ')

            st.pills("Tags", tags, label_visibility='collapsed', disabled=(True if 'No Tags' in tags else False), on_change=set_tags, key='pill_tag')

        st.markdown('---')
        if film['Link'] == '--' :
            film_url = 'https://www.google.com/search?q='
            if 'WEST-' not in film['Code']:
                url_text = film['Code'].split('-')
                total = len(url_text)
                for i in range(total):
                    if i+1 != total:
                        film_url += url_text[i] + '+'
                    else:
                        film_url += url_text[i] + '+jav+video'
            else:
                url_text = film['Title'].lower().split(' ')
                total = len(url_text)
                for i in range(total):
                    if i+1 != total:
                        film_url += url_text[i] + '+'
                    else:

                        film_url += url_text[i] + '+porn'

        else:
            film_url = film['Link']

        st.link_button("🎬 Preview", film_url, width='stretch', type='primary')
        if st.session_state.simple_edit:
            if st.button('Advanced Edit', width='stretch'):
                st.session_state.editing_film_index = st.session_state.filtered_data_position
                st.session_state.viewing_film_index = st.session_state.filtered_data_position
                st.toast('✏️ Advanced Edit Mode!')
                time.sleep(.5)
                st.rerun()
        with st.container(key='view_film_edit_container_button', horizontal=True):
            if st.session_state.simple_edit:
                if st.button('💾 Save', width='stretch'):
                    df.at[filtered_index, 'Actress Name'] = edited_actress
                    df.at[filtered_index, 'Info'] = edited_info
                    df.at[filtered_index, 'Tags'] = edited_tags
                    df.at[filtered_index, 'Score'] = new_value
                    if st.session_state.a_button == 'primary':
                        df.at[filtered_index, 'A-Detector'] = bool(True)
                    else:
                        df.at[filtered_index, 'A-Detector'] = bool(False)

                    st.session_state.film_df = values_handling(df,'film')
                    if edited_info != 'Not Watched':
                        if 'Not Listed' not in selected_actress and 'Many' not in selected_actress:
                            for review in new_review:
                                actress_df.at[review[0], 'Review'] = review[1]
                                actress_worksheet().update(f'A{int(review[0]+2)}', review[1])

                    new_row = df.loc[filtered_index].tolist()
                    new_row[-2] = bool(new_row[-2])
                    st.session_state.filtered_film_data.iloc[st.session_state.filtered_data_position] = new_row 

                    row = filtered_index + 2

                    film_worksheet().update(f'A{row}:L{row}', [new_row])

                    st.session_state.simple_edit = False
                    st.session_state.first_load_a = True
                    st.session_state.rating_film = False
                    st.toast('✅ Edit saved successfully!')
                    time.sleep(.5)
                    st.rerun()
                if st.button('❌ Cancel Edit', width='stretch'):
                    st.session_state.simple_edit = False
                    st.session_state.first_load_a = True
                    st.session_state.rating_film = False

                    st.toast('❌ Close View Mode!')
                    time.sleep(.5)
                    st.rerun()
            else:
                if st.button('✏️ Edit', width='stretch', key='edited', on_click=set_edit):
                    # st.session_state.editing_film_index = st.session_state.filtered_data_position
                    st.session_state.viewing_film_index = st.session_state.filtered_data_position
                    st.toast('✏️ Edit Mode!')
                    time.sleep(.5)
                    st.rerun()
                if st.button('❌ Close', width='stretch'):
                    st.session_state.viewing_film_index = None
                    st.session_state.editing_film_index = None
                    st.session_state.first_load_a = True
                    st.toast('❌ Close View Mode!')
                    time.sleep(.5)
                    st.rerun()

    def show_edit_film(film, index):
        info_opt = [opt.split(' ',1)[1] for opt in INFO_OPTS]
        info_index = info_opt.index(film['Info']) if film['Info'] in info_opt else 0
        with st.container(horizontal_alignment='center'): 
            st.markdown(f"### ✏️ Editing: {film['Code']}")

            if st.session_state.show_gallery:
                if 'prev_pic' not in st.session_state:  
                    st.session_state.prev_pic = 0
                
                pics = [film['Picture']]
                if film['Preview Picture'] != 'No Picture' and film['Preview Picture'] != '--':
                    pics.extend(film['Preview Picture'].split(', '))
                count = len(pics)

                st.markdown(
                    """
                    <style>
                    div[data-testid="stVerticalBlock"] { padding-top: 0rem; padding-bottom: 0rem; }

                    .img-fit {
                        margin-top: -13px; 
                        padding-top: 0; 
                        display: flex;             /* gunakan flexbox */
                        justify-content: center;   /* horizontal center */
                        align-items: center;       /* vertical center jika container tinggi ditentukan */
                        background-color: #ffffff;
                        border-radius: 5px;
                        margin-bottom: 15px;
                    }

                    .img-fit img {
                        max-width: 100%;
                        height: 350px;
                        width: auto;
                        object-fit: contain;
                        display: none;  /* default hidden semua gambar */
                    }

                    .img-fit img.active {
                        display: block; /* hanya gambar active yang terlihat */
                    }
                    </style>
                    """,
                    unsafe_allow_html=True
                )

                # HTML untuk semua gambar, preload semuanya
                img_html = '<div class="img-fit">'
                for i, pic in enumerate(pics):
                    active_class = 'active' if i == st.session_state.prev_pic else ''
                    img_html += f'<img src="{pic}" class="{active_class}" id="img_{i}">'
                img_html += '</div>'

                st.markdown(img_html, unsafe_allow_html=True)


                with st.container(horizontal=True):
                    # Tombol navigasi
                    st.button('⬅️ Previous', disabled=(st.session_state.prev_pic == 0), args=(st.session_state.prev_pic - 1,count), on_click=set_prev_pic, width='stretch')
                    st.button('➡️ Next', disabled=(st.session_state.prev_pic == count-1), args=(st.session_state.prev_pic + 1,count), on_click=set_prev_pic, width='stretch')
            else:
                st.image(film['Picture'], width=250)

            with st.container(horizontal=True, horizontal_alignment='center'):
                st.toggle('Gallery', on_change=reset_pic, key='show_gallery')

        new_pic = st.text_input('Change Image', placeholder='Enter your poster url link...', key=f'film_picture_{index}')
        if new_pic:
            with st.container(horizontal_alignment='center'):
                st.image(new_pic, width=250)
    
        
        st.subheader("Basic Information")
        edited_a = st.toggle('✨', value=film['A-Detector'])
            
        
        film_link = film['Link']

        if film_link == '--':
            film_link = ''
        
        edited_link = st.text_input('Link Page', key=f'film_link_{index}', placeholder='https://...', value=film_link)
            # st.markdown('<p style="font-size: 14px;">Link Page</p>', unsafe_allow_html=True)
            # edited_link = st.text_input('Link Page', key=f'film_link_{index}', placeholder='https://...', value=film_link, disabled=True)
            # edited_link = film_link

        if edited_link == '':
            edited_link = '--'  

        selected_actress = st.multiselect(
            'Actress:red[*]', 
            options = ACTRESS_OPTS, 
            default = [
                j.strip() for j in film['Actress Name'].split(',')
                if j.strip() in ACTRESS_OPTS
            ]
        )

        edited_actress = ", ".join(selected_actress)

        if st.checkbox('New Actress', key='new_actress_check'):
            edited_actress = '?'
            edited_actress_input = st.text_input('New Actress Name*', placeholder='Alphabet, Kanji')
            if edited_actress_input:
                try:
                    edited_actress_name, edited_actress_kanji = edited_actress_input.split(', ')
                    st.write('Name: ', edited_actress_name)
                    st.write('Kanji: ', edited_actress_kanji)
                except Exception as e:
                    st.error(f'Error new actress: {e}')
        elif selected_actress:
            edited_actress = ", ".join(selected_actress)
            edited_actress_input = '?'
        else:
            edited_actress = 'Not Listed'
            edited_actress_input = '?'

        edited_code = st.text_input('Code:red[*]', placeholder='Enter film code (e.g. MIDV-791)', value=film['Code'], key=f'film_code_{index}')
        edited_code = edited_code.upper().replace(' ','-')

        edited_title = st.text_area('Title:red[*]', placeholder='Enter film title..', value=film['Title'], key=f'film_title_{index}')
        
        if film['Release Date'] == '?':
            release_date = date.today()
        else:
            release_date = datetime.strptime(film["Release Date"], "%d/%m/%Y").date()

        edited_release_date = st.date_input('Release Date', value=release_date, min_value=date(1980,1,1), disabled=(film['Release Date'] == '?'))

        if st.checkbox('No Info', value=(film['Release Date'] == '?'), key=f'check_release_date_{index}'):
            edited_release_date = '?'
            edited_status = '?'
        else:
            if edited_release_date < date.today():
                edited_status = 1
            else:
                edited_status = 0
            edited_release_date = edited_release_date.strftime('%d/%m/%Y')

        
        st.markdown(f'### Score')
        parsed = parse_score(film['Score'])
        if parsed:
            scene, story, acting = parsed
            edited_scene = st.slider("🎬 Scene", 0, 100, int(scene), key='edited_scene')
            edited_story = st.slider("📝 Story", 0, 100, int(story), key='edited_story')
            edited_acting = st.slider("👩‍🎤 Acting", 0, 100, int(acting), key='edited_acting')
            edited_value = f'{edited_scene}/{edited_story}/{edited_acting}'
            skor = hitung_skor(edited_acting, edited_scene, edited_story)
            if skor>=90:
                edited_info = 'Goat'
            elif skor >= 80:
                edited_info = 'Great'
            elif skor >= 50:
                edited_info = 'Decent'
            elif skor > 0:
                edited_info = 'Bad'
            else:
                edited_info = 'Not Watched'

        if skor>=90:
            edited_info = 'Goat'
            icon = '🟣'
            color = 'violet'
        elif skor >= 80:
            edited_info = 'Great'
            icon = '🔵'
            color = 'blue'
        elif skor >= 50:
            edited_info = 'Decent'
            icon = '🟢'
            color = 'green'
        elif skor > 0:
            edited_info = 'Bad'
            icon = '🟠'
            color = 'orange'
        else:
            edited_info = 'Not Watched'
            icon = '🔴'
            color = 'red'

        with st.container(horizontal=True, vertical_alignment='bottom'):
            st.markdown('### Status')
            st.write(f':{color}-background[:{color}[{icon} {edited_info}]]')

        if edited_info == 'Decent' or edited_info == 'Goat' or edited_info == 'Bad' or edited_info == 'Great':
            if 'Not Listed' not in selected_actress and 'Many' not in selected_actress:
                new_review = []
                actress_list = selected_actress
                matching_actresses = actress_df[actress_df['Name (Alphabet)'].isin(actress_list)]

                for i in matching_actresses.index:
                    review_index = REVIEW_OPTS.index(actress_df['Review'].iloc[i]) if actress_df['Review'].iloc[i] in REVIEW_OPTS else 0
                    with st.container(horizontal=True):
                        with st.container(width=80):
                            st.image(actress_df['Picture'].iloc[i],width=80)
                        with st.container():
                            new_review.append((i,st.selectbox(f'Review "{actress_df["Name (Alphabet)"].iloc[i]}"', options=REVIEW_OPTS, index=review_index, key=f'review_{index}_{i}')))

        if film['Tags'] == 'No Tags':
            tags = []
        else:
            tags = [
                j.strip() for j in film['Tags'].split(',')
                if j.strip() in TAGS_OPTS
            ]

        edited_selected_tags = st.multiselect(
            'Tags', 
            options=TAGS_OPTS, 
            default=tags, 
            key=f'film_Tags_{index}'
        )

        if edited_selected_tags:
            edited_tags = ', '.join(edited_selected_tags)
        else:
            edited_tags = 'No Tags'

        st.write(edited_tags)

        st.markdown('### Gallery')
        
        # Tombol aksi
        if 'delete_btn' not in st.session_state:
            st.session_state.delete_btn = False

        with st.container(horizontal=True):
            if st.button("💾 Save", width='stretch', type="primary", key=f"save_{index}"):
                join_code = edited_code.upper()
                clean_code = re.sub(r'[^\w]', '', join_code)
                clean_code = "N" + clean_code

                old_filename = str(film['Picture']).split('/')[-1]
                old_public_id = old_filename.split('.')[0]

                if ((edited_actress!='?')or(edited_actress_input!='?')):
                    if edited_actress_input!='?':
                        # Create edited row data
                        edited_row = [
                            'Not Checked',
                            st.secrets.indicators.PLACEHOLDER_IMG,
                            edited_actress_name,
                            edited_actress_kanji,
                            '?',
                            '?',
                            '?',
                            '?',
                            '? cm',
                            '--',
                            '?',
                            '?',
                            '?',
                            'Active',
                            '--'
                        ]

                        new_actress_df = pd.DataFrame([edited_row], columns=actress_df.columns)
                        # Add to DataFrame
                        edited_name_kanji = new_actress_df['Name (Kanji)'].iloc[0]
                        df_actress = st.session_state.actress_df

                        if edited_name_kanji in df_actress['Name (Kanji)'].values:
                            st.warning(f"⚠️ Actress '{edited_name_kanji}' already exist in database with name!")
                            st.stop()
                        else:
                            df_actress = pd.concat([df_actress, new_actress_df], ignore_index=True)   
                            df_actress = df_actress.sort_values('Name (Alphabet)', key=lambda col: col.str.lower(), ascending=True, ignore_index=True)
                            # Update ke Google Sheets
                            update_google_sheets(edited_row,'add',0)
                            st.success("✅ edited actress added successfully to Google Sheets!")
                            st.session_state.actress_df = values_handling(df_actress,'actress')  # Update session state
                        edited_actress = edited_actress_name
                # kalau cuma ganti foto
                if new_pic and (edited_code.upper() == film['Code']):
                    if pd.notna(film['Picture']) and film['Picture'] and "placeholder" not in str(film['Picture']).lower() and "pics.dmm.co.jp" not in str(film['Picture']).lower():
                        try:
                            delete_cloudinary_image(old_public_id)
                        except Exception as e:
                            st.warning(f"Could not delete old image: {e}")
                            st.stop()
                    if 'WEST-' not in film['Code']:
                        final_picture_url = upload_to_database(new_pic, clean_code)
                    else:
                        final_picture_url = new_pic

                    if not final_picture_url:
                        st.error("Failed to upload new image")
                        st.stop()
                    st.toast('ℹ️ Photo Changed!')
                # kalau ganti foto dan code
                elif new_pic and (film['Code'] != edited_code.upper()):
                    if pd.notna(film['Picture']) and film['Picture'] and "placeholder" not in str(film['Picture']).lower() and "pics.dmm.co.jp" not in str(film['Picture']).lower():
                        try:
                            delete_cloudinary_image(old_public_id)
                        except Exception as e:
                            st.warning(f"Could not delete old image: {e}")
                            st.stop()

                        if 'WEST-' not in film['Code']:
                            final_picture_url = upload_to_database(new_pic, clean_code)
                        else:
                            final_picture_url = new_pic

                        if not final_picture_url:
                            st.error("Failed to upload new image")
                            st.stop()
                    st.toast('ℹ️ Photo and Code Changed!')
                # kalau cuma ganti code
                elif not new_pic and (film['Code'] != edited_code.upper()):
                    if pd.notna(film['Picture']) and film['Picture'] and "placeholder" not in str(film['Picture']).lower() and "pics.dmm.co.jp" not in str(film['Picture']).lower() and 'WEST-' not in film['Code']:
                        try:
                            final_picture_url = rename_cloudinary_image(old_public_id, clean_code)
                        except Exception as e:
                            st.warning(f'Could not rename old image: {e}')
                            st.stop()
                    else:
                        final_picture_url = film['Picture']
                    st.toast('ℹ️ Code Changed!')
                else:
                    final_picture_url = film['Picture']
                    st.toast('ℹ️ Nothing Changed!')
                
                # Update data di DataFrame
                row = index + 2
                new_values = [
                    edited_actress,
                    edited_code,
                    edited_title,
                    edited_release_date,
                    final_picture_url,
                    edited_tags,
                    edited_info,
                    edited_status,
                    edited_link,
                    film['Preview Picture'],
                    edited_a,
                    edited_value
                ]

                if edited_info != 'Not Watched':
                    if 'Not Listed' not in selected_actress and 'Many' not in selected_actress:
                        for review in new_review:
                            actress_df.at[review[0], 'Review'] = review[1]
                            actress_worksheet().update(f'A{int(review[0]+2)}', review[1])
                

                df.loc[index] = new_values
                st.session_state.filtered_film_data = st.session_state.filtered_film_data.drop(columns=['release_date','filtered_date'], errors='ignore')
                st.session_state.filtered_film_data.iloc[st.session_state.filtered_data_position] = new_values

                st.session_state.film_df = values_handling(df,'film')
                st.session_state.editing_film_index = None
                st.session_state.simple_edit = False
                st.session_state.rating_film = False

                st.toast("✅ Data Edited Successfully!")
                film_worksheet().update(f"A{row}:L{row}", [new_values])
                time.sleep(.5)
                st.rerun()
        
            if st.button('❌ Close Edit', width='stretch'):
                st.session_state.editing_film_index = None
                st.session_state.simple_edit = False
                st.session_state.rating_film = False

                st.toast('❌ Close Edit Mode!')
                time.sleep(.5)
                st.rerun()

        if st.session_state.delete_btn == False:
            if st.button("🗑️ Delete Film", width='stretch', type="secondary", key=f"delete_{index}"):
                st.session_state.delete_btn = True
                st.rerun()
        else:
            st.warning('Are you sure want to delete this movie?')
            with st.container(horizontal=True):
                if st.button('Yes', width='stretch'):
                    st.session_state.delete_btn = False
                    delete_film(index)
                    st.rerun()
                if st.button('No', width='stretch'):
                    st.session_state.delete_btn = False
                    st.rerun()
    
    def delete_film(index):
        df = st.session_state.film_df
        film = df.loc[index]
        pic_filename = str(film['Picture']).split('/')[-1]
        pic_id = pic_filename.split('.')[0]

        if 'placeholder' not in pic_id and "pics.dmm.co.jp" not in str(film['Picture']).lower():
            delete_cloudinary_image(pic_id)

        df.drop(index, inplace=True)    
        df.reset_index(drop=True, inplace=True)


        st.session_state.film_df = values_handling(df,'film')
    
        st.session_state.editing_film_index = None
        st.session_state.viewing_film_index = None
        st.toast("✅ Data Deleted Successfully!")
        film_worksheet().delete_row(int(index)+2)
        time.sleep(.5)
        st.rerun()

    @st.dialog("➕ Add New Film", width='small', on_dismiss=close_dialog)
    def add_new_film():
        with st.container(horizontal=True):
            st.session_state.film_simple_edit = st.toggle('Simple Input', value=st.session_state.film_simple_edit)
            is_simple = st.session_state.film_simple_edit

            st.toggle('Western', key='western')

        new_actress_input = '?'

        if st.session_state.get('film_reset', False):
            st.session_state.film_reset = False
            st.session_state.new_actresses = ''
            st.session_state.new_code = ''
            st.session_state.new_release = date.today()
            st.session_state.new_info = INFO_OPTS[0]

        if 'new_film_reset' not in st.session_state:
            st.session_state.new_film_reset = 0
        
        reset_film = st.session_state.new_film_reset

        new_picture = st.text_input('Image', placeholder='Enter your poster URL Link...', key=f'new_film_picture_{reset_film}')
        
        if new_picture:
            with st.container(horizontal_alignment='center'):
                st.image(new_picture, width=200)
        
        if not is_simple:
            if st.session_state.western:
                new_link = '--'
            else:
                new_link = st.text_input('Link Page', key='new_link', placeholder='https://...')
                if not new_link:
                    new_link = '--'

        selected_actress = st.multiselect('Actress:red[*]', key='new_actresses', options=ACTRESS_OPTS)

        if st.checkbox('New Actress', key='new_actress_check'):
            new_actress = '?'
            new_actress_input = st.text_input('New Actress Name*', placeholder='Alphabet, Kanji')
            if new_actress_input:
                new_actress_name, new_actress_kanji = new_actress_input.split(', ')
                st.write('Name: ', new_actress_name)
                st.write('Kanji: ', new_actress_kanji)
        elif selected_actress:
            new_actress = ", ".join(selected_actress)
            new_actress_input = '?'
        else:
            new_actress = '?'
            new_actress_input = '?'

        if st.session_state.western:
            western_df = st.session_state.film_df.loc[st.session_state.film_df['Code'].str.contains('WEST')].copy()
            new_code = 'WEST-' + str(len(western_df)+1).zfill(3)
        else:
            new_code = st.text_input('Code:red[*]', key='new_code', placeholder='MIDV-791, MIDV 791, midv 791 or midv-791')
            new_code = new_code.upper().replace(' ','-')

        if not is_simple:
            new_title = st.text_area('Title:red[*]', key='new_title', placeholder='Enter movie title...')

            if st.session_state.western:
                new_release = '?'
                new_status = '?'
            else:
                new_release = st.date_input('Release Date', key='new_release', min_value=date(1980,1,1))
                if new_release < date.today():
                    new_status = 0
                else:
                    new_status = 1

                if st.checkbox('No Info', key='film_code_check'):
                    new_release = '?'
                    new_status = '?'
                else:
                    st.write(new_release.strftime("%b, %d %Y"))
                    new_release = new_release.strftime('%d/%m/%Y')

            new_tags = st.multiselect('Tags', key='new_tags', options=TAGS_OPTS)

            if st.checkbox('New Tags', key='add_new_tags'):
                new_new_tags = st.text_input('New Tag', placeholder='Enter new tag...', key='add_film_new_tag')
                if new_new_tags != '' or new_new_tags != None:
                    new_tags = new_new_tags
            else:
                new_tags = ', '.join(new_tags)

        new_info = st.selectbox('Info', key='new_info', options=INFO_OPTS)
        new_info = new_info.split(' ',1)[1]

        new_a = st.toggle('✨')

        if is_simple:
            new_link = '--'
            new_title = '--'
            new_release = '?'
            new_status = '?'
            new_tags = 'No Tags'

        with st.container(key='film_new_button'):
            if st.button('💾 Add Film', width='stretch'):
                if new_code and ((new_actress!='?')or(new_actress_input!='?')) and new_title:
                    if new_actress_input!='?':
                        # Create new row data
                        new_row = [
                            'Not Checked',
                            st.secrets.indicators.PLACEHOLDER_IMG,
                            new_actress_name,
                            new_actress_kanji,
                            '?',
                            '?',
                            '?',
                            '?',
                            '? cm',
                            '--',
                            '?',
                            '?',
                            '?',
                            'Active',
                            '--'
                        ]

                        new_row_df = pd.DataFrame([new_row], columns=actress_df.columns)

                        # Add to DataFrame
                        new_name_kanji = new_row_df['Name (Kanji)'].iloc[0]
                        df_actress = st.session_state.actress_df

                        if new_name_kanji in df_actress['Name (Kanji)'].values:
                            st.warning(f"⚠️ Actress '{new_name_kanji}' already exist in database with name!")
                            st.stop()
                        else:
                            df_actress = pd.concat([df_actress, new_row_df], ignore_index=True)   
                            df_actress = df_actress.sort_values('Name (Alphabet)', key=lambda col: col.str.lower(), ascending=True, ignore_index=True)
                            # Update ke Google Sheets
                            update_google_sheets(new_row,'add',0)
                            st.success("✅ New actress added successfully to Google Sheets!")
                            st.session_state.actress_df = values_handling(df_actress,'actress')  # Update session state
                        new_actress = new_actress_name

                    df = st.session_state.film_df
                    new_film_code = new_code

                    if new_film_code in df['Code'].values:
                        st.warning(f'⚠️ Code {new_film_code} already exist in database')
                        st.stop()
                    else:
                        if new_picture:
                            picture_url = new_picture
                            # join_name = new_code.upper()
                            # clean_name = re.sub(r'[^\w]', '', join_name)
                            # clean_name = "N" + clean_name
                            # picture_url = upload_to_database(new_picture, clean_name)
                        else:
                            picture_url = st.secrets.indicators.PLACEHOLDER_IMG_POSTER

                        new_row = [
                            new_actress,
                            new_code,
                            new_title,
                            new_release,
                            picture_url,
                            new_tags,
                            new_info,
                            new_status,
                            new_link,
                            '--',
                            new_a
                        ]

                        new_row_df = pd.DataFrame([new_row], columns=df.columns)

                        df = pd.concat([df, new_row_df], ignore_index=True)

                        st.session_state.film_df = values_handling(df,'film')
                        st.toast("✅ Data Added Successfully!")
                        film_worksheet().append_row(new_row)
                        time.sleep(.5)
                        st.rerun()
                else:
                    st.error('Fill mandatory fields first! (*)')

            if st.button('Close', type='primary', width='stretch'):
                st.rerun()

    @st.dialog("📃 Delete List", width='small', on_dismiss=close_dialog)
    def deleted_list():
        if st.session_state.del_index:
            st.session_state.del_index.sort(reverse=True)
            del_df = st.session_state.film_df
            for i in range(len(st.session_state.del_index)):
                index = st.session_state.del_index[i]
                data = del_df.iloc[index]
                st.write(f"{i+1}. {data['Code']}")
                with st.container(horizontal=True):
                    st.image(data['Picture'], width=150)
                    with st.container():
                        st.write(f'ID : {index}')
                        if st.button('❌', key=f'cancel_{i}', width='stretch'):
                            st.session_state.del_index.pop(i)
                            st.session_state[f'del_film_{index}'] = False
                            st.session_state[f'rec_del_film_{index}'] = False
                            st.rerun()
                st.divider()
            if st.button('Delete Films', type='primary', width='stretch'):
                new_df = del_df.drop(index=st.session_state.del_index).reset_index(drop=True)
                start_row = 1
                end_row = 1 + len(new_df)-1
                film_worksheet().clear()
                data = [new_df.columns.tolist()] + new_df.values.tolist()
                film_worksheet().update(f'A{start_row}:L{end_row}', data)
                st.session_state.film_df = values_handling(new_df, 'Film')
                st.toast('✅ Film deleted successfully!')
                time.sleep(.5)
                st.session_state.quick_del_dialog = False
                st.session_state.del_index = []
                st.rerun()

        else:
            st.info('No Films in the list!')

        if st.button('❌ Close List', width='stretch'):
            st.session_state.quick_del_dialog = False
            st.rerun()


    with st.sidebar:
        if st.session_state.film_layout not in 'Calendar':
            st.subheader('⚙️ Page Option')
            st.session_state.a_pass = st.text_input('🔑', width='stretch')
            with st.container(horizontal=True):
                st.toggle('💯', value=st.session_state.show_score, on_change=set_score_visibility)
                show_a = st.toggle('✨')
                if st.toggle('👨‍👩‍👧‍👦', key='more_three'):
                    mask = df['Actress Name'].fillna('').str.split(',').apply(
                        lambda lst: len([n for n in lst if n.strip()]) > 3
                    )
                    lebih_dari_3 = df[mask]
            if st.session_state.a_pass == st.secrets.indicators.USER_1_DEL_PASS:
                show_a = False
                if st.session_state.del_index:
                    if st.button('Delete List', width='stretch'):
                        st.session_state.quick_del_dialog = True

                if st.session_state.quick_del_dialog == True:
                    deleted_list()
                st.write(':red[\*\*DELETE MODE\*\*]')
            else:
                if 'del_index' not in st.session_state:
                    st.session_state.del_index = []
                st.session_state.del_index = []

    
    st.markdown(
        """
        <style>
        .st-key-film-navbar {
            background-color: #1D546D;
            padding: 5px;
            border-radius: 10px;
        }
        </style>
        """,
        unsafe_allow_html=True
    )
    
    film_navbar = st.container(key='film-navbar', width='stretch', horizontal=True, horizontal_alignment='distribute')

    with film_navbar:
        if st.button('🏠 Home', width='content'):
            st.session_state.first_load_film = True
            return 'home'
        
        with st.container(horizontal_alignment='right', horizontal=True):
            if st.session_state.film_layout != 'Calendar':
                if st.button('📌', width='content'):
                    @st.dialog('Features', width='small')
                    def features(tag_df):
                        with st.expander('Gacha'):
                            if device == 'Device 1':
                                img_width_percentage = 45
                                img_height = 216
                            else:
                                img_width_percentage = 40
                                img_height = 176

                            actress_gacha = st.multiselect('Actress Filter', key='new_actresses_gacha', options=ACTRESS_OPTS)
                            gacha_df = df.copy()
                            if actress_gacha:
                                pattern = '|'.join([f'(?:^|, ){a}(?:,|$)' for a in actress_gacha])
                                gacha_df = gacha_df[(gacha_df['Actress Name'].str.contains(pattern, na=False, regex=True)) & (gacha_df['Info'] == 'Not Watched')]
                            else:
                                gacha_df = gacha_df[gacha_df['Info'] == 'Not Watched']
                            if st.button('Gacha', width='stretch'):
                                random_row = gacha_df.sample(n=1)
                                st.subheader('Result')
                                st.markdown("""
                                    <style>
                                    .centered-container {
                                        display: flex;
                                        justify-content: center;
                                        width: 100%;
                                    }
                                    </style>
                                """, unsafe_allow_html=True)
                                
                                st.markdown(f"""
                                    <div class="centered-container">
                                        <div style="
                                            height: {img_height}px;
                                            width: {img_width_percentage}%;
                                            overflow: hidden;
                                            display: flex;
                                            justify-content: center;
                                            align-items: center;
                                            margin-bottom: 10px;
                                            border-radius: 5px;
                                        ">
                                            <img src="{random_row['Picture'].values[0]}" 
                                                style="
                                                    width: 100%;
                                                    height: 100%;
                                                    object-fit: cover;
                                                    object-position: center;
                                                ">
                                        </div>
                                    </div>
                                """, unsafe_allow_html=True)
                                if random_row['A-Detector'].values[0] == True:
                                    st.markdown(f"<h3 style='text-align: center;'>⭐ {random_row['Code'].values[0]}</h3>", unsafe_allow_html=True)
                                else:
                                    st.markdown(f"<h3 style='text-align: center;'>{random_row['Code'].values[0]}</h3>", unsafe_allow_html=True)
                                st.write('**Title :**', random_row['Title'].values[0])
                                st.write('**Actress :**', random_row['Actress Name'].values[0])
                                st.write('**Review :**', random_row['Info'].values[0])
                                st.link_button('View Film', random_row['Link'].values[0], width='stretch', type='primary')

                        with st.expander('Add Tags'):
                            if st.session_state.get('reset_tag', False):
                                st.session_state.reset_tag = False
                                st.session_state.add_new_tag = ''
                                st.session_state.film_playlist = []
                            new_tag = st.text_input('Tag', placeholder='Enter tag... (tag1, tag2, tag3, ..)', key='add_new_tag')
                            if st.button('Save Tag', width='stretch'):
                                if not new_tag.isspace() and new_tag:
                                    new_tags = []
                                    tag_error = False
                                    new_tag = new_tag.split(', ')

                                    for tag in new_tag:
                                        if tag in st.session_state.tag_df['Tags'].values:
                                            tag_error = True        
                                        else:
                                            new_tags.append([tag])

                                    if not tag_error:
                                        new_tag_df = pd.DataFrame({'Tags': new_tag})
                                        st.session_state.tag_df = pd.concat([tag_df, new_tag_df], ignore_index=True)
                                        tags_worksheet().append_rows(new_tags)
                                        st.session_state.reset_tag = True
                                        st.rerun()
                                    else:
                                        st.warning(f'{tag} already in Tags')
                                else:
                                    st.warning('Tag cannot be empty')
                            
                            opts = st.session_state.tag_df['Tags'].values

                            test_new_tags = st.multiselect(
                                'Test Tags', 
                                options=opts, 
                                key=f'film_playlist'
                            )

                            if st.button('Delete Tags', width='stretch'):
                                if test_new_tags:
                                    tag_df = st.session_state.tag_df
                                    rows_to_delete = tag_df[
                                        tag_df['Tags'].isin(test_new_tags)
                                    ].index.tolist()

                                    for index in sorted(rows_to_delete, reverse=True):
                                        tags_worksheet().delete_row(int(index)+2)

                                    tag_df = tag_df[
                                        ~tag_df['Tags'].isin(test_new_tags)
                                    ].reset_index(drop=True)
                                    st.session_state.tag_df = tag_df
                                    st.session_state.reset_tag = True  
                                    st.rerun()
                                else:
                                    st.warning('No Tags selectec above')
                            st.button('Reset', width='stretch', key='tags_reset_btn')

                        with st.expander('Add Actress', width='stretch'):
                            actress_df = st.session_state.actress_df
                            st.selectbox('Check Actress:', options=sorted(actress_df.loc[~actress_df['Name (Alphabet)'].isin(['Many', 'Not Listed']), 'Name (Alphabet)'].dropna().unique().tolist()))
                            file_upload = st.radio('Upload', options=['Offline', 'Online'], horizontal=True)
                            if file_upload == 'Offline':
                                new_act_pic = st.file_uploader("Image", type=['png', 'jpg', 'jpeg', 'webp'])
                            else:
                                new_act_pic = st.text_input("Image", placeholder='Actress picture link...')

                            if new_act_pic and new_act_pic != '':
                                st.image(new_act_pic, width=80)

                            new_name = st.text_input("Name (Alphabet):red[*]", placeholder="Enter name in alphabet")
                            new_kanji = st.text_input("Name (Kanji):red[*]", placeholder="Enter name in kanji")

                            if st.button('💾 Add Actress', width='stretch'):
                                if new_name != '' and new_kanji != '':
                                    if file_upload == 'Offline' and new_act_pic:
                                        join_name = new_name
                                        clean_name = re.sub(r'[^\w]', '', join_name)
                                        clean_name = "N" + clean_name
                                        picture_url = upload_to_database(new_act_pic, clean_name)
                                    elif file_upload == 'Online' and new_act_pic != '':
                                        picture_url = new_act_pic
                                    else:
                                        picture_url = st.secrets.indicators.PLACEHOLDER_IMG

                                    new_row = [
                                        'Not Checked',
                                        picture_url,
                                        new_name,
                                        new_kanji,
                                        '?',
                                        '?',
                                        '?',
                                        '?',
                                        '? cm',
                                        '--',
                                        '?',
                                        '?',
                                        '?',
                                        'Active',
                                        '--'
                                    ]


                                    if new_kanji in actress_df['Name (Kanji)'].values:
                                        st.warning(f"⚠️ Aktris '{new_kanji}' sudah ada di database!")
                                        st.stop()
                                    else:
                                        new_row_df = pd.DataFrame([new_row], columns=actress_df.columns)
                                        
                                        actress_df = pd.concat([actress_df, new_row_df], ignore_index=True)   
                                        st.session_state.actress_df = values_handling(actress_df,'actress')  # Update session state
                                        actress_worksheet().append_row(new_row)
                                        st.toast('✅ Data Added Successfully!')
                                        time.sleep(.5)
                                        st.rerun()
                                else:
                                    st.error('Fill mandatory fields first! (*)') # Error disini


                        if st.button('Cancel', width='stretch'):
                            st.rerun()

                    features(tag_df)
            
            if st.button('💻', width='content'):
                st.session_state.scrap_dialog = True

            display_button = st.menu_button('👁️ Display', options=["Detailed", "Simple", "Calendar"], width='content')
            if display_button:
                st.session_state.film_layout = display_button
                st.rerun()
        
    film_navbar.float("top: 50px;z-index: 999990;")

    # Main
    if st.session_state.viewing_film_index is not None:
        show_film_details()

    if st.session_state.scrap_dialog:
        display_scrap_manual()
        
    st.space('small')
    if st.session_state.first_load_film:
        st.session_state.scroll_to_top = True
        st.session_state.first_load_film = False

    if st.session_state.film_layout not in 'Calendar':
        if st.session_state.more_three:
            filtered_df = lebih_dari_3
        else:
            filtered_df = df.copy()
    else:
        filtered_df = df.copy()
    filtered_df = filtered_df.sort_values(by='Code', ascending=True)

    if st.session_state.film_layout not in 'Calendar':
        if show_a:
            filtered_df = filtered_df[filtered_df['A-Detector'] == 1]

    if st.session_state.film_layout == "Detailed":
        st.markdown("<h1 style='text-align: center;'>Film Detailed</h1>", unsafe_allow_html=True)
        display_film_card(filtered_df, tag_df)
    elif st.session_state.film_layout == "Simple":
        st.markdown("<h1 style='text-align: center;'>Film Simple</h1>", unsafe_allow_html=True)
        display_film_grid(filtered_df, tag_df)
    elif st.session_state.film_layout == "Calendar":
        st.markdown("<h1 style='text-align: center;'>Calendar Scrap</h1>", unsafe_allow_html=True)
        display_film_calender(df)

    with st.sidebar:
        if st.button('➕ Add New Film', width='stretch'):
            add_new_film()
        if st.session_state.log_out_btn == False:
            if st.button('🔐 Logout', width='stretch'):
                st.session_state.log_out_btn = True
                st.rerun()
        else:
            st.warning('Are you sure want to logout?')
            with st.container(horizontal=True):
                if st.button('Yes', width='stretch'):
                    st.session_state.clear()
                    return 'login'
                if st.button('No', width='stretch'):
                    st.session_state.log_out_btn = False
                    st.rerun()

        if st.button('⬆️ Back to top', width='stretch'):
            st.session_state.scroll_to_top = True
    
    if st.session_state.film_layout == 'Detailed': #cssnya
        if st.session_state.width_option == 'Device 1': 
            img_card_height = 215
            img_card_width = 115
            actress_width = 81
        else:
            img_card_height = 202
            img_card_width = 106
            actress_width = 76
        id = [x[1] for x in st.session_state.data_detailed_index]
        color = [x[0] for x in st.session_state.data_detailed_index]
        for i in range(len(st.session_state.data_detailed_index)):
            st.write(id[i], color[i])
            st.markdown(f"""<style>
                [class*="st-key-card-single-{id[i]}"] {{
                    border: 2px solid {color[i]}; 
                    border-radius: 15px; 
                    padding: 10px; 
                    margin: 10px 0; 
                    background: linear-gradient(135deg, #ffffff 0%, #EDE8D0 100%); 
                    box-shadow: 0 4px 12px rgba(0,0,0,0.1); 
                    transition: all 0.3s ease; 
                    height: {img_card_height}px; 
                    width: {img_card_width}px;
                    display: flex; 
                    flex-direction: column;
                }}
            </style>""", unsafe_allow_html=True)
    st.markdown("""
    <style>
    [class*="st-key-actress_matched_"] p {
        color: #d6cfc7 !important;
        font-size: 14px !important;
    }
    [class*="st-key-actress_unmatched_"] p {
        color: #d6cfc7 !important;
        font-size: 14px !important;
    }
    ul[data-testid="stSelectboxVirtualDropdown"] li:nth-child(odd){
        background-color:#202124 !important;
    }

    ul[data-testid="stSelectboxVirtualDropdown"] li:nth-child(even){
        background-color:#2d2f31 !important;
    }
    
    /* Smooth transition */
    .actress-card {
        transition: all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1) !important;
    }
    
    /* Custom scrollbar untuk container */
    .st-emotion-cache-1jicfl2 {
        scrollbar-width: thin;
        scrollbar-color: #888 #f1f1f1;
    }
    
    /* Better button styling */
    .stButton > button {
        transition: all 0.3s ease;
    }
    
    .stButton > button:hover {
        transform: scale(1.05);
    }
    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    <style>
    .badge-stack {
        position: absolute;
        top: 15px;
        right: 5px;
        display: flex;
        flex-direction: column;
        justify-content: flex-end;
        gap: 6px;
        z-index: 10;
    }
                
    .tag-badge {
        padding: 5px 6px;
        border-radius: 100%;
        font-size: 10px;
        font-weight: 700;
        text-transform: uppercase;
        text-align: center;
        color: white;
        box-shadow: 0 2px 6px rgba(0,0,0,0.15);
    }
                
    .download-tier {
        background-color: #DCFCE7;
        border: 1px solid #16A34A;
    }
                
    .wtw-tier {
        background-color: #FEF9C3;
        border: 1px solid #EAB308;
    }
                
    @media (max-width: 768px) {
        section[data-testid="stSidebar"] {
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            width: 100vw !important;
            min-width: 100vw !important;
            max-width: 100vw !important;
            height: 100vh !important;
            z-index: 999999 !important;
        }

        section[data-testid="stSidebar"] > div {
            width: 100vw !important;
        }

        [data-testid="stSidebarResizeHandle"],
        div[data-testid="stSidebar"] .resize-handle {
            display: none !important;
        }
    }
    """, unsafe_allow_html=True)

def complex_actress(device):

    tag_df = init_dataframe_tags()

    TAGS_OPTS = sorted(
        tag_df['Tags']
        .dropna()
        .unique()
        .tolist()
    )
    if 'initial' not in st.session_state:
        st.session_state.initial = False
    if 'delete_btn_actress' not in st.session_state:
        st.session_state.delete_btn_actress = False
    if 'width_option' not in st.session_state:
        st.session_state.width_option = device
    if 'scroll_to_here' not in st.session_state:
        st.session_state.scroll_to_here = False
    
    if 'show_review_not_checked' not in st.session_state:
        st.session_state.show_review_not_checked = False
    if 'show_review_s' not in st.session_state:
        st.session_state.show_review_s = True
    if 'show_review_a' not in st.session_state:
        st.session_state.show_review_a = True
    if 'show_review_b' not in st.session_state:
        st.session_state.show_review_b = True
    if 'show_review_c' not in st.session_state:
        st.session_state.show_review_c = True
    if 'show_review_d' not in st.session_state:
        st.session_state.show_review_d = True
    if 'show_review_e' not in st.session_state:
        st.session_state.show_review_e = True
    if 'show_review_f' not in st.session_state:
        st.session_state.show_review_f = True
    if 'show_review_drop' not in st.session_state:
        st.session_state.show_review_drop = False
    if 'scrap_dialog' not in st.session_state:
        st.session_state.scrap_dialog = False

        
    # Fungsi untuk refresh data dari Google Sheets
    def refresh_data():
        """Refresh data dari Google Sheets ke session state"""
        try:
            with st.spinner("🔄 Refreshing data from Google Sheets..."):
                # Load data baru
                st.cache_data.clear()
                df = load_data_actress()

                if not df.empty:
                    # Clear dan update session state
                    st.session_state.actress_df = df
                    st.session_state.data_loaded = True
                    
                    # Clear editing/viewing states
                    if "editing_index" in st.session_state:
                        st.session_state.editing_index = None
                    if "viewing_index" in st.session_state:
                        st.session_state.viewing_index = None
                    if "adding_new" in st.session_state:
                        st.session_state.adding_new = False
                    
                    st.rerun()
                else:
                    st.warning("⚠️ No data found in Google Sheets")
                    st.stop()
        except Exception as e:
            st.error(f"❌ Error refreshing data: {e}")
            st.stop()

    # Inisialisasi DataFrame
    if st.session_state.initial == False:
        df = init_dataframe_actress()

    # Inisialisasi variabel kontrol
    if "editing_index" not in st.session_state:
        st.session_state.editing_index = None
    if "viewing_index" not in st.session_state:
        st.session_state.viewing_index = None
    if "actress_film_index" not in st.session_state:
        st.session_state.actress_film_index = None
    if "actress_edit_film_index" not in st.session_state:
        st.session_state.actress_edit_film_index = None
    if "actress_film_data" not in st.session_state:
        st.session_state.actress_film_data = None
    if "position" not in st.session_state:
        st.session_state.position = None
    if "adding_new" not in st.session_state:
        st.session_state.adding_new = False
    if "is_simple" not in st.session_state:
        st.session_state.is_simple = False
    if 'tab_film_info' not in st.session_state:
        st.session_state.tab_film_info = '❌ None'
    if 'film_clicked' not in st.session_state:
        st.session_state.film_clicked = None
    
    def set_film_info(code):
        st.session_state.tab_film_info = '✅ Selected!'
        st.session_state.film_clicked = code

    # Dialog untuk menampilkan detail lengkap
    @st.dialog("🎬 Actress Details", width="medium")
    def show_actress_details():
        index = st.session_state.viewing_index

        
        if index is None or index >= len(df):
            st.warning("No actress selected")
            return
            
        if st.session_state.editing_index == index:
            show_edit_mode(index)
        else:
            show_view_mode(index)
    
    def actress_view_film(): 
        if "show_gallery" not in st.session_state:
            st.session_state.show_gallery = False

        def set_actress_film_page(p, total, code):
            if p < total and p >= 0:
                st.session_state.position = p
                st.session_state.film_clicked = code.iloc[p]
                reset_pic()
        def reset_pic():
            st.session_state.prev_pic = 0

        def set_prev_pic(pic, total):
            if pic < total and pic >=0:
                st.session_state.prev_pic = pic

        pos = st.session_state.position
        if st.session_state.actress_film_index == st.session_state.actress_edit_film_index:
            st.session_state.actress_film_index = st.session_state.actress_film_data.index[pos]
            st.session_state.actress_edit_film_index = st.session_state.actress_film_data.index[pos]
        index = st.session_state.actress_film_index
        film_df = st.session_state.actress_film_data
        total_film = len(film_df)
        film = film_df.iloc[pos]
        with st.container(horizontal=True):
            st.button('⬅️', width='stretch', on_click=set_actress_film_page, args=(st.session_state.position-1, total_film, film_df['Code']), disabled=(st.session_state.position == 0))
            st.button('➡️', width='stretch', on_click=set_actress_film_page, args=(st.session_state.position+1, total_film, film_df['Code']), disabled=(st.session_state.position == int(total_film)-1))


        with st.container(key='poster_code', horizontal_alignment='center'):
            st.markdown(f"<h1 style='text-align: center;'>{film['Code']}</h1>", unsafe_allow_html=True)
            if st.session_state.show_gallery:
                if film['Preview Picture'] != 'No Picture' and film['Preview Picture'] != '--':
                    if 'prev_pic' not in st.session_state:  
                        st.session_state.prev_pic = 0

                    pics = [film['Picture']]
                    pics.extend(film['Preview Picture'].split(', '))
                    count = len(pics)

                    st.markdown(
                        """
                        <style>
                        div[data-testid="stVerticalBlock"] { padding-top: 0rem; padding-bottom: 0rem; }

                        .img-fit {
                            margin-top: -13px; 
                            padding-top: 0; 
                            display: flex;             /* gunakan flexbox */
                            justify-content: center;   /* horizontal center */
                            align-items: center;       /* vertical center jika container tinggi ditentukan */
                            background-color: #ffffff;
                            border-radius: 5px;
                            margin-bottom: 15px;
                        }

                        .img-fit img {
                            max-width: 100%;
                            height: 350px;
                            width: auto;
                            object-fit: contain;
                            display: none;  /* default hidden semua gambar */
                        }

                        .img-fit img.active {
                            display: block; /* hanya gambar active yang terlihat */
                        }
                        </style>
                        """,
                        unsafe_allow_html=True
                    )

                    # HTML untuk semua gambar, preload semuanya
                    img_html = '<div class="img-fit">'
                    for i, pic in enumerate(pics):
                        active_class = 'active' if i == st.session_state.prev_pic else ''
                        img_html += f'<img src="{pic}" class="{active_class}" id="img_{i}">'
                    img_html += '</div>'

                    st.markdown(img_html, unsafe_allow_html=True)


                    with st.container(horizontal=True):
                        # Tombol navigasi
                        st.button('⬅️ Previous', disabled=(st.session_state.prev_pic == 0), args=(st.session_state.prev_pic - 1, count), on_click=set_prev_pic, width='stretch')
                        st.button('➡️ Next', disabled=(st.session_state.prev_pic == count-1), args=(st.session_state.prev_pic + 1, count), on_click=set_prev_pic, width='stretch')
                else:
                    st.warning('Picture Unavailable')
            else:
                    st.image(film['Picture'], width=200)
        with st.container(horizontal_alignment='center'):
            st.toggle('Gallery', on_change=reset_pic, key='show_gallery')

        st.markdown('### Title')
        st.write(film['Title'])
        st.markdown(
            """
            <style>
            button[data-testid="stBaseButton-tertiary"] p {
                font-size: 14px !important;
                color: #d6cfc7 !important;
            }
            """,
            unsafe_allow_html=True
        )
        
        st.markdown('### Actress')
        if 'Not Listed' not in film['Actress Name'] and 'Many' not in film['Actress Name']:
            actress_list = film['Actress Name'].split(', ')
            matching_actresses = df[df['Name (Alphabet)'].isin(actress_list)]
            if len(matching_actresses)>2:
                is_center = 'center'
            else:
                is_center = 'left'
            with st.container(horizontal=True, horizontal_alignment=is_center):
                for idx in matching_actresses.index:
                    actress_name = matching_actresses['Name (Alphabet)'][idx]
                    container_key = f"picture_{actress_name}_{index}"

                    with st.container(width=80, key=container_key):
                        # Display image as circle using HTML
                        st.markdown(f"""
                            <div style="
                                width: 70px;
                                height: 70px;
                                border-radius: 50%;
                                overflow: hidden;
                                display: flex;
                                justify-content: center;
                                align-items: center;
                                margin: 0 auto 8px auto;
                                background: white;
                            ">
                                <img src="{matching_actresses['Picture'][idx]}" 
                                    style="
                                        width: 100%;
                                        height: 100%;
                                        object-fit: cover;
                                    ">
                            </div>
                        """, unsafe_allow_html=True)
                        
                        # Button
                        if st.button(actress_name, width='stretch', type='tertiary', key=f"actress_{actress_name}_{idx}", on_click=reset_page):
                            st.session_state.viewing_film_index = None
                            st.session_state.editing_film_index = None
                            st.session_state.search_text = actress_name
                            st.session_state.set_search = True
                            st.session_state.scroll_to_top = True
                            st.rerun()
        elif 'Many' in film['Actress Name']:
            with st.container(width=80):
                st.markdown(f"""
                    <div style="
                        width: 70px;
                        height: 70px;
                        border-radius: 50%;
                        overflow: hidden;
                        display: flex;
                        justify-content: center;
                        align-items: center;
                        margin: 0 auto 8px auto;
                        background: white;
                    ">
                        <img src="{st.secrets.indicators.PLACEHOLDER_IMG}" 
                            style="
                                width: 100%;
                                height: 100%;
                                object-fit: cover;
                            ">
                    </div>
                """, unsafe_allow_html=True)
                if st.button('Many', width='stretch', type='tertiary', key="many_profile", on_click=reset_page):
                    st.session_state.viewing_film_index = None
                    st.session_state.editing_film_index = None
                    st.session_state.search_text = 'Many'
                    st.session_state.set_search = True
                    st.session_state.scroll_to_top = True
                    st.rerun()
        elif 'Not Listed' in film['Actress Name']:
            with st.container(width=80):
                st.markdown(f"""
                    <div style="
                        width: 70px;
                        height: 70px;
                        border-radius: 50%;
                        overflow: hidden;
                        display: flex;
                        justify-content: center;
                        align-items: center;
                        margin: 0 auto 8px auto;
                        background: white;
                    ">
                        <img src="{st.secrets.indicators.PLACEHOLDER_IMG}" 
                            style="
                                width: 100%;
                                height: 100%;
                                object-fit: cover;
                            ">
                    </div>
                """, unsafe_allow_html=True)
                if st.button('Not Listed', width='stretch', type='tertiary', key="not_listed_profile", on_click=reset_page):
                    st.session_state.viewing_film_index = None
                    st.session_state.editing_film_index = None
                    st.session_state.search_text = 'Not Listed'
                    st.session_state.set_search = True
                    st.session_state.scroll_to_top = True
                    st.rerun()

        if film['Release Date'] != '?':
            release_date_text = datetime.strptime(film['Release Date'], '%d/%m/%Y').strftime("%b, %d %Y")
        else:
            release_date_text = '?'

        st.markdown('### Release Date')
        st.write(release_date_text)
        if st.session_state.actress_film_index != st.session_state.actress_edit_film_index:
            st.markdown('### Status')
            icons = ''
            colors = ''
            if film['Info'] == 'Goat':
                icons = '🟣'
                colors = 'violet'
            elif film['Info'] == 'Great':
                icons = '🔵'
                colors = 'blue'
            elif film['Info'] == 'Decent':
                icons = '🟢'
                colors = 'green'
            elif film['Info'] == 'Bad':
                icons = '🟠'
                colors = 'orange'
            else:
                icons = '🔴'
                colors = 'red'
                
            with st.container(horizontal=True):
                st.badge(label=film['Info'], icon=icons, color=colors)
                if film['A-Detector'] == 1:
                    st.badge(label='', icon='⭐', color='yellow')

            st.markdown('### Tags')
            st.write(film['Tags'])
        else:
            info_opt = [opt.split(' ',1)[1] for opt in INFO_OPTS]
            info_index = info_opt.index(film['Info']) if film['Info'] in info_opt else 0

            edited_info = st.selectbox('Status', width='stretch',options=INFO_OPTS, index=info_index)
            edited_info = edited_info.split(' ',1)[1]

            if film['Tags'] == 'No Tags':
                tags = []
            else:
                tags = [
                    j.strip() for j in film['Tags'].split(',')
                    if j.strip() in TAGS_OPTS
                ]

            edited_selected_tags = st.multiselect(
                'Tags', 
                options=TAGS_OPTS, 
                default=tags
            )

            if edited_selected_tags:
                edited_tags = ', '.join(edited_selected_tags)
            else:
                edited_tags = 'No Tags'

            st.write(edited_tags)

            edited_a = st.toggle('✨', value=film['A-Detector'])

            if edited_a:
                edited_a = True
            else:
                edited_a = False
                        
        if pd.isna(film['Link']) :
            st.button('🔗 No Link Found!', type='primary', width='stretch')
        else:
            st.link_button("🎬 Preview", film['Link'], width='stretch', type='primary')
        if st.session_state.actress_film_index == st.session_state.actress_edit_film_index:
            if st.button('💾 Save', width='stretch'):
                row = index + 2
                new_values = [
                    film['Actress Name'],
                    film['Code'],
                    film['Title'],
                    film['Release Date'],
                    film['Picture'],
                    edited_tags,
                    edited_info,
                    film['Release Status'],
                    film['Link'],
                    film['Preview Picture'],
                    edited_a
                ]

                filtered_new_values = [
                    film['Actress Name'],
                    film['Code'],
                    film['Title'],
                    film['Release Date'],
                    film['Picture'],
                    edited_tags,
                    edited_info,
                    film['Release Status'],
                    film['Link'],
                    film['Preview Picture'],
                    edited_a,
                    film['filtered_date']
                ]

                st.session_state.film_df.loc[index] = new_values
                st.session_state.film_df = values_handling(st.session_state.film_df,'film')
                st.session_state.actress_film_data.iloc[pos] = filtered_new_values
                st.session_state.actress_edit_film_index = None
                st.toast("✅ Data Edited Successfully!")
                film_worksheet().update(f"A{row}:L{row}", [new_values])
                time.sleep(.5)
                st.rerun()
            if st.button('❌ Close Edit', width='stretch'):
                st.session_state.actress_edit_film_index = None
                st.toast('❌ Close Edit Mode!')
                time.sleep(.5)
                st.rerun()
        else:
            if st.button('✏️ Edit', width='stretch'):
                st.session_state.actress_edit_film_index = index
                st.toast('✏️ View Mode!')
                time.sleep(.5)
                st.rerun()
            if st.button('❌ Close', width='stretch'):
                st.session_state.actress_film_index = None
                st.session_state.tab_film_info = '❌ None'
                st.session_state.film_clicked = None
                st.toast('❌ Close View Mode!')
                time.sleep(.5)
                st.rerun()

    def show_view_mode(index):
        st.markdown("""
        <style>
        div[data-testid="stExpanderDetails"] {
            max-height: 600px !important;
            overflow-y: auto !important;
        }
        </style>
        """, unsafe_allow_html=True)

        actress = df.iloc[index]

        tab_info, tab_film = st.tabs(tabs=['Info','Filmography'])

        with tab_info:
            # Layout utama dengan gambar dan info dasar
            col1, col2 = st.columns([1, 2])
            
            with col1:
                with st.container(horizontal_alignment='center'):
                    st.image(actress['Picture'] if pd.notna(actress['Picture']) else "", width=200)
                    # st.markdown(f"### {actress['Name (Alphabet)']}")
                    # st.markdown(f"# {actress['Name (Kanji)'] if pd.notna(actress['Name (Kanji)']) else ''}")
                
                st.markdown(
                    f"""
                    <div style="text-align: center;">
                        <h2>{actress['Name (Alphabet)']}</h2>
                        <h2>{actress['Name (Kanji)'] if pd.notna(actress['Name (Kanji)']) else ''}</h1>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
                # Tombol Edit dan Close
                button_container = st.container(key='view_edit_close', horizontal=True)
                with button_container:
                    if st.button("✏️ Edit", width='stretch', key=f"edit_btn_{index}"):
                        st.session_state.editing_index = index
                        st.rerun()

                    if st.button("❌ Close", width='stretch', key=f"close_{index}"):
                        st.session_state.viewing_index = None
                        st.session_state.editing_index = None
                        st.session_state.tab_film_info = '❌ None'
                        st.session_state.film_clicked = None
                        st.session_state.actress_film_index = None
                        st.rerun()
                pages = actress['Page']
                if pages == '--':
                    if st.button('Actress Page', width='stretch', type='primary'):
                        st.warning('No link found')
                else:
                    st.link_button(f"Actress Page", actress['Page'], width='stretch', type='primary')
                
            
            with col2:
                # Info dasar dalam metrics
                st.markdown("### Basic Information")
                
                with st.container(horizontal=True):
                    with st.container():
                        # Review
                        review_text = actress['Review'] if pd.notna(actress['Review']) else "N/A"
                        st.metric("Review", review_text)
                        
                        # Height
                        height_text = actress['Height (cm)'] if pd.notna(actress['Height (cm)']) else "N/A"
                        st.metric("Height", height_text)

                    with st.container():
                        # Age
                        age_text = actress['Age'] if pd.notna(actress['Age']) else ""
                        if not age_text and pd.notna(actress['Birthdate']):
                            calculated_age = calculate_age(actress['Birthdate'])
                            if calculated_age:
                                age_text = f"{calculated_age}"
                        
                        if age_text:
                            st.metric("Age", f"{age_text} years")
                    
                        # Size
                        size_text = actress['Size'] if pd.notna(actress['Size']) else "N/A"
                        st.metric("Size", size_text)
                
                # Birthdate
                if actress['Birthdate'] != '?':
                    birthdate_text = datetime.strptime(str(actress['Birthdate']), '%d/%m/%Y').date().strftime("%d %b %Y")
                else:
                    birthdate_text = '?'

                st.metric("Birthdate", str(birthdate_text))

                # Status dengan badge warna
                status_text = actress['Status'] if pd.notna(actress['Status']) else "Active"
                if str(status_text).lower() == "active":
                    st.metric("Status", f"🟢 {status_text}")
                elif str(status_text).lower() == "retired":
                    st.metric("Status", f"🔴 {status_text}")
                else:
                    st.metric("Status", f"⚪ {status_text}")

            st.markdown("---")
            
            # Measurement dan Physical Info
            
            with st.container(horizontal=True):
                with st.container():
                    st.markdown("### Physical")
                    if pd.notna(actress['Measurement']) and actress['Measurement']:
                        st.markdown("#### 📏 Measurements")
                        st.info(actress['Measurement'])
                
                    if pd.notna(actress['Size']) and actress['Size']:
                        st.markdown("#### 📐 Size")
                        st.info(f"**{actress['Size']}**")
                with st.container():
                    st.markdown("### Career Timeline")
                    with st.container():
                        if actress['Debut Date'] != '?':
                            debut_date_text = datetime.strptime(actress['Debut Date'], '%d/%m/%Y').strftime("%d %b %Y")
                        else:
                            debut_date_text = '?'

                        if pd.notna(actress['Debut Date']) and actress['Debut Date']:
                            with st.container():
                                st.markdown("#### 🎭 Debut")
                                st.write('- ', debut_date_text)
                        
                    with st.container():
                        if pd.notna(actress['Debut Period']) and actress['Debut Period']:
                            with st.container():
                                st.markdown("#### ⏳ Experience")
                                st.write('- ', str(actress['Debut Period']))
                    
                    with st.container():
                        if pd.notna(actress['Retire Date']) and actress['Retire Date']:
                            with st.container():
                                st.markdown("#### 🏁 Retire Date")
                                if actress['Retire Date'] == '?':
                                    st.write('- Still Active')
                                else:
                                    st.write('- ', datetime.strptime(actress['Retire Date'], '%d/%m/%Y').strftime("%d %b %Y"))
                        else:
                            with st.container():
                                st.markdown("#### 🏁 Retire Date")
                                st.write("Still Active")
            st.markdown("---")
            
            # Notes/Review
            st.markdown("### 📝 Notes")
            if pd.notna(actress['Notes']) and actress['Notes']:
                st.warning(actress['Notes'])
            else:
                st.warning('--')
            
            st.markdown("---")
            
            # Personal Notes Section
            st.write("### 📖 Your Personal Notes")

            if st.session_state.get('reset_notes', False):
                st.session_state.reset_notes = False
                key = f'personal_notes_{index}'
                if key in st.session_state:
                    st.session_state[key] = None


            personal_notes = st.text_input(
                "Add your own notes about this actress...", 
                placeholder="Write your thoughts, reviews, or observations about this actress...",
                key=f"personal_notes_{index}"
            )
            
            button_container = st.container(horizontal=True, horizontal_alignment='center', key='view_editNotes')
            with button_container:
                if st.button("💾 Save Notes", width='stretch', key=f"save_{index}"):
                    st.session_state.reset_notes = True
                    if personal_notes:
                        current_notes = df['Notes'].iloc[index]
                        if current_notes == '' or current_notes == '--':
                            edited_notes = f'- {personal_notes}'
                        else:
                            edited_notes = f'{current_notes}\n - {personal_notes}'
                        df.at[index, 'Notes'] = edited_notes
                    
                        update_google_sheets(edited_notes,'edit',index)
                        st.session_state.actress_df = values_handling(df,'actress')  # Update session state
                        st.rerun()
                    else:
                        st.warning('Note empty!')
                        st.stop()
                if st.button("Close", width='stretch', key=f'cancel_{index}', type='primary'):
                    st.session_state.viewing_index = None
                    st.session_state.editing_index = None
                    st.session_state.tab_film_info = '❌ None'
                    st.session_state.film_clicked = None
                    st.session_state.actress_film_index = None
                    st.rerun()

        with tab_film:
            st.markdown("""
            <style>
            button[data-baseweb="tab"] {
                flex-grow: 1;
            }
            </style>
            """, unsafe_allow_html=True)
            film_df = st.session_state.film_df
            actress_film = film_df[film_df['Actress Name'].str.contains(actress['Name (Alphabet)'])]

            film_watched_df = film_df[
                (film_df['Actress Name'].str.contains(
                actress['Name (Alphabet)'],
                na=False)) &
                (film_df['Info'] != 'Not Watched')
            ].copy()

            if (~film_watched_df['Code'].str.contains('WEST', na=False)).any():
                film_watched_df['filtered_date'] = pd.to_datetime(
                    film_watched_df['Release Date'],
                    format='%d/%m/%Y'
                )

                film_watched_df = film_watched_df.sort_values('filtered_date', ascending=False)
            
            else:
                film_watched_df['filtered_date'] = 'Unknown'
                film_watched_df = film_watched_df.sort_values('Code', ascending=True)

            film_not_watched_df = film_df[
                (film_df['Actress Name'].str.contains(
                actress['Name (Alphabet)'],
                na=False)) &
                (film_df['Info'] == 'Not Watched')
            ].copy()

            if (~film_not_watched_df['Code'].str.contains('WEST', na=False)).any():
                film_not_watched_df['filtered_date'] = pd.to_datetime(
                    film_not_watched_df['Release Date'],
                    format='%d/%m/%Y'
                )

                film_not_watched_df = film_not_watched_df.sort_values('filtered_date', ascending=False)
            else:
                film_not_watched_df['filtered_date'] = 'Unknown'
                film_not_watched_df = film_not_watched_df.sort_values('Code', ascending=True)

            tab_film_list, tab_film_detail = st.tabs(tabs=['Film List', st.session_state.tab_film_info], width='stretch')
            with tab_film_list:
                st.markdown(f"### 🎬 Filmography - {len(actress_film)} Films")
                if st.session_state.width_option == 'Device 1':
                    img_width = 140
                    img_height = 199
                else:
                    img_width = 127
                    img_height = 181
                with st.expander(f"✅ Watched Movies - :green[({len(film_watched_df)})]"):
                    with st.container(horizontal=True):
                        for idx in range(len(film_watched_df)):
                            if film_watched_df['Info'].iloc[idx] == 'Goat':
                                release = '🟣 '
                            elif film_watched_df['Info'].iloc[idx] == 'Great':
                                release = '🔵 '
                            elif film_watched_df['Info'].iloc[idx] == 'Decent':
                                release = '🟢 '
                            elif film_watched_df['Info'].iloc[idx] == 'Bad':
                                release = '🟠 '

                            if film_watched_df['Release Date'].iloc[idx] == '?':
                                release += 'Unknown'
                            else:
                                release += datetime.strptime(film_watched_df['Release Date'].iloc[idx], "%d/%m/%Y").strftime("%d %b %Y")
                            
                            if film_watched_df['A-Detector'].iloc[idx] == True:
                                release += ' ⭐'

                            with st.container(width=img_width):
                                st.markdown(f"""
                                        <div style="
                                            height: {img_height}px;  /* Atur tinggi tetap */
                                            width: 100%;
                                            overflow: hidden;
                                            display: flex;
                                            justify-content: center;
                                            align-items: center;
                                            margin-bottom: 10px;
                                            border-radius: 5px;
                                        ">
                                            <img src="{film_watched_df['Picture'].iloc[idx]}" 
                                                style="
                                                    width: 100%;
                                                    height: 100%;
                                                    object-fit: cover;
                                                    object-position: center;
                                                ">
                                        </div>
                                        <div style="
                                            text-align: center;
                                            font-size: 12px;
                                            color: gray;
                                            margin-bottom: 10px;
                                        ">
                                            {release}
                                        </div>
                                    """, unsafe_allow_html=True)
                                if st.session_state.film_clicked == film_watched_df['Code'].iloc[idx]:
                                    btn_type = 'primary'
                                else:
                                    btn_type = 'secondary'
                                if st.button(film_watched_df['Code'].iloc[idx], key=f'{film_watched_df["Code"].iloc[idx]}', type=btn_type, width='stretch', on_click=set_film_info, args=(film_watched_df['Code'].iloc[idx],)):
                                    st.session_state.actress_film_index = film_watched_df.index[idx]
                                    st.session_state.position = idx
                                    st.session_state.actress_film_data = film_watched_df
                                    st.toast(f'👆 {film_watched_df["Code"].iloc[idx]} Clicked!')
                                    time.sleep(.5)
                                    st.rerun()
                with st.expander(f"❌ Unwatched Movies - :red[({len(film_not_watched_df)})]"):
                    with st.container(horizontal=True):
                        for idx in range(len(film_not_watched_df)):
                            if film_not_watched_df['Release Date'].iloc[idx] == '?':
                                release = 'Unknown'
                            else:
                                release = datetime.strptime(film_not_watched_df['Release Date'].iloc[idx], "%d/%m/%Y").strftime("%d %b %Y")

                            if film_not_watched_df['A-Detector'].iloc[idx] == True:
                                release += ' ⭐'
                            
                            if 'Downloaded' in film_not_watched_df['Tags'].iloc[idx]:
                                release += ' ✅'

                            with st.container(width=img_width):
                                st.markdown(f"""
                                        <div style="
                                            height: {img_height}px;  /* Atur tinggi tetap */
                                            width: 100%;
                                            overflow: hidden;
                                            display: flex;
                                            justify-content: center;
                                            align-items: center;
                                            margin-bottom: 10px;
                                            border-radius: 5px;
                                        ">
                                            <img src="{film_not_watched_df['Picture'].iloc[idx]}" 
                                                style="
                                                    width: 100%;
                                                    height: 100%;
                                                    object-fit: cover;
                                                    object-position: center;
                                                ">
                                        </div>
                                        <div style="
                                            text-align: center;
                                            font-size: 12px;
                                            color: gray;
                                            margin-bottom: 10px;
                                        ">
                                            {release}
                                        </div>
                                    """, unsafe_allow_html=True)
                                if st.session_state.film_clicked == film_not_watched_df['Code'].iloc[idx]:
                                    btn_type = 'primary'
                                else:
                                    btn_type = 'secondary'
                                if st.button(film_not_watched_df['Code'].iloc[idx], key=f'{film_not_watched_df["Code"].iloc[idx]}', type=btn_type, width='stretch', on_click=set_film_info, args=(film_not_watched_df['Code'].iloc[idx],)):
                                    st.session_state.actress_film_index = film_not_watched_df.index[idx]
                                    st.session_state.position = idx
                                    st.session_state.actress_film_data = film_not_watched_df
                                    st.toast(f'👆 {film_not_watched_df["Code"].iloc[idx]} Clicked!')
                                    time.sleep(.5)
                                    st.rerun()
                if st.button("Close", width='stretch', key=f'cancel_filmography', type='primary'):
                    st.session_state.viewing_index = None
                    st.session_state.editing_index = None
                    st.session_state.tab_film_info = '❌ None'
                    st.session_state.film_clicked = None
                    st.session_state.actress_film_index = None
                    st.rerun()
        
            with tab_film_detail:
                if st.session_state.actress_film_index:
                    actress_view_film()
                else:
                    st.warning('No Film Selected!')
                    if st.button("Close", width='stretch', key=f'cancel_filmography_detail', type='primary'):
                        st.session_state.viewing_index = None
                        st.session_state.editing_index = None
                        st.session_state.actress_film_index = None
                        st.rerun()

    def show_edit_mode(index):
        df = st.session_state.actress_df
        actress = df.iloc[index]
        
        st.markdown(f"### ✏️ Editing: {actress['Name (Alphabet)']}")
        
        # Layout columns
        col1, col2 = st.columns([1, 2])
        
        with col1:
            # Display current image
            with st.container(horizontal_alignment='center'):
                if pd.notna(actress['Picture']) and actress['Picture']:
                    st.image(actress['Picture'], width=200)
                else:
                    st.write("No picture available")

                st.radio('Upload Picture', options=['Local', 'Online'], horizontal=True, key='upload_pic')
            
            # Image uploader
            if st.session_state.upload_pic == 'Local':
                new_pic = st.file_uploader("Change Image", type=['png', 'jpg', 'jpeg'], key=f"uploader_{index}")
            else:
                new_pic = st.text_input("Url Image", placeholder='Input image url link....')

            if new_pic is not None and new_pic != '':
                st.subheader('New Image')
                with st.container(horizontal=True):
                # with st.container(horizontal_alignment='center'):
                    st.markdown(f"""
                        <div class="review-avatar review-{'-'.join(actress['Review'].lower().split(' '))}" style="
                            width: 100px;
                            height: 100px;
                            border-radius: 50%;
                            overflow: hidden;
                            display: flex;
                            justify-content: center;
                            align-items: center;
                            margin: 0 auto 8px auto;
                            background: white;
                        ">
                            <img src="{new_pic}" 
                                style="
                                    width: 100%;
                                    height: 100%;
                                    object-fit: cover;
                                ">
                        </div>
                    """, unsafe_allow_html=True)

                    st.image(new_pic, width=150)

            # Tombol aksi
            if st.button("← Back to View", width='stretch', key=f"back_{index}"):
                st.session_state.editing_index = None
                st.rerun()
            
            if st.button("Close", width='stretch', key=f"close_{index}"):
                st.session_state.viewing_index = None
                st.session_state.editing_index = None
                st.rerun()
            
            if st.session_state.delete_btn_actress == False:
                if st.button("🗑️ Delete Actress", width='stretch', type="secondary", key=f"delete_{index}"):
                    st.session_state.delete_btn_actress = True
                    st.rerun()
            else:
                st.warning('Are you sure want to delete this actress?')
                with st.container(horizontal=True):
                    if st.button('Yes', width='stretch'):
                        st.session_state.delete_btn_actress = False
                        delete_actress(index)
                        st.rerun()
                    if st.button('No', width='stretch'):
                        st.session_state.delete_btn_actress = False
                        st.rerun()
        
        with col2:
            # Basic Information
            st.subheader("Basic Information")
            review_index = REVIEW_OPTS.index(actress['Review']) if actress['Review'] in REVIEW_OPTS else 0
            size_index = SIZE_OPTS.index(actress['Size']) if actress['Size'] in SIZE_OPTS else 0
            status_index = STATUS_OPTS.index(actress['Status']) if actress['Status'] in STATUS_OPTS else 0

            if actress['Page'] == '--':
                pages = ''
            else:
                pages = actress['Page']

            edited_link = st.text_input('Actress Page', placeholder='Enter your actress link page...', value=pages)
            if not edited_link:
                edited_link = '--'

            edited_review = st.selectbox(
                "Review", 
                options=REVIEW_OPTS,
                index=review_index,
                key=f"review_{index}"
            )
            
            edited_name = st.text_input(
                "Name (Alphabet)", 
                value=actress['Name (Alphabet)'] if pd.notna(actress['Name (Alphabet)']) else "",
                placeholder="Enter name in alphabet",
                key=f"name_{index}"
            )
            
            edited_kanji = st.text_input(
                "Name (Kanji)", 
                value=actress['Name (Kanji)'] if pd.notna(actress['Name (Kanji)']) else "",
                placeholder="Enter name in kanji",
                key=f"kanji_{index}"
            )

            # Handle '?' Value
            if actress['Birthdate'] == '?':
                birth_date = date.today()
            else:
                birth_date = datetime.strptime(actress["Birthdate"], "%d/%m/%Y").date()

            # Birthdate
            edited_birthdate = st.date_input(
                "Birthdate",
                value=birth_date,
                key=f"birthdate_{index}",
                min_value=date(1981,1,1)
            )
            if edited_birthdate != '?':
                age = relativedelta(date.today(), edited_birthdate).years
            else:
                age = '?'
            
            st.write('Age : ', str(age))
            
            if st.checkbox('No Info', value=(actress['Birthdate'] == '?'), key=f'check_birthdate_{index}'):
                edited_birthdate = '?'
            else:
                edited_birthdate = edited_birthdate.strftime('%d/%m/%Y')
            
        
        st.markdown("---")
        
        # Career Information
        st.subheader("Career Information")
        
        # Handle '?' value
        if actress['Debut Date'] == '?':
            debut_date = date.today()
        else:
            debut_date = datetime.strptime(actress["Debut Date"], "%d/%m/%Y").date()

        # Debut Date
        edited_debut_date = st.date_input(
            "Debut Date",
            value=debut_date,
            key=f"debut_date_{index}",
            min_value=date(1980,1,1)
        )
        debut_no_info = st.checkbox('No Info', value = (actress['Debut Date'] == '?'), key='debut check')

        edited_status = st.selectbox(
            "Status", 
            options=STATUS_OPTS, 
            index=status_index,
            key=f"status_{index}"
        )
        
        # Retire Date (hanya muncul jika status Retired)
        if edited_status == "Retired":
            if actress['Retire Date'] == '?':
                retire_date = date.today()
            else:
                retire_date = datetime.strptime(actress["Retire Date"], "%d/%m/%Y").date()

            edited_retire_date = st.date_input(
                "Retire Date",
                value=retire_date,
                key=f"retire_date_{index}"
            )

            retire_date = edited_retire_date
            edited_retire_date = edited_retire_date.strftime('%d/%m/%Y')
        else:
            edited_retire_date = '?'
        
        # Debut Period
        if edited_debut_date != '?' and edited_retire_date == '?':
            period = relativedelta(date.today(), edited_debut_date)

            if period.months == 0:
                debut = f"{period.years} Year"
            else:
                debut = f"{period.years} Year {period.months} Month"

            st.write("Debut Period : ", debut)
        elif edited_debut_date != '?' and edited_retire_date != '?':
            period = relativedelta(retire_date, edited_debut_date)

            if period.months == 0:
                debut = f'{period.years} Year'
            else:
                debut = f'{period.years} Year {period.months} Month'
            
        if debut_no_info:
            edited_debut_date = '?'
        else:
            edited_debut_date = edited_debut_date.strftime('%d/%m/%Y')  
        
        st.markdown("---")
        
        # Physical Information
        st.subheader("Physical Information")
        
        physical_col1, physical_col2 = st.columns([1,1])
        
        with physical_col1:
            edited_size = st.selectbox(
                "Size", 
                options=SIZE_OPTS,
                index=size_index,
                key=f"size_{index}"
            )
            
            size_raw = re.findall(r"\d+", actress['Measurement'])
            size_converted = "-".join(size_raw)
            edited_measurement = st.text_input(
                "Measurement", 
                value=size_converted,
                placeholder="e.g., 75-56-80",
                key=f"measurement_{index}"
            )

            if st.checkbox('No Info', value=(actress['Measurement'] == '?'), key='Measurement Check') or edited_measurement == '':
                edited_measurement = '?'
            else:
                b, w, h = edited_measurement.split("-")
        
        with physical_col2:
            height = actress['Height (cm)'].replace(' cm','')

            if height == '?':
                height = '130'
            
            edited_height = st.number_input(
                "Height (cm)",
                value=int(height),
                key=f"height_{index}"
            )

            if st.checkbox('No Info', value=(height == '130'), key='Height Check'):
                edited_height = '?'
            else:
                edited_height = str(edited_height) + ' cm'

        
        st.markdown("---")
        
        # Notes
        st.subheader("Additional Notes")
        edited_notes = st.text_area(
            "Notes", 
            value=actress['Notes'] if pd.notna(actress['Notes']) and actress['Notes'] != '--' else "",
            placeholder="Enter any additional notes...",
            key=f"notes_{index}"
        )

        if edited_notes == '':
            edited_notes = '--'
        
        # Save changes
        if st.button("💾 Save Changes", width='stretch', type="primary", key=f"save_{index}"):
            if edited_measurement != '?':
                edited_measurement = f"B{b} / W{w} / H{h}"
            
            # Generate clean name untuk public_id
            join_name = edited_name
            clean_name = re.sub(r'[^\w]', '', join_name)
            clean_name = "N" + clean_name

            old_filename = str(actress['Picture']).split('/')[-1]
            old_public_id = old_filename.split('.')[0]
            if st.session_state.upload_pic == 'Local':
                if new_pic and (edited_kanji == actress['Name (Kanji)']):
                    if pd.notna(actress['Picture']) and actress['Picture'] and "placeholder" not in str(actress['Picture']).lower() and 'devooeuej' in str(actress['Picture']):
                        try:
                            delete_cloudinary_image(old_public_id)
                        except Exception as e:
                            st.warning(f"Could not delete old image: {e}")
                            st.stop()
                    
                    final_picture_url = upload_to_database(new_pic, clean_name)
                    if not final_picture_url:
                        st.error("Failed to upload new image")
                        st.stop()
                        return
                # kalau ganti foto dan code
                elif new_pic and (edited_kanji != actress['Name (Kanji)']):
                    if pd.notna(actress['Picture']) and actress['Picture'] and "placeholder" not in str(actress['Picture']).lower() and 'devooeuej' in str(actress['Picture']):
                        if pd.notna(actress['Picture']) and actress['Picture'] and "placeholder" not in str(actress['Picture']).lower() and 'devooeuej' in str(actress['Picture']):
                            try:
                                delete_cloudinary_image(old_public_id)
                            except Exception as e:
                                st.warning(f"Could not delete old image: {e}")
                                st.stop()
                        
                        final_picture_url = upload_to_database(new_pic, clean_name)
                        if not final_picture_url:
                            st.error("Failed to upload new image")
                            st.stop()
                            return
                # kalau cuma ganti code
                elif not new_pic and (edited_kanji != actress['Name (Kanji)']):
                    if pd.notna(actress['Picture']) and actress['Picture'] and "placeholder" not in str(actress['Picture']).lower() and 'devooeuej' in str(actress['Picture']):
                        try:
                            final_picture_url = rename_cloudinary_image(old_public_id, clean_name)
                        except Exception as e:
                            st.warning(f'Could not rename old image: {e}')
                            st.stop()
                
                elif not new_pic and (edited_kanji == actress['Name (Kanji)']):
                    try:
                        final_picture_url = actress['Picture']
                    except Exception as e:
                        st.warning(f'Could not rename old image: {e}')
                        st.stop()
            else:
                final_picture_url = new_pic

            new_values = [
                edited_review,
                final_picture_url,
                edited_name,
                edited_kanji,
                edited_birthdate,
                edited_debut_date,
                edited_size,
                edited_measurement,
                edited_height,
                edited_notes,
                age,
                debut,
                edited_retire_date,
                edited_status,
                edited_link
            ]


            df.loc[index] = new_values

            st.session_state.actress_df = values_handling(df,'actress')  # Update session state
            row = index + 2
            st.toast('✅ Data Edited Euccessfully!')
            actress_worksheet().update(f"A{row}:O{row}", [new_values])
            time.sleep(.5)
            st.session_state.editing_index = None
            st.rerun()
            

    def delete_actress(index):
        df = st.session_state.actress_df
        actress = df.loc[index]
        pic_filename = str(actress['Picture']).split('/')[-1]
        pic_id = pic_filename.split('.')[0]

        if 'placeholder' not in pic_id.lower():
            delete_cloudinary_image(pic_id)
        
        df.drop(index, inplace=True)
        df.reset_index(drop=True, inplace=True)
        actress_worksheet().delete_row(int(index)+2)
        
        st.session_state.actress_df = values_handling(df,'actress')  # Update session state
        st.toast('✅ Data Delete Successfully!')
        time.sleep(.5)
        st.session_state.editing_index = None
        st.session_state.viewing_index = None
        st.rerun()
    
        
    # Dialog untuk menambah aktris baru
    @st.dialog("➕ Add New Actress", width="large")
    def add_new_actress():
        if st.session_state.get('reset_flag', False):
            st.session_state.reset_flage = False
            st.session_state.new_review = REVIEW_OPTS[0]
            st.session_state.new_name = ''
            st.session_state.new_kanji = ''
            st.session_state.new_birthdate = date.today()
            st.session_state.new_debut_date = date.today()
            st.session_state.new_status = STATUS_OPTS[0]
            st.session_state.new_retire_date = date.today()
            st.session_state.new_size = SIZE_OPTS[0]
            st.session_state.new_measurement = ''
            st.session_state.new_height = 130
            st.session_state.new_notes = ''
        
        if 'new_pic_reset' not in st.session_state:
            st.session_state.new_pic_reset = 0
        
        reset_pic = st.session_state.new_pic_reset        
        col1, col2 = st.columns(2)
        
        with col1:
            st.session_state.is_simple = st.toggle('Simple Input', value=st.session_state.is_simple)
            simple_trigger = st.session_state.is_simple

            # Basic Information
            st.subheader("Basic Information")

            if not simple_trigger:
                new_picture = st.file_uploader("Image", type=['png', 'jpg', 'jpeg'], key=f'new_picture_{reset_pic}')

                if not new_picture is None:
                    st.image(new_picture, width=200)    
                
                new_page = st.text_input('Actress Page', placeholder='Enter your actress link page...', key='new_page')
                new_review = st.selectbox("Review", options=REVIEW_OPTS, key='new_review')
            new_name = st.text_input("Name (Alphabet)*", placeholder="Enter name in alphabet", key='new_name')
            new_kanji = st.text_input("Name (Kanji)*", placeholder="Enter name in kanji", key='new_kanji')
            
            if not simple_trigger:
                new_birthdate = st.date_input("Birthdate", min_value=date(1980,1,1), key='new_birthdate')
                if st.checkbox('No Info', key='New Birthdate', value=(new_birthdate == None)):
                    new_birthdate = '?'
                    new_age = '?'
                elif new_birthdate != None:
                    new_age = relativedelta(date.today(), new_birthdate).years        
                    new_birthdate = new_birthdate.strftime('%d/%m/%Y')
                else:
                    new_birthdate = '?'
                    new_age = '?'

                with col2:
                    # Career Information
                    st.subheader("Career Information")
                    new_debut_date = st.date_input("Debut Date", min_value=date(1980,1,1), key='new_debut_date')
                    if st.checkbox('No Info', key='New Debut Date', value=(new_debut_date == None)):
                        new_debut_date= '?'
                    elif new_debut_date == None:
                        new_debut_date = '?'

                    new_status = st.selectbox("Status", options=STATUS_OPTS, key='new_status')
                    if new_status == 'Retired':
                        new_retire_date = st.date_input("Retire Date*", min_value=date(1980,1,1), key='new_retire_date')
                        if new_retire_date != None:
                            new_retire_date = new_retire_date.strftime('%d/%m/%Y')
                        else:
                            st.error('Please input the Retire Date')
                    else:
                        new_retire_date = '?'
                    
                    # Physical Information
                    st.subheader("Physical Information")
                    new_size = st.selectbox("Size", options=SIZE_OPTS, key='new_size')

                    new_measurement = st.text_input("Measurement", placeholder="e.g., 75-56-80", key='new_measurement')
                    if st.checkbox('No Info',  key='New Measurement') or new_measurement == '':
                        new_measurement = '?'
                    elif new_measurement != '?':
                        b,w,h = new_measurement.split('-')
                        new_measurement = f'B{b} / W{w} / H{h}'
                    else:
                        new_measurement = '?'

                    new_height = st.number_input("Height (cm)", min_value=130, key='new_height')
                    if st.checkbox('No Info', key='New Height'):
                        new_height = '? cm'
                    else:
                        new_height = str(new_height) + ' cm'
                    
                    if new_debut_date != '?':
                        if new_status != 'Retired':
                            debut_period = relativedelta(date.today(), new_debut_date)
                        elif new_status == 'Retired':
                            debut_period = relativedelta(new_retire_date, new_debut_date)
                        
                        if debut_period.months == 0:
                            new_debut_period = f'{debut_period.years} Year'
                        else:
                            new_debut_period = f'{debut_period.years} Year {debut_period.months} Month'
                        new_debut_date = new_debut_date.strftime('%d/%m/%Y')
                    else:
                        new_debut_period = '?'
                # Notes
                st.subheader("Additional Notes")
                new_notes = st.text_area("Notes", placeholder="Enter any additional notes...", key='new_notes')

                if not new_notes:
                    new_notes = '--'

        if simple_trigger:
            # Create new row data
            new_review = 'Not Checked'
            new_picture = ''
            new_birthdate = '?'
            new_debut_date = '?'
            new_size = '?'
            new_measurement = '?'
            new_height = '? cm'
            new_notes = '--'
            new_age = '?'
            new_debut_period = '?'
            new_retire_date = '?'
            new_status = 'Active'
            new_page = '--'

        
        # Tombol submit
        with st.container(horizontal=True):
            submit_new = st.button("💾 Add Actress", width='stretch')
            cancel_new = st.button("❌ Cancel", width='stretch')
        
        if submit_new:
            if new_name and new_kanji and new_retire_date:
                if new_picture:
                    join_name = new_name
                    clean_name = re.sub(r'[^\w]', '', join_name)
                    clean_name = "N" + clean_name
                    picture_url = upload_to_database(new_picture, clean_name)
                else:
                    picture_url = st.secrets.indicators.PLACEHOLDER_IMG

                # Create new row data
                new_row = [
                    new_review,
                    picture_url,
                    new_name,
                    new_kanji,
                    new_birthdate,
                    new_debut_date,
                    new_size,
                    new_measurement,
                    new_height,
                    new_notes,
                    new_age,
                    new_debut_period,
                    new_retire_date,
                    new_status,
                    new_page
                ]

                df = st.session_state.actress_df

                if new_kanji in df['Name (Kanji)'].values:
                    st.warning(f"⚠️ Aktris '{new_kanji}' sudah ada di database!")
                    st.stop()
                else:
                    new_row_df = pd.DataFrame([new_row], columns=df.columns)
                    
                    df = pd.concat([df, new_row_df], ignore_index=True)   
                    st.session_state.actress_df = values_handling(df,'actress')  # Update session state
                    actress_worksheet().append_row(new_row)
                    st.toast('✅ Data Added Successfully!')
                    st.session_state.adding_new = False
                    time.sleep(.5)
                    st.rerun()
            else:
                st.error('Fill mandatory fields first! (*)') # Error disini
                st.stop()
        
        if cancel_new:
            st.session_state.adding_new = False
            st.rerun()


    # Sidebar
    with st.sidebar:
        st.subheader('⚙️ Page Option')
        st.header(f'Actress Listed : {len(st.session_state.actress_df):,}')
        st.markdown("---")
        with st.container(key='filter_container', horizontal=True):
            with st.container(key='status_filter'):
                st.header("Status Filters")
                show_active = st.checkbox("Active", value=True, on_change=reset_page_actress)
                show_retired = st.checkbox("Retired", value=True, on_change=reset_page_actress)
                show_no_info = st.checkbox("No Info", value=True, on_change=reset_page_actress)
                show_slow_release = st.checkbox("Slow Release", value=True, on_change=reset_page_actress)
                show_problem = st.checkbox("Problem", value=True, on_change=reset_page_actress)
                
                st.header("Review Shortcut")
                st.button("Unchecked", on_click=uncheck_all, width='stretch')
                with st.container(horizontal=True):
                    st.button("Checked", on_click=check_all, width='stretch')
                    st.button("🔃", on_click=reset_check, width='stretch')

            with st.container(key='review_filter'):
                st.header("Review Filters")
                show_review_not_checked = st.checkbox("Not Checked", on_change=reset_page_actress, key='show_review_not_checked')
                show_review_s = st.checkbox("S-Tier", on_change=reset_page_actress, key='show_review_s')
                show_review_a = st.checkbox("A-Tier", on_change=reset_page_actress, key='show_review_a')
                show_review_b = st.checkbox("B-Tier", on_change=reset_page_actress, key='show_review_b')
                show_review_c = st.checkbox("C-Tier", on_change=reset_page_actress, key='show_review_c')
                show_review_d = st.checkbox("D-Tier", on_change=reset_page_actress, key='show_review_d')
                show_review_e = st.checkbox("E-Tier", on_change=reset_page_actress, key='show_review_e')
                show_review_f = st.checkbox("F-Tier", on_change=reset_page_actress, key='show_review_f')
                show_review_drop = st.checkbox("Drop", on_change=reset_page_actress, key='show_review_drop')
        
        st.markdown("---")
        st.subheader("Management")
        if st.button("➕ Add New Actress", width='stretch'):
            st.session_state.adding_new = True
        
        if st.session_state.log_out_btn == False:
            if st.button('🔐 Logout', width='stretch'):
                st.session_state.log_out_btn = True
                st.rerun()
        else:
            st.warning('Are you sure want to logout?')
            with st.container(horizontal=True):
                if st.button('Yes', width='stretch'):
                    st.session_state.clear()
                    return 'login'
                if st.button('No', width='stretch'):
                    st.session_state.log_out_btn = False
                    st.rerun()

    # Tampilkan dialog add new jika needed
    if st.session_state.adding_new:
        add_new_actress()

    # Tampilkan dialog details jika needed
    if st.session_state.viewing_index is not None:
        show_actress_details()
        # st.session_state.viewing_index = Nonex

    st.markdown(
        """
        <style>
        .st-key-actress-navbar {
            background-color: #1D546D;
            padding: 5px;
            border-radius: 10px;
        }
        </style>
        """,
        unsafe_allow_html=True
    )
    actress_navbar = st.container(key='actress-navbar', width='stretch', horizontal=True, horizontal_alignment='distribute')
    with actress_navbar:
        if st.button('🏠 Home', width='content'):
            st.session_state.first_load_film = True
            return 'home'
        if st.button('💻', width='content'):
            st.session_state.scrap_dialog = True
        display_button = st.menu_button('👁️ Display', options=["Gallery", "Detailed"], width='content')
        if display_button:
            st.session_state.display_actress = display_button
            st.rerun()
        
    actress_navbar.float("top: 50px;z-index: 999990;")

    if st.session_state.scrap_dialog:
        display_scrap_manual()

    st.markdown("<h1 style='text-align: center; margin-bottom: 30px;'>Actress List</h1>", unsafe_allow_html=True)
    if not df.empty and 'Picture' in df.columns:
        if st.session_state.get('search_reset', False):
            st.session_state.search_reset = False
            st.session_state.search_bar = ''
        search_container = st.container(horizontal=True, vertical_alignment='bottom')
        if st.session_state.scroll_to_here:
            scroll_to_here(0,key='here')  # Scroll to the top of the page
            st.session_state.scroll_to_here = False
        with search_container:
            search_query = st.text_input("🔍 Search actress by Name (Alphabet / Kanji):", 
                            placeholder="Type name to search...", key='search_bar', on_change=reset_page_actress)
            if st.button('Clear', on_click=reset_page_actress):
                st.session_state.search_reset = True
                st.rerun()

        if device == 'Device 1':
            img_width = 110
        else:
            img_width = 101

        # Filter DataFrame berdasarkan status
        filtered_df = df.copy()

        # Buat kondisi filter
        status_conditions = []
        if show_active:
            status_conditions.append(filtered_df['Status'].str.lower() == 'active')
        if show_retired:
            status_conditions.append(filtered_df['Status'].str.lower() == 'retired')
        if show_no_info:
            status_conditions.append(filtered_df['Status'].str.lower() == 'no info')
        if show_slow_release:
            status_conditions.append(filtered_df['Status'].str.lower() == 'slow release')
        if show_problem:
            status_conditions.append(filtered_df['Status'].str.lower() == 'problem')
        
        review_conditions = []
        if show_review_drop:
            review_conditions.append(filtered_df['Review'].str.lower() == 'drop')
        if show_review_not_checked:
            review_conditions.append(filtered_df['Review'].str.lower() == 'not checked')
        if show_review_s:
            review_conditions.append(filtered_df['Review'].str.lower() == 's-tier')
        if show_review_a:
            review_conditions.append(filtered_df['Review'].str.lower() == 'a-tier')
        if show_review_b:
            review_conditions.append(filtered_df['Review'].str.lower() == 'b-tier')
        if show_review_c:
            review_conditions.append(filtered_df['Review'].str.lower() == 'c-tier')
        if show_review_d:
            review_conditions.append(filtered_df['Review'].str.lower() == 'd-tier')
        if show_review_e:
            review_conditions.append(filtered_df['Review'].str.lower() == 'e-tier')
        if show_review_f:
            review_conditions.append(filtered_df['Review'].str.lower() == 'f-tier')

        
        if status_conditions:
            status_mask = status_conditions[0]
            for cond in status_conditions[1:]:
                status_mask |= cond
        else:
            status_mask = pd.Series(False, index=filtered_df.index)
        
        if review_conditions:
            review_mask = review_conditions[0]
            for cond in review_conditions[1:]:
                review_mask |= cond
        else:
            review_mask = pd.Series(False, index=filtered_df.index)
        
        final_mask = status_mask & review_mask
        filtered_df = filtered_df[final_mask]
        if search_query and not search_query.isspace() and not filtered_df.empty:
            search_lower = search_query.lower().strip().split()
            search_mask = filtered_df.apply(
                lambda row: all(
                    word.lower() in str(row['Name (Alphabet)']).lower()
                    or word.lower() in str(row['Name (Kanji)']).lower()
                    for word in search_lower
                ),
                axis=1
            )
            filtered_df = filtered_df[search_mask]
        filtered_df = filtered_df.sort_values('Name (Alphabet)', key=lambda col: col.str.lower(), ascending=True, ignore_index=False)

        total_actress_pages = max(1, (len(filtered_df) + 30 - 1) // 30)
        st.markdown('---')
        if 'actress_page' not in st.session_state:
            st.session_state.actress_page = 1

        def set_page(p, total):
            if p>0 and p<=total:
                st.session_state.actress_page = p
        st.markdown(
            f"<div style='text-align:center; font-weight:600;padding-bottom:15px'>Page {st.session_state.actress_page}</div>",
            unsafe_allow_html=True
        )

        if total_actress_pages <= 6:
            with st.container(key='page_button', horizontal=True, horizontal_alignment='center'):
                for i in range(1, total_actress_pages + 1):
                    st.button(
                        str(i),
                        key=f'page_top_{i}',
                        disabled=(i == st.session_state.actress_page),
                        on_click=set_page,
                        args=(i,total_actress_pages)
                    )
        else:
            with st.container(key='page_button_top', horizontal=True, horizontal_alignment='center'):
                st.button('⬅️',key='previous_top', disabled=(st.session_state.actress_page == 1), on_click=set_page, args=(st.session_state.actress_page-1,total_actress_pages))
                
                start_page = max(1, st.session_state.actress_page - 1)  
                end_page = min(total_actress_pages, st.session_state.actress_page + 2)  
                
                pages_to_show = range(start_page, end_page + 1)
                
                if len(pages_to_show) < 4:
                    if start_page == 1:
                        pages_to_show = range(1, min(5, total_actress_pages + 1))
                    else:
                        pages_to_show = range(max(1, total_actress_pages - 3), total_actress_pages + 1)
                
                for i in pages_to_show:
                    st.button(
                        str(i),
                        key=f'page_top_{i}',
                        disabled=(i == st.session_state.actress_page),
                        on_click=set_page,
                        args=(i,total_actress_pages)
                    )
                
                st.button('➡️',key='next_top', disabled=(st.session_state.actress_page == total_actress_pages), on_click=set_page, args=(st.session_state.actress_page+1,total_actress_pages))
                
        
        page = st.session_state.actress_page
        
        start_idx = (page - 1) * 30 # page = 2 / Start idx = 8
        end_idx = min(start_idx + 30, len(filtered_df)) # end idx = 16
        st.markdown('---')
        if len(filtered_df) > 0:
            st.caption(f"Showing {start_idx+1}-{end_idx} from {len(filtered_df)} films")
            
            rows_to_display = filtered_df.iloc[start_idx:end_idx] #[8,15]
            if search_query and not search_query.isspace() and not filtered_df.empty:
                st.info(f'Showing {len(filtered_df)} results')
            elif search_query and not search_query.isspace() and filtered_df.empty:
                st.warning("No actresses match the selected filters.")
            
            if st.session_state.display_actress == 'Detailed':
                film_df = st.session_state.film_df
                with st.container(horizontal=True, horizontal_alignment='center'):
                    for idx in rows_to_display.index:
                        actress = df.iloc[idx]    
                        actress_film = film_df[film_df['Actress Name'].str.contains(actress['Name (Alphabet)'])]
                        watched_film = film_df[(film_df['Actress Name'].str.contains(actress['Name (Alphabet)'])) & ((film_df['Info'] == 'Decent') | (film_df['Info'] == 'Bad') | (film_df['Info'] == 'Great') | (film_df['Info'] == 'Goat'))]
                        try:
                            with st.container(width='content', key=f'card_container_{idx}'):
                                cat_url = actress['Picture'] if pd.notna(actress['Picture']) else ""
                                name_text = actress['Name (Alphabet)'] if pd.notna(actress['Name (Alphabet)']) else ""
                                kanji_text = actress['Name (Kanji)'] if pd.notna(actress['Name (Kanji)']) else ""
                                
                                review_class = actress["Review"].lower().strip().replace(" ", "-")
                                if actress['Status'] == 'Retired':
                                    review_class = 'retired'
                                
                                if len(actress_film) != 0:
                                    film_progress = (len(watched_film) / len(actress_film)) * 100
                                else:
                                    film_progress = 0

                                # Buat card dengan HTML lengkap
                                card_html = f"""
                                <div class="card-wrapper">
                                    <div class="cat-card review-{review_class}">
                                        <div class="badge-stack">
                                            <div class="review-badge review-{review_class}">
                                                {actress["Review"]}
                                            </div>
                                        </div>
                                        <div class="cat-image-container">
                                            <img src="{cat_url}" class="cat-image review-{review_class}" width="150" height="150">
                                        </div>
                                        <div class="card-divider"></div>
                                        <div class="total-badge" style="background: linear-gradient(
                                            to right,
                                            #ff8b8b {film_progress}%,
                                            #6b6b72 {film_progress}%
                                        );">
                                            {len(watched_film)}/{len(actress_film)} Watched
                                        </div>
                                        """
                                
                                if name_text and kanji_text:
                                    card_html += f"""<div class="cat-name">{name_text}</div>
                                        <div class="cat-kanji">{kanji_text}</div>
                                    """
                                elif name_text:
                                    card_html += f'<div class="cat-name">{name_text}</div>'
                                elif kanji_text:
                                    card_html += f'<div class="cat-kanji">{kanji_text}</div>'
                                
                                card_html += """</div>
                                </div>
                                """
                                st.markdown(card_html, unsafe_allow_html=True)
                                
                                # Button container untuk View Details
                                if st.button("View Details", key=f"view_{idx}", type='primary', width='stretch'):
                                    st.session_state.viewing_index = idx
                                    st.session_state.editing_index = None
                                    st.rerun()
                                copy_button(actress['Name (Kanji)'],key=f'copy_btn_{idx}', copied_label=f'Copied {actress["Name (Alphabet)"]}!')

                                        
                        except Exception as e:
                            # with col:
                            error_html = f"""
                            <div class="card-wrapper">
                                <div class="cat-card">
                                    <div style="text-align: center; color: #e74c3c;">
                                        <div style="font-size: 24px; margin-bottom: 10px;">😿</div>
                                        <div style="font-size: 14px;">Failed to load image : {e}</div>
                                    </div>
                                </div>
                            </div>
                            """
                            st.markdown(error_html, unsafe_allow_html=True)
            else:
                with st.container(horizontal=True,horizontal_alignment='center'):
                    for idx in rows_to_display.index:
                        actress = df.iloc[idx]
                        status = actress['Status']
                        if status == 'Problem':
                            status_text = 'red'
                        elif status == 'Retired':
                            status_text = 'gray'
                        elif status == 'No Info':
                            status_text = 'blue'
                        else:
                            status_text = 'orange'

                        with st.container(width=img_width+5):
                            st.markdown(f"""
                                    <div class="review-avatar review-{'-'.join(actress['Review'].lower().split(' '))}" style="
                                        width: {img_width}px;
                                        height: {img_width}px;
                                        border-radius: 50%;
                                        overflow: hidden;
                                        display: flex;
                                        justify-content: center;
                                        align-items: center;
                                        margin: 0 auto 8px auto;
                                        background: white;
                                    ">
                                        <img src="{actress['Picture']}" 
                                            style="
                                                width: 100%;
                                                height: 100%;
                                                object-fit: cover;
                                            ">
                                        <div class="review-badge-gallery review-{'-'.join(actress['Review'].lower().split(' '))}">
                                            {actress['Review'].replace('-Tier','')}
                                        </div>
                                    </div>
                                """, unsafe_allow_html=True)
                            if status != 'Active':
                                if st.button(f':{status_text}[{actress["Name (Alphabet)"]}]', width='stretch', type='tertiary', key=f'{actress["Name (Alphabet)"]}_{idx}'):
                                    st.session_state.viewing_index = idx
                                    st.session_state.editing_index = None
                                    st.rerun()
                            else:
                                if st.button(actress["Name (Alphabet)"], width='stretch', type='tertiary', key=f'{actress["Name (Alphabet)"]}_{idx}'):
                                    st.session_state.viewing_index = idx
                                    st.session_state.editing_index = None
                                    st.rerun()
        else:
            st.info('No actress match the selected filter')
        st.markdown('---')
        if total_actress_pages <= 6:
            with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
                for i in range(1, total_actress_pages + 1):
                    if st.button(
                        str(i),
                        key=f'page_bottom_{i}',
                        disabled=(i == st.session_state.actress_page),
                        on_click=set_page,
                        args=(i,total_actress_pages)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
        else:
            with st.container(key='page_button_bottom', horizontal=True, horizontal_alignment='center'):
                if st.button('⬅️',key='previous_bottom', disabled=(st.session_state.actress_page == 1), on_click=set_page, args=(st.session_state.actress_page-1,total_actress_pages)):
                    st.session_state.scroll_to_here = True
                    st.rerun()
                
                start_page = max(1, st.session_state.actress_page - 1)  
                end_page = min(total_actress_pages, st.session_state.actress_page + 2)  
                
                pages_to_show = range(start_page, end_page + 1)
                
                if len(pages_to_show) < 4:
                    if start_page == 1:
                        pages_to_show = range(1, min(5, total_actress_pages + 1))
                    else:
                        pages_to_show = range(max(1, total_actress_pages - 3), total_actress_pages + 1)
                
                for i in pages_to_show:
                    if st.button(
                        str(i),
                        key=f'page_bottom_{i}',
                        disabled=(i == st.session_state.actress_page),
                        on_click=set_page,
                        args=(i,total_actress_pages)
                    ):
                        st.session_state.scroll_to_here = True
                        st.rerun()
                
                if st.button('➡️',key='next_bottom', disabled=(st.session_state.actress_page == total_actress_pages), on_click=set_page, args=(st.session_state.actress_page+1,total_actress_pages)):
                    st.session_state.scroll_to_here = True    
                    st.rerun()
    else:
        st.info("No actress data available. Click 'Add New Actress' to get started!")
    
    # CSS untuk styling card yang estetik
    st.markdown("""
    <style>
        ul[data-testid="stSelectboxVirtualDropdown"] li:nth-child(odd){
            background-color:#202124 !important;
        }

        ul[data-testid="stSelectboxVirtualDropdown"] li:nth-child(even){
            background-color:#2d2f31 !important;
        }

        /* Container untuk beberapa badge */
        .badge-stack {
            position: absolute;
            top: 5px;
            right: 10px;
            display: flex;
            flex-direction: column;
            justify-content: flex-end;
            gap: 6px;
            z-index: 10;
        }

        /* Review badge */
        .review-badge {
            padding: 5px 10px;
            border-radius: 20px;
            font-size: 10px;
            font-weight: 700;
            text-transform: uppercase;
            text-align: center;
            color: white;
            box-shadow: 0 2px 6px rgba(0,0,0,0.15);
        }
        
        .total-badge {
            padding: 5px 10px;
            border-radius: 20px;
            font-size: 10px;
            font-weight: 700;
            text-align: center;
            color: white;
            box-shadow: 0 2px 6px rgba(0,0,0,0.15);
            # background-color: #ff8b8b !important;
        }

        /* Warna review */
        .review-drop { background-color: #7f8c8d !important; }
        .review-not-checked {
            background-color: #bdc3c7 !important;
            color: #2c3e50 !important;
        }
        .review-retired { background-color: #8b0000 !important; }
                
        .review-s-tier { 
            background-color: #FFD700 !important; 
            color: #2c3e50 !important;
        }

        .review-a-tier { background-color: #9b59b6 !important; }
        .review-b-tier { background-color: #3498db !important; }
        .review-c-tier { 
            background-color: #2ecc71 !important; 
            color: #2c3e50 !important;
        }
        .review-d-tier { background-color: #e67e22 !important; }
        .review-e-tier { background-color: #ff8c42 !important; }
        .review-f-tier { background-color: #e74c3c !important; }

        /* Supaya badge nempel di card */
        .cat-card {
            position: relative;
        }

        .cat-card {
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            text-align: center;
            padding: 15px 15px;
            margin-bottom: 15px;
            border-radius: 15px;
            border: 2.5px solid transparent;   /* ⬅ penting */
            background: linear-gradient(135deg, #ffffff 0%, #e8ebee 100%);
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
            transition: all 0.3s ease;
            min-height: 260px;
            width: 100%;
            max-width: 190px;
            cursor: pointer;
        }
                
        /* ===== BORDER BASED ON TIER ===== */
        .review-wrapper {
            position: relative;
            display: inline-block;
        }

        .review-avatar {
            border-radius: 50%;
            overflow: hidden;
            border: 3px solid transparent;
        }

        .review-badge-gallery {
            position: absolute;
            top: -5px;
            right: 8px;
            padding: 6px 12px;
            font-size: 12px;
            font-weight: bold;
            border-radius: 50%;
            background: white;
            box-shadow: 0 3px 8px rgba(0,0,0,0.3);
            z-index: 20;
        }
        
        .status-badge-gallery {
            position: absolute;
            top: -5px;
            right: 75px;
            padding: 6px 12px;
            font-size: 12px;
            font-weight: bold;
            border-radius: 50%;
            background: white;
            box-shadow: 0 3px 8px rgba(0,0,0,0.3);
            z-index: 20;
        }
        
        .status-active { 
            background-color: #2ecc71 !important; 
            color: #2c3e50 !important;
        }
                
        .status-retired { 
            background-color: #e74c3c !important; 
            color: #ffffff !important;
        }
                
        .status-active { 
            background-color: #2ecc71 !important; 
            color: #2c3e50 !important;
        }
                
        .status-active { 
            background-color: #2ecc71 !important; 
            color: #2c3e50 !important;
        }

        .review-retired { border-color: #8b0000 !important; }
                
        .review-s-tier { border-color: #FFD700 !important; }
        
        .review-a-tier { border-color: #9b59b6 !important; }
        
        .review-b-tier { border-color: #3498db !important; }
        
        .review-c-tier { border-color: #2ecc71 !important; }
        
        .review-d-tier { border-color: #e67e22 !important; }
        
        .review-e-tier { border-color: #ff8c42 !important; }
        
        .review-f-tier { border-color: #e74c3c !important; }
        
        .cat-image-container {
            display: flex;
            justify-content: center;
            align-items: center;
            margin-bottom: 15px;
            width: 115px;
            height: 115px;
            overflow: hidden;
            border-radius: 10px;
            background: linear-gradient(135deg, #F5E5E1 0%, #f8f9fa 100%);
        }
                
        .cat-image {
            border-radius: 10px;
            object-fit: cover;
            max-width: 115px;
            max-height: 115px;
            border: 2.5px solid transparent;
        }
                
        .cat-name {
            font-weight: 700;
            font-size: 13px;
            color: #2c3e50;
            margin: 5px 0;
            line-height: 1.3;
        }
                
        .cat-kanji {
            font-size: 15px;
            color: #e74c3c;
            margin: 5px 0;
            font-weight: 500;
            line-height: 1.3;
        }
                
        .card-divider {
            width: 50px;
            height: 2px;
            background: linear-gradient(90deg, #ff6b6b, #ffa726);
            margin: 8px 0;
            border-radius: 2px;
        }
                
        .card-wrapper {
            display: flex;
            justify-content: center;
            align-items: center;
            padding: 5px;
            width: 100%;
        }
                
        .button-container {
            display: flex;
            gap: 5px;
            margin-top: 10px;
            width: 100%;
        }
                
        .button-container button {
            flex: 1;
        }
    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    <style>
    @media (max-width: 768px) {
        section[data-testid="stSidebar"] {
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            width: 100vw !important;
            min-width: 100vw !important;
            max-width: 100vw !important;
            height: 100vh !important;
            z-index: 999999 !important;
        }

        section[data-testid="stSidebar"] > div {
            width: 100vw !important;
        }

        [data-testid="stSidebarResizeHandle"],
        div[data-testid="stSidebar"] .resize-handle {
            display: none !important;
        }
    }
    """, unsafe_allow_html=True)
