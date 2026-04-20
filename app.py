import streamlit as st
import random
import streamlit.components.v1 as components
import markdown
import os
import sys
import base64
import re

# ================== CẤU HÌNH TRANG ==================
st.set_page_config(page_title="Hành Tinh Khoa Học Kỳ Thú", layout="wide")

# KHỞI TẠO TRẠNG THÁI GIAO DIỆN
if 'theme' not in st.session_state:
    st.session_state.theme = 'light'
if 'child_name' not in st.session_state:
    st.session_state.child_name = None

# Hàm đổi giao diện
def toggle_theme():
    st.session_state.theme = 'light' if st.session_state.theme == 'dark' else 'dark'



# ================== KIỂM TRA TÊN BÉ (GIAO DIỆN CHÀO MỪNG SIÊU CẤP ĐÁNG YÊU) ==================
if st.session_state.child_name is None:
    is_dark = st.session_state.theme == 'dark'
    
    # Thiết lập màu sắc động theo theme để trang chào mừng cũng đổi màu theo
    w_bg = "linear-gradient(135deg, #1b2735 0%, #090a0f 100%)" if is_dark else "linear-gradient(135deg, #a1c4fd 0%, #c2e9fb 100%)"
    w_card_bg = "rgba(255, 255, 255, 0.95)" if not is_dark else "rgba(30, 41, 59, 0.95)"
    w_text_color = "#E91E63" if not is_dark else "#F48FB1"
    w_sub_color = "#0277BD" if not is_dark else "#81D4FA"
    w_celestial = "🌙" if is_dark else "🥰"
    w_celestial_bg = "radial-gradient(circle, #FFFDE7, #FFF9C4)" if is_dark else "radial-gradient(circle, #FFEB3B, #FBC02D)"


    with st.container():
        # CSS riêng cho trang chào mừng
        st.markdown(f"""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Baloo+2:wght@600;800&family=Patrick+Hand&display=swap');
            
            .stApp {{
                background: {w_bg} !important;
                background-size: 200% 200% !important;
                animation: gradientBG 10s ease infinite !important;
            }}
            
            @keyframes gradientBG {{
                0% {{ background-position: 0% 50%; }}
                50% {{ background-position: 100% 50%; }}
                100% {{ background-position: 0% 50%; }}
            }}
            
            /* Xóa khoảng trắng trên cùng mặc định của Streamlit */
            [data-testid="stAppViewContainer"] > section:nth-child(2) > div:nth-child(1) {{
                padding-top: 2rem !important;
                padding-bottom: 0rem !important;
            }}
            
            /* Biến toàn bộ khung chính của Streamlit thành cái thẻ card */
            [data-testid="stAppViewContainer"] .block-container {{
                background: {w_card_bg} !important;
                border-radius: 40px !important;
                padding: 60px 40px !important;
                box-shadow: 0 20px 50px rgba(0,0,0,0.15), inset 0 0 0 8px rgba(255, 255, 255, 0.5) !important;
                border: 4px solid {w_text_color} !important;
                max-width: 800px !important;
                margin: 10vh auto 0 auto !important;
                animation: popIn 0.8s cubic-bezier(0.175, 0.885, 0.32, 1.275) forwards !important;
                position: relative !important;
                z-index: 10;
            }}
            
            [data-testid="stAppViewContainer"] .block-container::before {{
                content: '✨';
                position: absolute; top: 20px; left: 30px; font-size: 40px;
                animation: twinkle 2s infinite alternate;
            }}
            [data-testid="stAppViewContainer"] .block-container::after {{
                content: '🚀';
                position: absolute; bottom: 20px; right: 30px; font-size: 45px;
                animation: floatUp 3s infinite ease-in-out;
            }}
            
            @keyframes popIn {{
                0% {{ opacity: 0; transform: scale(0.8) translateY(50px); }}
                100% {{ opacity: 1; transform: scale(1) translateY(0); }}
            }}
            @keyframes twinkle {{ 0% {{ opacity: 0.5; transform: scale(0.8); }} 100% {{ opacity: 1; transform: scale(1.2); }} }}
            @keyframes floatUp {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-15px); }} }}
            
            .welcome-title-new {{
                font-family: 'Baloo 2', cursive;
                color: {w_text_color};
                font-size: 55px;
                line-height: 1.2;
                margin-bottom: 10px;
                text-shadow: 2px 2px 0px white, 4px 4px 0px rgba(0,0,0,0.1);
                text-align: center;
            }}
            
            .welcome-sub-new {{
                font-family: 'Arial', sans-serif;
                font-weight: bold;
                color: {w_sub_color};
                font-size: 32px;
                margin-bottom: 30px;
                text-align: center;
            }}
            
            /* Tùy chỉnh input tên bé */
            div[data-baseweb="input"] {{
                background-color: #FFF !important;
                border: 4px dashed {w_sub_color} !important;
                border-radius: 25px !important;
                height: 70px !important;
                transition: all 0.3s ease !important;
            }}
            div[data-baseweb="input"]:focus-within {{
                border-style: solid !important;
                border-color: {w_text_color} !important;
                box-shadow: 0 0 15px rgba(233, 30, 99, 0.3) !important;
                transform: scale(1.02) !important;
            }}
            input {{
                font-family: 'Baloo 2', cursive !important;
                font-size: 26px !important;
                color: {w_text_color} !important;
                text-align: center !important;
            }}
            input::placeholder {{
                color: #B0BEC5 !important;
                font-style: italic !important;
            }}
            
            /* Box chứa mặt cười/mặt trăng */
            .celestial-box {{
                width: 130px; height: 130px;
                margin: -90px auto 20px auto;
                background: {w_celestial_bg};
                border-radius: 50%;
                display: flex; align-items: center; justify-content: center;
                font-size: 70px;
                border: 6px solid white;
                box-shadow: 0 10px 20px rgba(0,0,0,0.15);
                z-index: 10; position: relative;
                animation: gentleBop 2.5s infinite ease-in-out;
            }}
            @keyframes gentleBop {{ 0%, 100% {{ transform: translateY(0) rotate(-5deg); }} 50% {{ transform: translateY(-15px) rotate(5deg); }} }}
            
            /* Nút bấm siêu tròn */
            .btn-confirm {{
                margin-top: 25px !important;
            }}
            .btn-confirm button {{
                background: linear-gradient(45deg, #FF4081, #FF9100) !important;
                color: white !important;
                font-family: 'Baloo 2', cursive !important;
                font-size: 26px !important;
                border: none !important;
                border-radius: 50px !important;
                height: 70px !important;
                box-shadow: 0 8px 0 #C51162, 0 10px 20px rgba(0,0,0,0.25) !important;
                transition: transform 0.05s ease, box-shadow 0.05s ease !important;
                letter-spacing: 1px !important;
                cursor: pointer !important;
            }}
            .btn-confirm button:hover {{
                transform: translateY(3px) !important;
                box-shadow: 0 5px 0 #C51162, 0 8px 15px rgba(0,0,0,0.2) !important;
                filter: brightness(1.08) !important;
            }}
            .btn-confirm button:active {{
                transform: translateY(8px) !important;
                box-shadow: 0 0px 0 #C51162, 0 3px 8px rgba(0,0,0,0.15) !important;
                filter: brightness(0.95) !important;
                transition: transform 0.03s ease, box-shadow 0.03s ease !important;
            }}
        </style>
        """, unsafe_allow_html=True)
        
        # Gộp 3 call markdown thành 1 để giảm DOM update
        st.markdown(f"""
            <div class="celestial-box">{w_celestial}</div>
            <div class="welcome-title-new">Thế Giới Khoa Học Kỳ Thú! 🔭</div>
            <div class="welcome-sub-new">Nhập tên của bé để bắt đầu hành trình khám phá nhé 🎈</div>
        """, unsafe_allow_html=True)
        
        col_w1, col_w2, col_w3 = st.columns([1, 2, 1])
        with col_w2:
            name_input = st.text_input("Tên của bé là:", placeholder="Ví dụ: Tít, Bông, Su 🍓...", key="input_name", label_visibility="collapsed")
            
            st.markdown('<div class="btn-confirm">', unsafe_allow_html=True)
            confirm_btn = st.button("BẮT ĐẦU KHÁM PHÁ THÔI! 🚀", use_container_width=True)
            st.markdown('</div>', unsafe_allow_html=True)
            
            if confirm_btn:
                if name_input.strip():
                    st.session_state.child_name = name_input
                    st.rerun()
                else:
                    st.toast("🙈 Bé chưa nhập tên rồi! Nhập tên để bắt đầu nhé 🚀", icon="⚠️")

    st.stop()

# Tên bé để dùng xuyên suốt
child_name = st.session_state.child_name

# ================== LOGIC GIAO DIỆN DỰA TRÊN THEME ==================
is_dark = st.session_state.theme == 'dark'

if is_dark:
    bg_style = "radial-gradient(ellipse at bottom, #FCE4EC 0%, #F8BBD0 100%)" # Màu hồng nhạt
    title_color = "#81C784"
    sun_display = "none"
    moon_display = "block"
    ray_display = "none"
    rainbow_display = "none"
    sky_display = "block"   # sao rơi
else:
    bg_style = "linear-gradient(to bottom, #87CEEB 0%, #B2EBF2 50%, #DCEDC8 100%)"
    title_color = "#1B5E20"
    sun_display = "block"
    moon_display = "none"
    ray_display = "block"
    rainbow_display = "block"
    sky_display = "none"    # ẩn sao rơi

# Tạo sao rơi 1 lần duy nhất, lưu vào session_state để không random lại khi re-render
if 'stars_html' not in st.session_state:
    _stars = ""
    for _ in range(35):
        top, left = random.uniform(-10, 60), random.uniform(0, 100)
        duration, delay, size = random.uniform(4, 9), random.uniform(0, 6), random.uniform(0.7, 1.8)
        _stars += f'<div class="star" style="--top:{top:.2f}%; --left:{left:.2f}%; --duration:{duration:.2f}s; --delay:{delay:.2f}s; --size:{size:.2f};"></div>'
    st.session_state.stars_html = _stars
stars_html = st.session_state.stars_html

    

# ================== GIAO DIỆN SIÊU CẤP RỰC RỠ ==================
st.markdown(f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Patrick+Hand&display=swap');

    /* NỀN TRỜI ĐỘNG - TRANSITION MƯỢT */
    .stApp {{
        background: {bg_style} !important;
        overflow-x: hidden;
        transition: background 1s ease !important;
    }}

    /* XÓA KHOẢNG TRẮNG CỦA STREAMLIT */
    .main, [data-testid="stAppViewContainer"], [data-testid="stVerticalBlock"],
    [data-testid="stMain"], [data-testid="stHorizontalBlock"], [data-testid="stColumn"] {{
        background-color: transparent !important;
        background-image: none !important;
    }}
    [data-testid="stAppViewContainer"] > section:nth-child(2) > div:nth-child(1) {{
        padding-top: 0rem !important;
        padding-bottom: 0rem !important;
    }}
    [data-testid="stHeader"] {{ display: none; }}

    /* --- SAO RƠI (ẩn/hiện bằng display) --- */
    #night-sky {{
        display: {sky_display};
        position: fixed; z-index: 0; top: 0; left: 0; width: 100vw; height: 100vh;
        overflow: hidden; pointer-events: none;
    }}
    .star {{
        position: absolute; background: linear-gradient(-45deg, #E040FB, rgba(224,64,251,0)); /* Màu tím tệp dần */
        filter: drop-shadow(0 0 8px #EA80FC); /* Viền sáng tím */
        width: calc(var(--size) * 3px); height: calc(var(--size) * 120px);
        transform: rotate(-45deg);
        animation: shooting-star var(--duration) var(--delay) ease-in-out infinite;
        top: var(--top); left: var(--left); opacity: 0;
    }}
    .star::after {{
        content: ""; position: absolute; bottom: -12px; left: -5px;
        width: calc(var(--size) * 8px); height: calc(var(--size) * 8px);
        border: #E040FB 3.5px solid; background-color: #E040FB;
        clip-path: polygon(0% 50%,40% 40%,50% 0%,60% 40%,100% 50%,60% 60%,50% 100%,40% 60%,0% 50%);
        transform: rotate(45deg);
    }}
    @keyframes shooting-star {{
        0%   {{ opacity: 0; transform: translate(0,0) rotate(-45deg); }}
        10%  {{ opacity: 1; }}
        100% {{ transform: translate(100vw,100vw) rotate(-45deg); }}
    }}

    /* --- ĐÁM MÂY BAY --- */
    .cloud {{
        position: fixed; background: white; width: 180px; height: 60px; border-radius: 50px;
        opacity: 0.6; /* Trắng nhạt */
        left: -250px;
        z-index: 1; box-shadow: 0 8px 15px rgba(0,0,0,0.05);
        animation: floatCloud linear infinite;
    }}
    @keyframes floatCloud {{ 
        0%   {{ transform: translateX(-250px); }} 
        100% {{ transform: translateX(110vw); }} 
    }}
    .cloud::after, .cloud::before {{ content: ''; position: absolute; background: white; border-radius: 50%; }}
    .cloud::after  {{ width: 90px; height: 90px; top: -45px; left: 30px; }}
    .cloud::before {{ width: 70px; height: 70px; top: -30px; right: 30px; }}

    /* --- CẦU VỒNG --- */
    .rainbow {{
        display: {rainbow_display};
        position: fixed; top: 150px; left: 50%; transform: translateX(-50%);
        width: 1000px; height: 500px; border-radius: 500px 500px 0 0;
        background: radial-gradient(circle at 50% 100%, transparent 40%,
            rgba(255,0,0,0.15) 42%, rgba(255,165,0,0.15) 47%,
            rgba(255,255,0,0.15) 52%, rgba(0,128,0,0.15) 57%,
            rgba(0,0,255,0.15) 62%, rgba(75,0,130,0.15) 67%,
            rgba(238,130,238,0.15) 72%, transparent 75%);
        z-index: 2; filter: blur(8px); pointer-events: none;
        transition: opacity 0.8s ease;
    }}

    /* --- TIA NẮNG XOAY --- */
    .sunrays {{
        display: {ray_display};
        position: fixed; top: -105px; right: -135px; width: 500px; height: 500px;
        background: repeating-conic-gradient(from 0deg, transparent 0deg 20deg, rgba(255,255,255,0.2) 25deg 30deg);
        mask-image: radial-gradient(circle at center, black 0%, transparent 70%);
        -webkit-mask-image: radial-gradient(circle at center, black 0%, transparent 70%);
        animation: raysRotate 20s linear infinite; z-index: 100; pointer-events: none;
        transition: opacity 0.8s ease;
    }}
    @keyframes raysRotate {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}

    /* --- MẶT TRỜI --- */
    .sun-container {{
        display: {sun_display};
        position: fixed; top: 100px; right: 50px; z-index: 101;
        animation: floatSun 3s ease-in-out infinite;
        transition: opacity 0.6s ease;
    }}
    .sun-body {{
        width: 130px; height: 130px;
        background: radial-gradient(circle, #FFEB3B, #FBC02D);
        border-radius: 50%;
        box-shadow: 0 0 50px #FFF176, inset -10px -10px 20px rgba(251,192,45,0.5);
        display: flex; align-items: center; justify-content: center;
        position: relative; border: 5px solid #FFF176;
    }}
    .sun-face-cute {{ font-size: 60px; z-index: 2; margin-bottom: 10px; }}
    @keyframes floatSun {{ 0%,100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-15px); }} }}

    /* --- MẶT TRĂNG --- */
    .moon-container {{
        display: {moon_display};
        position: fixed; top: 100px; right: 50px; z-index: 101;
        animation: floatMoon 3s ease-in-out infinite;
        transition: opacity 0.6s ease;
    }}
    .moon-body {{
        width: 130px; height: 130px;
        background: radial-gradient(circle, #FFFDE7, #FFF9C4);
        border-radius: 50%;
        box-shadow: 0 0 50px #FFF9C4, inset -10px -10px 20px rgba(255,249,196,0.5);
        display: flex; align-items: center; justify-content: center;
        position: relative; border: 5px solid #FFFDE7;
    }}
    .moon-face-cute {{ font-size: 60px; z-index: 2; margin-bottom: 10px; }}
    @keyframes floatMoon {{ 0%,100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-15px); }} }}

    /* --- TIÊU ĐỀ --- */
    @keyframes textGradient {{
        0% {{ background-position: 0% 50%; }}
        50% {{ background-position: 100% 50%; }}
        100% {{ background-position: 0% 50%; }}
    }}
    @keyframes spin3D {{
        0% {{ transform: perspective(800px) rotateY(0deg) translateY(0px) scale(1); filter: drop-shadow(0px 10px 5px rgba(0,0,0,0.4)); }}
        25% {{ transform: perspective(800px) rotateY(90deg) translateY(-15px) scale(1.1); filter: drop-shadow(15px 15px 10px rgba(0,0,0,0.2)); }}
        50% {{ transform: perspective(800px) rotateY(180deg) translateY(0px) scale(1); filter: drop-shadow(0px 10px 5px rgba(0,0,0,0.4)); }}
        75% {{ transform: perspective(800px) rotateY(270deg) translateY(15px) scale(0.9); filter: drop-shadow(-15px 5px 10px rgba(0,0,0,0.2)); }}
        100% {{ transform: perspective(800px) rotateY(360deg) translateY(0px) scale(1); filter: drop-shadow(0px 10px 5px rgba(0,0,0,0.4)); }}
    }}
    .main-title {{
        font-family: 'Arial', sans-serif;
        font-size: clamp(60px, 10vw, 90px) !important;
        text-align: center; margin-top: 5px; z-index: 10; position: relative;
        background: linear-gradient(45deg, #FF0000, #FF7F00, #00C853, #2962FF, #AA00FF);
        background-size: 300% 300%;
        animation: textGradient 5s ease infinite;
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 900;
        /* Hiệu ứng 3D khối dầy cho chữ */
        filter: drop-shadow(2px 2px 0px #FFF) drop-shadow(3px 3px 0px #FFEB3B) drop-shadow(5px 5px 6px rgba(0,0,0,0.5));
    }}
    .main-title-icon {{
        display: inline-block;
        -webkit-text-fill-color: initial;
        animation: spin3D 4s infinite linear;
        border-radius: 50%;
        margin: 0 15px;
    }}

    /* --- KHUNG KẾT QUẢ --- */
    .result-container {{
        background: rgba(255,255,255,0.9); border-radius: 45px; padding: 45px;
        border: 12px solid #FFCA28; margin-top: 40px;
        box-shadow: 0 20px 40px rgba(0,0,0,0.1);
        position: relative; z-index: 10;
    }}
    .result-body-text {{
        font-size: 38px !important; line-height: 1.6;
        color: #37474F; font-family: 'Arial', sans-serif; font-weight: bold;
    }}
    .result-container img, .result-body-text img {{
        max-width: 100% !important;
        height: auto !important;
        border-radius: 15px !important;
        box-shadow: 0 10px 20px rgba(0,0,0,0.15) !important;
        display: block !important;
        margin: 20px auto !important;
        border: 4px solid #FFCA28 !important;
    }}

    /* --- ẨN Ô TẢI ẢNH MẶC ĐỊNH ĐỂ CHỨA NÚT JS --- */
    div[data-testid="stFileUploader"] {{
        position: absolute !important;
        opacity: 0 !important; /* Xóa tàng hình, đảm bảo code click trong Js chạy được */
        width: 1px !important;
        height: 1px !important;
        overflow: hidden !important;
        pointer-events: none !important;
    }}

    /* --- Ô NHẬP LIỆU (giữ cố định tỉ lệ cả 2 mode) --- */
    div[data-baseweb="input"] {{
        background-color: rgba(255,255,255,0.9) !important;
        border: 6px solid #FFCA28 !important;
        border-radius: 35px !important;
        height: 80px !important;
        transition: background-color 0.5s ease, border-color 0.5s ease;
    }}
    input {{
        font-size: 30px !important;
        color: #D81B60 !important;
    }}

    /* --- NÚT BẤM --- */
    .stButton button {{
        background: linear-gradient(135deg, #FFEB3B, #FBC02D) !important;
        color: #003087 !important;
        font-family: 'Arial', sans-serif !important;
        font-weight: bold !important;
        border-radius: 40px !important;
        border: 4px solid #FF9800 !important;
        box-shadow: 0 6px 0px #C67100, 0 10px 20px rgba(0,0,0,0.2) !important;
        transition: all 0.15s ease-in-out !important;
    }}
    .stButton button:hover  {{ transform: translateY(2px) !important; box-shadow: 0 4px 0px #C67100 !important; }}
    .stButton button:active {{ transform: translateY(5px) !important; box-shadow: 0 1px 0px #C67100 !important; }}

    /* Nút Tìm kiếm - nhỏ hơn và căn giữa */
    div.stButton > button[kind="secondary"] {{
        font-size: 28px !important; height: 80px !important;
        width: auto !important;
        min-width: 280px !important;
        display: block !important;
        margin: 0 auto !important;
    }}

    /* --- ICON 3D --- */
    .icon-3d {{
        position: fixed; bottom: 20px; width: 110px; z-index: 10;
        filter: drop-shadow(0 10px 15px rgba(0,0,0,0.2));
        transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
    }}

    /* Nút toggle tàng hình đè lên mặt trời/trăng */
    div[data-testid="stColumn"]:nth-child(7) button {{
        position: fixed !important;
        top: 100px !important; right: 50px !important;
        width: 130px !important; height: 130px !important;
        opacity: 0 !important;
        z-index: 102 !important;
        cursor: pointer !important;
    }}
</style>

<div id="night-sky">{stars_html}</div>

<div class="cloud" style="top: 15%; animation-duration: 40s; transform: scale(0.8);"></div>
<div class="cloud" style="top: 35%; animation-duration: 55s; transform: scale(1.1); animation-delay: -15s;"></div>
<div class="cloud" style="top: 55%; animation-duration: 65s; transform: scale(0.9); animation-delay: -30s;"></div>

<div class="sun-container"><div class="sun-body"><div class="sun-face-cute">🥰</div></div></div>
<div class="rainbow"></div>
<div class="sunrays"></div>

<div class="moon-container"><div class="moon-body"><div class="moon-face-cute">🌙</div></div></div>

""", unsafe_allow_html=True)

# ================== HÀNG TIÊU ĐỀ NGANG ==================
st.markdown(f'<h1 class="main-title"><span class="main-title-icon">🌍</span> THẾ GIỚI KHOA HỌC <span class="main-title-icon">🪐</span></h1>', unsafe_allow_html=True)
st.markdown(f'<p style="text-align:center; font-family:\'Arial\', sans-serif; font-weight:bold; font-size:32px; color:#0277BD; margin-top:-10px; transition: color 0.8s ease;">Hỏi AI để khám phá vạn vật quanh ta, {child_name} nhé!</p>', unsafe_allow_html=True)
# Nút toggle tàng hình đè lên mặt trời/mặt trăng
with st.container():
    cols = st.columns([1, 1, 1, 1, 1, 6, 1])
    with cols[6]:
        if st.button("🔄", on_click=toggle_theme, key="invisible_theme_btn"):
            pass
# ================== KẾT NỐI HỆ THỐNG AI TỪ DỰ ÁN KHTN-01 ==================
import sys
import os
from pathlib import Path

# Tự động lấy đường dẫn tuyệt đối của thư mục chứa file app.py
current_dir = os.path.dirname(os.path.abspath(__file__))
khtn_path = current_dir

if khtn_path not in sys.path:
    sys.path.insert(0, khtn_path)

@st.cache_resource
def init_scientific_discovery_ai():
    try:
        from dotenv import load_dotenv
        env_path = os.path.join(khtn_path, ".env")
        if os.path.exists(env_path):
            load_dotenv(env_path)

        from core_backend import SystemCore
        core = SystemCore.get_instance()
            
        return core
    except Exception as e:
        import traceback
        traceback.print_exc()
        st.error(f"⚠️ Lỗi khởi tạo hệ thống AI: {e}")
        return None

# ================== NHẬP LIỆU VÀ TRẠNG THÁI ==================
if 'trigger_search' not in st.session_state:
    st.session_state.trigger_search = False
if 'current_answer' not in st.session_state:
    st.session_state.current_answer = None

def do_search():
    st.session_state.trigger_search = True

col_search1, col_search2, col_search3 = st.columns([1, 2.2, 1])
with col_search2:
    # Ô Tải ảnh giờ đây được ẩn bằng CSS (.stFileUploader) và click gián tiếp qua nút JS
    uploaded_file = st.file_uploader("", type=["png", "jpg", "jpeg"], label_visibility="collapsed")
    
    pil_image = None
    if uploaded_file:
        from PIL import Image
        pil_image = Image.open(uploaded_file)
        st.markdown("<p style='text-align: center; color: #D81B60; font-family: Arial; font-weight: bold;'>📸 Ảnh bé tải lên nè:</p>", unsafe_allow_html=True)
        i_col1, i_col2, i_col3 = st.columns([1, 1, 1])
        with i_col2:
            st.image(pil_image, use_column_width=True)

    query = st.text_input("", placeholder=f"{child_name} muốn hỏi điều gì nhỉ?...", label_visibility="collapsed", key="voice_query", on_change=do_search)
    # Căn giữa nút
    btn_col1, btn_col2, btn_col3 = st.columns([1, 1.5, 1])
    with btn_col2:
        search_btn = st.button("🔍 CÙNG KHÁM PHÁ NÀO!", key="search_btn", use_container_width=True, on_click=do_search)

# Nút mic nổi bên phải ô nhập liệu (dùng Web Speech API)
components.html("""
<script>
const parentDoc = window.parent.document;

// Tránh tạo nút nhiều lần nếu Streamlit re-render
if (!parentDoc.getElementById('mic-btn-injected')) {
    
    // 1. Nhúng CSS vào trang gốc
    const style = parentDoc.createElement('style');
    style.innerHTML = `
        #mic-btn-injected {
            position: absolute;
            top: 50%;
            transform: translateY(-50%);
            right: 15px;
            width: 50px; height: 50px;
            border-radius: 50%;
            background: linear-gradient(135deg, #FF4081, #FF9100);
            border: 3px solid white; cursor: pointer;
            box-shadow: 0 4px 10px rgba(255, 64, 129, 0.4);
            display: flex; align-items: center; justify-content: center;
            font-size: 24px;
            transition: all 0.2s ease;
            z-index: 999;
        }
        #mic-btn-injected:hover { transform: translateY(-50%) scale(1.1); box-shadow: 0 6px 15px rgba(255,64,129,0.6); }
        #mic-btn-injected:active { transform: translateY(-50%) scale(0.95); }
        #mic-btn-injected.listening {
            background: linear-gradient(135deg, #E91E63, #C62828);
            animation: pulse-mic 1.2s infinite;
        }
        @keyframes pulse-mic {
            0%, 100% { box-shadow: 0 0 0 0 rgba(233,30,99,0.6); border-color: white; }
            50%       { box-shadow: 0 0 0 15px rgba(233,30,99,0); border-color: #FFCDD2; }
        }
        
        #img-btn-injected {
            position: absolute;
            top: 50%;
            transform: translateY(-50%);
            right: 75px; /* Bên trái nút mic */
            width: 50px; height: 50px;
            border-radius: 50%;
            background: linear-gradient(135deg, #00BCD4, #2196F3);
            border: 3px solid white; cursor: pointer;
            box-shadow: 0 4px 10px rgba(0, 188, 212, 0.4);
            display: flex; align-items: center; justify-content: center;
            font-size: 24px;
            transition: all 0.2s ease;
            z-index: 999;
        }
        #img-btn-injected:hover { transform: translateY(-50%) scale(1.1); box-shadow: 0 6px 15px rgba(0,188,212,0.6); }
        #img-btn-injected:active { transform: translateY(-50%) scale(0.95); }
        
        #mic-status-injected {
            position: absolute;
            top: 70px;
            right: 0px;
            font-size: 16px; color: #E91E63;
            font-family: 'Arial', sans-serif;
            font-weight: bold; display: none;
            z-index: 999;
            background: rgba(255,255,255,0.95);
            padding: 4px 10px; border-radius: 10px;
            box-shadow: 0 4px 10px rgba(0,0,0,0.1);
        }
    `;
    parentDoc.head.appendChild(style);

    // 2. Tạo nút bấm nghe
    const btn = parentDoc.createElement('button');
    btn.id = 'mic-btn-injected';
    btn.title = 'Nhấn để nói với AI';
    btn.innerHTML = '🎤';
    
    // Tạo nút hình ảnh
    const imgBtn = parentDoc.createElement('button');
    imgBtn.id = 'img-btn-injected';
    imgBtn.title = 'Tải ảnh bài tập lên nhé';
    imgBtn.innerHTML = '🖼️';

    // Xử lý nút bấm hình ảnh
    imgBtn.addEventListener('click', (e) => {
        e.preventDefault();
        // Nhấp vào input file thật của Streamlit đang bị ẩn
        const fileInput = parentDoc.querySelector('div[data-testid="stFileUploader"] input[type="file"]');
        if (fileInput) { fileInput.click(); }
    });

    // 3. Tạo dòng trạng thái
    const status = parentDoc.createElement('div');
    status.id = 'mic-status-injected';
    status.innerHTML = '🔴 Đang nghe bé nói...';

    // Xác định ô text_input để gắn các nút vào sát bên phải
    const inputs = parentDoc.querySelectorAll('input[type="text"]');
    let targetWrapper = null;
    let targetInput = null;
    for (const inp of inputs) {
        if (inp.getAttribute('aria-label') === '' || inp.placeholder.includes('thắc mắc')) {
            targetInput = inp;
            targetWrapper = inp.closest('div[data-baseweb="input"]');
            break;
        }
    }
    
    // Gắn vào DOM
    if (targetWrapper && targetInput) {
        targetWrapper.style.position = 'relative'; 
        targetInput.style.paddingRight = '130px'; // Lùi chữ lại tránh đè cả 2 nút (50px + 50px + margin)
        targetWrapper.appendChild(imgBtn);
        targetWrapper.appendChild(btn);
        targetWrapper.appendChild(status);
    } else {
        // Dự phòng
        btn.style.position = 'fixed'; btn.style.right = '30px';
        imgBtn.style.position = 'fixed'; imgBtn.style.right = '90px';
        parentDoc.body.appendChild(imgBtn);
        parentDoc.body.appendChild(btn);
        parentDoc.body.appendChild(status);
    }

    // 4. Khởi tạo Web Speech API
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition || parentDoc.defaultView.SpeechRecognition || parentDoc.defaultView.webkitSpeechRecognition;
    
    if (!SpeechRecognition) {
        btn.title = 'Trình duyệt của bé chưa hỗ trợ giọng nói 😢';
        btn.style.filter = 'grayscale(100%)';
        btn.style.cursor = 'not-allowed';
    } else {
        const recognition = new SpeechRecognition();
        recognition.lang = 'vi-VN';
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        let isListening = false;

        btn.addEventListener('click', () => {
            if (isListening) {
                recognition.stop();
            } else {
                try {
                    recognition.start();
                } catch(e) { console.log(e); }
            }
        });

        recognition.onstart = () => {
            isListening = true;
            btn.classList.add('listening');
            btn.innerHTML = '⏹';
            status.style.display = 'block';
        };

        recognition.onend = () => {
            isListening = false;
            btn.classList.remove('listening');
            btn.innerHTML = '🎤';
            status.style.display = 'none';
        };

        recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript;

            // Tự động điền vào ô tìm kiếm
            const inputs = parentDoc.querySelectorAll('input[type="text"]');
            let targetInput = null;
            for (const inp of inputs) {
                if (inp.getAttribute('aria-label') === '' || inp.placeholder.includes('thắc mắc')) {
                    targetInput = inp;
                    break;
                }
            }
            if (targetInput) {
                const nativeSetter = Object.getOwnPropertyDescriptor(parentDoc.defaultView.HTMLInputElement.prototype, 'value').set;
                nativeSetter.call(targetInput, transcript);
                targetInput.dispatchEvent(new Event('input', { bubbles: true }));
                // Kích chuột vào nút tìm kiếm nếu muốn tự tìm luôn (chưa tự kích dể người dùng xem lại)
            }
        };

        recognition.onerror = (e) => {
            console.warn('Lỗi Mic:', e.error);
            isListening = false;
            btn.classList.remove('listening');
            btn.innerHTML = '🎤';
            status.style.display = 'none';
        };
    }
}
</script>
""", height=0)

# ================= XỬ LÝ TÌM KIẾM BẰNG STATE =================
if st.session_state.trigger_search:
    st.session_state.trigger_search = False  # Đặt lại trạng thái ngay
    st.session_state.current_answer = None
    st.session_state.current_audio_b64 = ""
    
    current_query = st.session_state.get('voice_query', '')
    
    # 1. KIỂM TRA TEXT VÀ LẤY VĂN BẢN TRẢ LỜI
    if not current_query and not uploaded_file:
        st.session_state.current_answer = f"Ơ kìa, bé {child_name} chưa hỏi gì cả! Bé hãy gõ chữ, úp ảnh hoặc bấm nút Micro nhé."
    else:
        with st.spinner("Tiến sĩ AI đang suy nghĩ (Lần đầu đánh thức AI có thể mất chút xíu thời gian ngoen)..."):
            try:
                # LAZY LOAD AI: Chỉ nạp model khi thực sự dùng lần đầu
                core = init_scientific_discovery_ai()
                
                if not core:
                     st.session_state.current_answer = f"Oái! Liên kết AI với hệ thống trung tâm KHTN đang bảo trì! Bé {child_name} đợi xíu nhé."
                else:
                    prompt_query = f"(Lưu ý cực quan trọng: Bạn là giáo viên mầm non thân thiện rạng rỡ. Hãy xưng hô là cô/thầy và gọi bé là '{child_name}'. Hãy trả lời CỰC KỲ ĐƠN GIẢN, sử dụng hình ảnh ngộ nghĩnh, tuyệt đối không dùng từ chuyên môn quá sâu.) Câu hỏi từ bé {child_name}: {current_query}"
                    ans = core.process_query(prompt_query, image=pil_image)
                    st.session_state.current_answer = ans
            except Exception as e:
                st.session_state.current_answer = f"Ối! Máy tính AI bị hắt xì hơi rồi (Lỗi: {e})"
                
    # 2. KHÔI PHỤC GIỌNG NỮ TỰ NHIÊN GTTS (Đưa ra ngoài lề để đọc mọi thứ)
    if st.session_state.current_answer:
        try:
            from gtts import gTTS
            import base64
            from io import BytesIO
            import re
            
            # Làm sạch text kỹ hơn để Google TTS không bị lỗi khi gặp ký tự lạ
            clean_ans = st.session_state.current_answer
            clean_ans = re.sub(r'[*#🎤🖼️]', '', clean_ans) # Xóa các icon không đọc được
            
            # gTTS lang='vi' mặc định là giọng nữ Tiếng Việt chuẩn của Google
            tts = gTTS(text=clean_ans, lang='vi', slow=False)
            fp = BytesIO()
            tts.write_to_fp(fp)
            fp.seek(0)
            b64_audio = base64.b64encode(fp.read()).decode("utf-8")
            
            # Lưu trực tiếp mã base64 vào state, không bọc thẻ <audio> nữa
            st.session_state.current_audio_b64 = b64_audio 
        except Exception as e:
            # Báo lỗi đỏ ra màn hình nếu gTTS bị hỏng/mất mạng
            st.error(f"⚠️ Lỗi hệ thống phát âm thanh: {e}. Vui lòng kiểm tra lại mạng hoặc thư viện gTTS!")
            st.session_state.current_audio_b64 = ""
                
# == LUÔN HIỂN THỊ ĐÁP ÁN NẾU CÓ TRONG STATE ==
# Điều này giúp cho đáp án không bị biến mất khi ấn vào các nút khác
if st.session_state.current_answer:
    answer = st.session_state.current_answer
    
    # HIỆU ỨNG BÓNG BAY KHI CÓ ĐÁP ÁN
    balloon_html = """
    <style>
        .balloon {
            position: fixed;
            bottom: -150px;
            width: 50px; height: 65px;
            border-radius: 50% 50% 40% 40%;
            box-shadow: inset -10px -10px 15px rgba(0,0,0,0.1);
            z-index: 9999;
            animation: flyUp 5s ease-in forwards;
        }
        .balloon::after {
            content: '';
            position: absolute;
            bottom: -10px; left: 50%;
            transform: translateX(-50%);
            width: 0; height: 0;
            border-left: 5px solid transparent;
            border-right: 5px solid transparent;
            border-bottom: 10px solid inherit;
        }
        .balloon::before {
            content: '';
            position: absolute;
            bottom: -40px; left: 50%;
            width: 2px; height: 40px;
            background: rgba(0,0,0,0.3);
        }
        @keyframes flyUp {
            0% { transform: translateY(0) rotate(0deg); opacity: 1; }
            100% { transform: translateY(-120vh) rotate(15deg); opacity: 0; }
        }
    </style>
    """
    colors_balloon = ["#FF5252", "#FFEB3B", "#4CAF50", "#2196F3", "#E040FB", "#FF9800", "#00BCD4"]
    for i in range(25):
        left_pos = random.randint(2, 98); delay_fly = random.uniform(0, 1.0); c_bg = random.choice(colors_balloon)
        balloon_html += f'<div class="balloon" style="left: {left_pos}%; background: {c_bg}; border-bottom-color: {c_bg}; animation-delay: {delay_fly}s;"></div>'
    
    st.markdown(balloon_html, unsafe_allow_html=True)


    # Lấy base64 từ session state
    audio_b64 = st.session_state.get('current_audio_b64', '')

    # Chuyển đổi Markdown sang HTML để hiển thị chính xác ảnh và định dạng bên trong <div>
    answer_html = markdown.markdown(answer, extensions=['extra', 'tables'])
    
    st.markdown(f"""
<div id="result-anchor" class="result-container" style="position: relative;">
    <h2 style="color: #E91E63; font-family: 'Arial', sans-serif; font-weight:bold; text-align:center; font-size:55px; margin-top:5px; margin-bottom:5px;">
        {child_name} biết không?
    </h2>
    <hr style="border: 2px dashed #FFCA28; margin-top: 10px;">
    <div class="result-body-text">{answer_html}</div>
    <div style="display: flex; justify-content: center; margin-top: 15px;">
        <button id="speak-answer-btn" data-audio="{audio_b64}" title="Đọc cho bé nghe bằng tiếng Việt" style="
            background: linear-gradient(135deg, #FFEB3B, #FF9800);
            border: 3px solid white;
            border-radius: 50%;
            width: 60px; height: 60px;
            font-size: 28px;
            cursor: pointer;
            box-shadow: 0 4px 10px rgba(255,152,0,0.4);
            transition: transform 0.1s;
            display: flex; align-items: center; justify-content: center;
        ">🔊</button>
    </div>
</div>
        """, unsafe_allow_html=True)

    # ÉP TRÌNH DUYỆT CUỘN XUỐNG VÀ THÊM TÍNH NĂNG NGHE NATIVE JAVASCRIPT
    components.html(
        f"""
        <script>
            const parentDoc = window.parent.document;
            
            // Cuộn đến đáp án, căn giữa màn hình
            var target = parentDoc.getElementById("result-anchor");
            if (target) {{
                target.scrollIntoView({{behavior: "smooth", block: "center"}});
            }}

            let attempts = 0;
            const attachVoice = setInterval(() => {{
                const speakBtn = parentDoc.getElementById("speak-answer-btn");
                
                if (speakBtn && !speakBtn.dataset.attached) {{
                    speakBtn.dataset.attached = "true";
                    clearInterval(attachVoice);

                    let au = null; // Biến lưu trữ đối tượng Audio
                    let last_b64 = null; // Lưu lại base64 đang chạy để so sánh

                    speakBtn.onclick = function() {{
                        const b64 = speakBtn.getAttribute("data-audio");
                        
                        if (!b64 || b64.trim() === "") {{
                            alert("⚠️ Lỗi: Chưa có dữ liệu âm thanh! Hãy thử load lại trang hoặc kiểm tra mạng nhé.");
                            return;
                        }}

                        // CẬP NHẬT AUDIO MỚI NẾU B64 BỊ THAY ĐỔI HOẶC CHƯA CÓ AUDIO
                        if (!au || last_b64 !== b64) {{
                            if (au) au.pause(); // Dừng loa đang chạy cũ
                            try {{
                                last_b64 = b64;
                                au = new Audio("data:audio/mp3;base64," + b64);
                                au.playbackRate = 1.2; 
                                au.onended = () => {{ speakBtn.innerHTML = "🔊"; }};
                                au.onerror = (e) => {{ 
                                    console.error("Lỗi phát Audio", e); 
                                    speakBtn.innerHTML = "🔊"; 
                                }};
                            }} catch(err) {{
                                console.error("Lỗi thiết lập âm thanh: " + err);
                                return;
                            }}
                        }}

                        // Toggle Play/Pause
                        if (!au.paused) {{
                            au.pause();
                            au.currentTime = 0; // Tua lại từ đầu
                            speakBtn.innerHTML = "🔊";
                        }} else {{
                            let playPromise = au.play();
                            if (playPromise !== undefined) {{
                                playPromise.then(_ => {{
                                    speakBtn.innerHTML = "⏹";
                                }}).catch(error => {{
                                    console.log("Lỗi autoplay:", error);
                                    // Bỏ qua alert cảnh báo autoplay ở đây để tự động không bị cản trở
                                }});
                            }}
                        }}
                    }};
                    
                    // Thêm hiệu ứng nhấn nút
                    speakBtn.onmousedown = () => speakBtn.style.transform = "scale(0.95)";
                    speakBtn.onmouseup = () => speakBtn.style.transform = "scale(1)";
                }}
                
                if (++attempts > 40) clearInterval(attachVoice); // Dừng lại sau ~4 giây nếu nút không xuất hiện
            }}, 100);
        </script>
        """,
        height=0
    )

st.markdown(f"<p style='text-align:center; color:#1B5E20; margin-top:30px; font-family:\"Arial\", sans-serif; font-weight:bold; font-size: 30px;'>🌟 Càng đặt câu hỏi, {child_name} càng trở nên thông thái! 🌟</p>", unsafe_allow_html=True)
