import streamlit as st  # Mengimport library Streamlit untuk membangun web dashboard
import pandas as pd     # Mengimport library Pandas untuk memproses dan memanipulasi data tabel
import plotly.express as px  # Mengimport Plotly Express untuk membuat grafik interaktif
import os               # Mengimport library os untuk mengecek keberadaan file fisik seperti logo
from datetime import datetime # Mengimport datetime untuk pemrosesan tanggal filter
import math             # Mengimport math untuk pembulatan lot saham

# ==============================================================================
# --- 1. SET CONFIG & CUSTOM CSS (Harus Paling Atas Sebelum Widget Lain) ---
# ==============================================================================
st.set_page_config(page_title="FinTrackQ", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
    <style>
    .main .block-container { padding-top: 0.5rem; padding-bottom: 0rem; padding-left: 0.5rem; padding-right: 0.5rem; margin-left: 0px; }
    [data-testid="stMetric"] { background-color: #4e567d; padding: 5px 12px; border-radius: 8px; border: 1px solid #7a84b8; }
    [data-testid="stMetricLabel"] { font-size: 12px !important; margin-bottom: -5px; }
    [data-testid="stMetricValue"] { font-size: 20px !important; color: #00ffd5 !important; }
    div.element-container { margin-bottom: -0.8rem; }
    .stButton > button { width: 100%; border-radius: 8px; padding: 12px 16px; text-align: left; background-color: #2b304a; color: #ffffff; border: 1px solid #43496e; box-shadow: 0px 4px 0px #181b2a; transition: all 0.1s ease; }
    .stButton > button:hover { background-color: #353b5c; border-color: #555c8a; color: #00ffd5; }
    .stButton > button:active { box-shadow: 0px 1px 0px #181b2a; transform: translateY(3px); }
    </style>
    """, unsafe_allow_html=True)

# --- FUNGSI UTILITAS PEMBERSIHAN DATA ---
def clean_data(v):
    if pd.isna(v) or v == '': return 0.0
    s = str(v).replace('Rp', '').replace('%', '').replace(' ', '').strip()
    if '.' in s and ',' in s: s = s.replace('.', '').replace(',', '.')
    elif ',' in s: s = s.replace(',', '.')
    elif '.' in s:
        if len(s.split('.')[-1]) == 3: s = s.replace('.', '')
    try: return float(s)
    except: return 0.0

def format_full_rp(val):
    return f"Rp {val:,.0f}".replace(',', '.')

# --- FUNGSI MATEMATIKA SUPERTREND ---
def hitung_supertrend(df, period=10, multiplier=3):
    high_low = df['High'] - df['Low']
    high_close_kemarin = (df['High'] - df['Close'].shift(1)).abs()
    low_close_kemarin = (df['Low'] - df['Close'].shift(1)).abs()
     
    df_tr = pd.DataFrame({'hl': high_low, 'hc': high_close_kemarin, 'lc': low_close_kemarin})
    true_range = df_tr.max(axis=1)
    
    atr = true_range.ewm(alpha=1/period, adjust=False).mean()
    median_price = (df['High'] + df['Low']) / 2
    basic_upper = median_price + (multiplier * atr)
    basic_lower = median_price - (multiplier * atr)
    
    final_upper = [0.0] * len(df)
    final_lower = [0.0] * len(df)
    supertrend = [0.0] * len(df)
    trend = [1] * len(df)
    
    for i in range(len(df)):
        if i == 0:
            final_upper[i] = basic_upper.iloc[i]
            final_lower[i] = basic_lower.iloc[i]
            supertrend[i] = final_upper[i]
        else:
            if (basic_upper.iloc[i] < final_upper[i-1]) or (df['Close'].iloc[i-1] > final_upper[i-1]):
                final_upper[i] = basic_upper.iloc[i]
            else:
                final_upper[i] = final_upper[i-1]
                
            if (basic_lower.iloc[i] > final_lower[i-1]) or (df['Close'].iloc[i-1] < final_lower[i-1]):
                final_lower[i] = basic_lower.iloc[i]
            else:
                final_lower[i] = final_lower[i-1]
                
            if supertrend[i-1] == final_upper[i-1]:
                if df['Close'].iloc[i] > final_upper[i]:
                    supertrend[i] = final_lower[i]
                    trend[i] = 1
                else:
                    supertrend[i] = final_upper[i]
                    trend[i] = -1
            else:
                if df['Close'].iloc[i] < final_lower[i]:
                    supertrend[i] = final_upper[i]
                    trend[i] = -1
                else:
                    supertrend[i] = final_lower[i]
                    trend[i] = 1
                     
    return supertrend, trend

# ==============================================================================
# --- 2. FUNGSI PEREKAMAN DATA BURSA (OPTIMASI MEMORI CACHE RAM) ---
# ==============================================================================
@st.cache_data(ttl=120, show_spinner=True)
def Database_Saham():
    screener_sheet_id = "1dX4pHE9ZjsQH_IHGo54Wz-UKNWRwNsLQD4yoXU6JxUw"
    base_url = f"https://docs.google.com/spreadsheets/d/{screener_sheet_id}/gviz/tq?tqx=out:csv&sheet="
    
    df_close_master = pd.read_csv(base_url + "Close").dropna(how='all')
    df_high_master = pd.read_csv(base_url + "High").dropna(how='all')
    df_low_master = pd.read_csv(base_url + "Low").dropna(how='all')
    df_vol_master = pd.read_csv(base_url + "Volume").dropna(how='all')
    df_today_master = pd.read_csv(base_url + "Today").dropna(how='all')
    
    for df in [df_close_master, df_high_master, df_low_master, df_vol_master, df_today_master]:
        df.columns = df.columns.str.strip()
    
    kolom_ticker_index = df_today_master.columns[0]
    daftar_ticker = df_today_master[kolom_ticker_index].dropna().astype(str).str.strip().unique()
   
    df_today_master[kolom_ticker_index] = df_today_master[kolom_ticker_index].astype(str).str.strip()
    dict_today = df_today_master.set_index(kolom_ticker_index).to_dict(orient='index')
    
    data_mentah_saham = {}
    for ticker in daftar_ticker:
        if not ticker or ticker.lower() == 'nan':
            continue
        try:
            row_close = df_close_master[df_close_master.iloc[:, 0].astype(str).str.strip() == ticker]
            row_high = df_high_master[df_high_master.iloc[:, 0].astype(str).str.strip() == ticker]
            row_low = df_low_master[df_low_master.iloc[:, 0].astype(str).str.strip() == ticker]
            row_vol = df_vol_master[df_vol_master.iloc[:, 0].astype(str).str.strip() == ticker]
            
            if row_close.empty or row_high.empty or row_low.empty or row_vol.empty:
                continue
            
            v_close = row_close.iloc[0, 1:].values
            v_high = row_high.iloc[0, 1:].values
            v_low = row_low.iloc[0, 1:].values
            v_vol = row_vol.iloc[0, 1:].values
        
            df_hist = pd.DataFrame({'Close': v_close, 'High': v_high, 'Low': v_low, 'Volume': v_vol})
            df_hist = df_hist.map(clean_data).astype(float)
            df_hist = df_hist[(df_hist['Close'] > 0) & (df_hist['High'] > 0) & (df_hist['Low'] > 0)]
            
            if ticker in dict_today:
                t_data = dict_today[ticker]
                c_today = clean_data(t_data.get('Close today', t_data.get('Close Today', 0)))
                h_today = clean_data(t_data.get('High today', t_data.get('High Today', 0)))
                l_today = clean_data(t_data.get('Low today', t_data.get('Low Today', 0)))
                v_today = clean_data(t_data.get('Volume today', t_data.get('Volume Today', 0)))
                
                if c_today > 0 and h_today > 0 and l_today > 0:
                    df_today_row = pd.DataFrame([{'Close': c_today, 'High': h_today, 'Low': l_today, 'Volume': v_today}])
                    df_saham_final = pd.concat([df_hist, df_today_row], ignore_index=True)
                else:
                    df_saham_final = df_hist.reset_index(drop=True)
            else:
                df_saham_final = df_hist.reset_index(drop=True)
                
            df_saham_final['Hari'] = df_saham_final.index + 1
            data_mentah_saham[ticker] = df_saham_final
        except Exception:
            continue
            
    return data_mentah_saham

# Database ID Google Sheets Monitoring Portofolio
sheet_id = "1dq6pkbFbNPkgV4wtOBg15h4TM0xi-mKxDME2cPTTtq0"

# ==============================================================================
# --- 3. SIDEBAR NAVIGATION CONTROLLER ---
# ==============================================================================
with st.sidebar:
    logo_filename = "Logo.png"
    if os.path.exists(logo_filename):
        st.image(logo_filename, use_container_width=True)
    else:
        st.markdown("<h2 style='text-align: center; color: white; margin-bottom: 20px;'>FinTrackQ</h2>", unsafe_allow_html=True)

    st.markdown("<div style='margin-bottom: 20px;'></div>", unsafe_allow_html=True)
    st.sidebar.markdown(
        "<style>[data-testid='stSidebarUserContent'] { padding-top: 10px; } [data-testid='stSidebarUserContent'] img { max-width: 70% !important; display: block; margin-left: auto; margin-right: auto; border-radius: 6px; }</style>",
        unsafe_allow_html=True
    )

    if 'page' not in st.session_state:
        st.session_state.page = "💰 Dividend"
        
    if st.button("💰 Dividend", key="btn_div", use_container_width=True): st.session_state.page = "💰 Dividend"
    st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)
    if st.button("🏆 Gold", key="btn_gold", use_container_width=True): st.session_state.page = "🏆 Gold"
    st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)
    if st.button("📊 Asset", key="btn_asset", use_container_width=True): st.session_state.page = "📊 Asset"
    st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)
    if st.button("💸 Financial", key="btn_financial", use_container_width=True): st.session_state.page = "💸 Financial"
    st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)
    if st.button("🔍 Screener", key="btn_screener", use_container_width=True): st.session_state.page = "🔍 Screener"    
    st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)
    if st.button("📋 Plan & Sizing", key="btn_plan", use_container_width=True): st.session_state.page = "📋 Plan & Sizing"
    st.markdown("<div style='margin-bottom: 10px;'></div>", unsafe_allow_html=True)
    if st.button("⚖️ Average", key="btn_avg", use_container_width=True): st.session_state.page = "⚖️ Average"

# --- PERBAIKAN FUNGSI CLEAN DATA (Menyesuaikan Desimal Murni 0.12) ---
def clean_data(v):
    if pd.isna(v) or v == '': return 0.0
    s = str(v).strip()
    
    # Jika data dibaca sebagai string yang masih memiliki lambang %
    if '%' in s:
        s = s.replace('%', '').strip()
        if ',' in s: s = s.replace(',', '.')
        try: return float(s) / 100.0
        except: return 0.0
        
    s = s.replace('Rp', '').replace(' ', '').strip()
    
    # Penanganan jika format menggunakan koma sebagai desimal (ex: 0,12)
    if ',' in s and '.' not in s:
        s = s.replace(',', '.')
    elif '.' in s and ',' in s:
        s = s.replace('.', '').replace(',', '.')
    
    try: 
        return float(s)
    except: 
        return 0.0

# --- FUNGSI FORMAT NUMBER UTILITY ---
def format_number_titik(val):
    return f"{val:,.0f}".replace(',', '.')

def format_number_desimal(val):
    return f"{val:,.2f}".replace(',', '.')


# ==============================================================================
# --- MENU 1: DIVIDEND (PERBAIKAN KALKULASI DISPLAY METRIC YIELD) ---
# ==============================================================================
if st.session_state.page == "💰 Dividend":
    export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet=Dividend"
    try:
        df = pd.read_csv(export_url)
        cols = ['REALIZATION', 'BUDGET', 'DIV PREDICTION', 'DY PREDICTION', 'DY FROM AVERAGE', 'DY FROM PRICE NOW']
        for c in cols:
            if c in df.columns: df[c] = df[c].apply(clean_data)

        st.markdown("### Dividend Investment Monitoring")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Investment", format_full_rp(df['REALIZATION'].sum()))
        m2.metric("Budget", format_full_rp(df['BUDGET'].sum()))
        m3.metric("Dividend Prediction", format_full_rp(df['DIV PREDICTION'].sum()))
        
        # --- PERBAIKAN FORMULA PERSENTASE RATARATA ---
        # Mengambil rata-rata kolom DY yang valid (di atas 0) agar tidak terbagi oleh baris kosong
        df_dy_valid = df[df['DY PREDICTION'] > 0]
        
        if not df_dy_valid.empty:
            raw_dy = df_dy_valid['DY PREDICTION'].mean()
            # Jika angka dari sheet berupa desimal murni (seperti 0.12), kita kalikan 100
            # Jika angka dari sheet sudah berupa angka puluhan (seperti 12.0), gunakan langsung
            mean_dy = raw_dy * 100.0 if raw_dy < 1.0 else raw_dy
        else:
            mean_dy = 0.0
        
        m4.metric("DY Prediction", f"{mean_dy:.1f}%")
        
        # ... (Sisa kode visualisasi grafik ke bawah tetap sama) ...

        st.markdown("<br>", unsafe_allow_html=True)
        col_pie, col_bar = st.columns([1, 1.2])

        with col_pie:
            st.caption("**Alokasi Saham**")
            fig_pie = px.pie(df, values='REALIZATION', names='EMITTEN', hole=0.4, height=250)
            fig_pie.update_layout(margin=dict(t=10, b=10, l=0, r=0), legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.0, font=dict(size=10)))
            st.plotly_chart(fig_pie, use_container_width=True)

        with col_bar:
            st.caption("**Realization by Ticker**")
            df_sorted = df.sort_values('REALIZATION', ascending=True)
            fig_real = px.bar(df_sorted, x='REALIZATION', y='EMITTEN', orientation='h', text='REALIZATION', color='REALIZATION', color_continuous_scale='Blues', height=250)
            fig_real.update_traces(texttemplate='Rp %{text:,.0f}', textposition='inside', textfont_size=9)
            fig_real.update_layout(margin=dict(t=10, b=10, l=0, r=0), xaxis_visible=False, yaxis_title="", coloraxis_showscale=False)
            st.plotly_chart(fig_real, use_container_width=True)

        # ==============================================================================
        # --- PERBAIKAN GRAFIK: COMPARISON AVERAGE VS PRICE NOW & P/L (%) ---
        # ==============================================================================
        st.markdown("<br>", unsafe_allow_html=True)
        st.caption("**Price Comparison : Average vs Price Now**")
        
        # 1. Ambil data asli P/L (%) dari Google Sheet tanpa dibagi 100 oleh clean_data
        # Kita buat fungsi pembersih khusus persen agar nilainya tetap berupa angka murni (4.89 atau -0.28)
        def clean_persen_saja(v):
            if pd.isna(v) or v == '': return 0.0
            s = str(v).strip().replace('%', '')
            if ',' in s and '.' not in s: s = s.replace(',', '.')
            try: return float(s)
            except: return 0.0

        # Terapkan pembersihan data ke masing-masing kolom terkait
        if 'PRICE NOW' in df.columns:
            df['PRICE NOW'] = df['PRICE NOW'].apply(clean_data)
        if 'AVERAGE PRICE' in df.columns:
            df['AVERAGE PRICE'] = df['AVERAGE PRICE'].apply(clean_data)
        if 'P/L (%)' in df.columns:
            df['P/L_MURNI'] = df['P/L (%)'].apply(clean_persen_saja)
        else:
            df['P/L_MURNI'] = 0.0
        
        # 2. Membuat kolom label ticker yang menyandingkan Nama Emiten dengan Nilai Persen Aslinya
        # Format output yang dihasilkan: "BBRI (4.9%)" atau "TLKM (-0.3%)"
        df['EMITTEN_LABELED'] = df.apply(
            lambda row: f"{row['EMITTEN']} ({row['P/L_MURNI']:.1f}%)", axis=1
        )
        
        # 3. Mengubah struktur tabel (melt) khusus untuk kolom AVERAGE PRICE dan PRICE NOW
        df_melt_price = df.melt(
            id_vars='EMITTEN_LABELED', 
            value_vars=['AVERAGE PRICE', 'PRICE NOW'],
            var_name='Jenis Harga', 
            value_name='Nilai'
        )
        
        # 4. Membuat Grafik Batang Berkelompok menggunakan Plotly Express
        fig_price_comp = px.bar(
            df_melt_price, 
            x='EMITTEN_LABELED', 
            y='Nilai', 
            color='Jenis Harga', 
            barmode='group',
            text='Nilai',  # Mengunci kolom 'Nilai' untuk ditampilkan langsung sebagai teks di atas Bar
            height=320,
            color_discrete_map={"AVERAGE PRICE": "#37de2e", "PRICE NOW": "#cb3b53"} # Biru untuk Avg, Kuning untuk Now
        )
        
        # 5. Memoles tampilan teks angka di atas bar (Hanya Number dengan pemisah titik ribuan, TANPA Rp)
        fig_price_comp.update_traces(
            texttemplate='%{text:,.0f}', # Format Number murni dengan titik ribuan Indonesia
            textposition='outside',       # Posisi teks diletakkan di luar/di atas ujung bar
            textfont=dict(size=10, color='#ffffff') # Ukuran dan warna teks angka agar kontras
        )
        
        # 6. Mengatur layout margin, legend, dan menyembunyikan axis Y agar bersih
        fig_price_comp.update_layout(
            margin=dict(t=30, b=50, l=10, r=10), 
            xaxis_title="", 
            yaxis_visible=False, # Angka sudah tertera di atas bar, sehingga garis Y bisa disembunyikan
            legend=dict(orientation="h", yanchor="bottom", y=-0.35, xanchor="center", x=0.5, title_text="")
        )
        
        st.plotly_chart(fig_price_comp, use_container_width=True)
        # ==============================================================================
    except Exception as e:
        st.error(f"Error: {e}")

# --- MENU 2: GOLD ---
elif st.session_state.page == "🏆 Gold":
    export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet=Gold"
    try:
        df_gold = pd.read_csv(export_url)
        # Menambahkan 'Modal' dan 'Total Jual' ke dalam daftar kolom yang dibersihkan kodenya
        gold_cols = ['Jumlah', 'XAUUSD', 'Total Emas', 'Prakira Harga Emas', 'Profit', 'Close', 'Modal', 'Total Jual']
        for c in gold_cols:
            if c in df_gold.columns: 
                df_gold[c] = df_gold[c].apply(clean_data)

        st.markdown("### Gold Investment Monitoring")
        
        # --- PENGAMBILAN & PERHITUNGAN DATA ---
        # Baris terakhir/terbaru untuk Kurs USD IDR
        df_close_valid = df_gold[df_gold['Close'] > 0]
        val_close_akhir = df_close_valid['Close'].iloc[-1] if not df_close_valid.empty else 0.0
        
        # Nilai XAUUSD
        df_xau_valid = df_gold[df_gold['XAUUSD'] > 0]
        val_xau = df_xau_valid['XAUUSD'].iloc[0] if not df_xau_valid.empty else 0.0
        
        # Total Gold (Gram)
        total_emas = df_gold['Jumlah'].sum() if 'Jumlah' in df_gold.columns else 0.0
        
        # Harga Emas Saat Ini
        df_harga_valid = df_gold[df_gold['Prakira Harga Emas'] > 0]
        val_harga_emas = df_harga_valid['Prakira Harga Emas'].iloc[0] if not df_harga_valid.empty else 0.0
        
        # Prediksi Profit
        df_profit_valid = df_gold[df_gold['Profit'] > 0]
        val_profit_pred = df_profit_valid['Profit'].iloc[0] if not df_profit_valid.empty else 0.0
        
        # 1. Mengambil nilai Modal (diambil dari baris pertama/terbaru yang valid)
        df_modal_valid = df_gold[df_gold['Modal'] > 0]
        val_modal = df_modal_valid['Modal'].iloc[0] if not df_modal_valid.empty else 0.0
        
        # 2. Menghitung Rata-rata Harga (Modal / Total Emas)
        val_rata_harga = (val_modal / total_emas) if total_emas > 0 else 0.0
        
        # 3. Mengambil nilai Total Jual
        df_jual_valid = df_gold[df_gold['Total Jual'] > 0]
        val_total_jual = df_jual_valid['Total Jual'].iloc[0] if not df_jual_valid.empty else 0.0


        # --- TAMPILAN METRIK (DIBAGI 2 BARIS AGAR LEBIH EYE-CATCHY) ---
        
        # BARIS 1: Informasi Pasar & Fisik Emas
        st.markdown("<p style='font-size:14px; font-weight:bold; margin-bottom:-5px; color:#A0AEC0;'>MARKET & ASSET INFO</p>", unsafe_allow_html=True)
        m1_col1, m1_col2, m1_col3, m1_col4 = st.columns(4)
        m1_col1.metric("Kurs USD IDR", format_full_rp(val_close_akhir))
        m1_col2.metric("XAUUSD", f"$ {val_xau:,}")
        m1_col3.metric("Gold Price", format_full_rp(val_harga_emas))
        m1_col4.metric("Total Gold", f"{total_emas:,.2f} gram")       

        st.markdown("<hr style='margin: 15px 0; border-color: rgba(255,255,255,0.1);'>", unsafe_allow_html=True)
        
        # BARIS 2: Informasi Keuangan & Performa (Modal, Rata-rata, Jual, Profit)
        st.markdown("<p style='font-size:14px; font-weight:bold; margin-bottom:-5px; color:#A0AEC0;'>FINANCIAL & PERFORMANCE</p>", unsafe_allow_html=True)
        m2_col1, m2_col2, m2_col3, m2_col4 = st.columns(4)
        m2_col1.metric("Modal", format_full_rp(val_modal))
        m2_col2.metric("Rata-rata Harga", format_full_rp(val_rata_harga))
        m2_col3.metric("Total Jual", format_full_rp(val_total_jual))
        m2_col4.metric("Profit Prediction", format_full_rp(val_profit_pred))


        # --- GRAFIK (COLUMNS BARIS BAWAH) ---
        st.markdown("<br>", unsafe_allow_html=True)
        col_left, col_right = st.columns([1, 1])
        
        with col_left:
            st.caption("**Kurs USD-IDR**")
            if 'Date' in df_gold.columns and 'Close' in df_gold.columns:
                df_kurs_clean = df_gold.copy()
                df_kurs_clean['Date'] = df_kurs_clean['Date'].astype(str).str.strip()
                df_kurs_clean = df_kurs_clean[(df_kurs_clean['Date'] != '') & (df_kurs_clean['Date'] != 'nan') & (df_kurs_clean['Close'] > 0)]
                if not df_kurs_clean.empty:
                    fig_kurs = px.line(df_kurs_clean, x='Date', y='Close', height=250)
                    fig_kurs.update_traces(line_color='#4facfe', line_width=2, mode='lines+markers+text', text=df_kurs_clean['Close'].apply(lambda x: f"{x:,.0f}"), textposition='top center', textfont=dict(size=11, color='white'))
                    fig_kurs.update_yaxes(autorange=True, fixedrange=False)
                    fig_kurs.update_layout(margin=dict(t=25, b=10, l=0, r=0), xaxis_title="", yaxis_title="")
                    st.plotly_chart(fig_kurs, use_container_width=True)
                else: st.warning("Tidak ada data Kurs yang valid.")
            else: st.warning("Kolom tidak ditemukan.")

        with col_right:
            st.caption("**Gold Purchase**")
            if 'Tahun' in df_gold.columns and 'Jumlah' in df_gold.columns:
                df_purchase = df_gold.dropna(subset=['Tahun', 'Jumlah'])
                df_purchase = df_purchase[df_purchase['Jumlah'] > 0]
                if not df_purchase.empty:
                    fig_purchase = px.bar(df_purchase, x='Tahun', y='Jumlah', text='Jumlah', height=250, color_discrete_sequence=['#FFD700'])
                    fig_purchase.update_traces(texttemplate='%{text:.2f}g', textposition='outside', textfont_size=9)
                    fig_purchase.update_layout(margin=dict(t=20, b=10, l=0, r=0), xaxis_title="", yaxis_title="", xaxis_type='category')
                    st.plotly_chart(fig_purchase, use_container_width=True)
                else: st.warning("Tidak ada data pembelian emas.")
            else: st.warning("Kolom tidak ditemukan.")
            
    except Exception as e: 
        st.error(f"Error pada menu Gold: {e}")

# --- MENU 3: ASSET ---
elif st.session_state.page == "📊 Asset":
    export_url_asset = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet=Asset"
    try:
        df_asset = pd.read_csv(export_url_asset, usecols=range(7), header=0, names=['Tahun', 'Dana Darurat', 'Trading', 'Dividend', 'Emas', 'Tanah', 'Rumah'])
        st.markdown("### Asset Allocation Monitoring")
         
        list_tahun = list(range(2025, 2051))
        c_thn1, c_thn2 = st.columns(2)
        with c_thn1: start_year = st.selectbox("Dari Tahun", list_tahun, index=0, key="asset_start_yr")
        with c_thn2:
            default_end_idx = list_tahun.index(start_year) if start_year in list_tahun else 0
            end_year = st.selectbox("Sampai Tahun", list_tahun, index=default_end_idx, key="asset_end_yr")
        
        if start_year > end_year:
            st.error("⚠️ Batas 'Dari Tahun' tidak boleh lebih besar dari 'Sampai Tahun'.")
        else:
            df_asset['Tahun'] = df_asset['Tahun'].apply(clean_data).astype(int, errors='ignore')
            for col in ['Dana Darurat', 'Trading', 'Dividend', 'Emas', 'Tanah', 'Rumah']:
                df_asset[col] = df_asset[col].apply(clean_data)
             
            df_target_year = df_asset[df_asset['Tahun'] == end_year]
            if not df_target_year.empty:
                row = df_target_year.iloc[0]
                val_cash = row['Dana Darurat']
                val_saham = row['Trading'] + row['Dividend']
                val_emas = row['Emas']
                val_property = row['Tanah'] + row['Rumah']
                
                df_pie_bar = pd.DataFrame({'Kategori': ['Cash', 'Saham', 'Emas', 'Property'], 'Nilai Rp': [val_cash, val_saham, val_emas, val_property]})
                st.markdown("<br>", unsafe_allow_html=True)
                 
                col_ast_pie, col_ast_bar = st.columns([1, 1.2])
                
                with col_ast_pie:
                    st.caption(f"**Proporsi Alokasi Aset - Tahun {end_year} (%)**")
                    if df_pie_bar['Nilai Rp'].sum() > 0:
                        fig_ast_pie = px.pie(df_pie_bar, values='Nilai Rp', names='Kategori', color='Kategori', color_discrete_map={'Cash': '#2ecc71', 'Saham': '#3498db', 'Emas': '#f1c40f', 'Property': '#e67e22'}, hole=0.3, height=280)
                        fig_ast_pie.update_traces(textinfo='percent+label', textfont_size=11)
                        fig_ast_pie.update_layout(margin=dict(t=10, b=10, l=10, r=10), showlegend=False)
                        st.plotly_chart(fig_ast_pie, use_container_width=True)
                    else: st.info(f"Data nominal asset pada tahun {end_year} masih kosong.")
                        
                with col_ast_bar:
                    st.caption(f"**Nilai Nominal Alokasi Aset - Tahun {end_year} (Rupiah)**")
                    if df_pie_bar['Nilai Rp'].sum() > 0:
                        fig_ast_bar = px.bar(df_pie_bar, y='Kategori', x='Nilai Rp', color='Kategori', orientation='h', text='Nilai Rp', height=280, color_discrete_map={'Cash': '#2ecc71', 'Saham': '#3498db', 'Emas': '#f1c40f', 'Property': '#e67e22'})
                        fig_ast_bar.update_traces(texttemplate='Rp %{text:,.0f}', textposition='outside', textfont_size=10, cliponaxis=False)
                        max_val_ast = df_pie_bar['Nilai Rp'].max()
                        upper_limit_ast = max_val_ast * 1.35 if max_val_ast > 0 else 100000
                        fig_ast_bar.update_layout(margin=dict(t=10, b=10, l=10, r=50), xaxis=dict(visible=False, range=[0, upper_limit_ast]), yaxis_title="", showlegend=False)
                        st.plotly_chart(fig_ast_bar, use_container_width=True)
                    else: st.info(f"Tidak ada grafik batang untuk ditampilkan pada tahun {end_year}.")
            else: st.warning(f"Data untuk Tahun {end_year} tidak ditemukan di Google Sheets.")
                
            st.markdown("<br><br>", unsafe_allow_html=True)
            st.caption(f"**Tren Perbandingan Perkembangan Aset ({start_year} - {end_year})**")
            df_range = df_asset[(df_asset['Tahun'] >= start_year) & (df_asset['Tahun'] <= end_year)].copy()
            if not df_range.empty:
                df_range['Cash'] = df_range['Dana Darurat']
                df_range['Saham'] = df_range['Trading'] + df_range['Dividend']
                df_range['Emas'] = df_range['Emas']
                df_range['Property'] = df_range['Tanah'] + df_range['Rumah']
                df_range['Total Seluruh Aset'] = df_range['Cash'] + df_range['Saham'] + df_range['Emas'] + df_range['Property']
                
                df_trend = df_range.melt(id_vars=['Tahun'], value_vars=['Cash', 'Saham', 'Emas', 'Property'], var_name='Kategori Aset', value_name='Nominal Rp')
                fig_ast_trend = px.bar(df_trend, x='Tahun', y='Nominal Rp', color='Kategori Aset', barmode='group', text='Nominal Rp', height=350, color_discrete_map={'Cash': '#2ecc71', 'Saham': '#3498db', 'Emas': '#f1c40f', 'Property': '#e67e22'})
                fig_ast_trend.update_traces(texttemplate='Rp %{text:,.0f}', textposition='outside', textfont_size=9, cliponaxis=False)
                max_trend_val = df_trend['Nominal Rp'].max() if not df_trend.empty else 0
                upper_limit_trend = max_trend_val * 1.20 if max_trend_val > 0 else 100000
                fig_ast_trend.update_layout(margin=dict(t=30, b=20, l=10, r=10), xaxis=dict(type='category', title_text=""), yaxis=dict(visible=False, range=[0, upper_limit_trend]), legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5, title_text=""))
                st.plotly_chart(fig_ast_trend, use_container_width=True)
                
                st.markdown("<br><br>", unsafe_allow_html=True)
                st.caption(f"**Asset Growth ({start_year} - {end_year})**")
                fig_growth = px.bar(df_range, x='Tahun', y='Total Seluruh Aset', text='Total Seluruh Aset', height=320, color_discrete_sequence=['#1abc9c'])
                fig_growth.update_traces(texttemplate='Rp %{text:,.0f}', textposition='outside', textfont_size=10, cliponaxis=False)
                max_growth_val = df_range['Total Seluruh Aset'].max() if not df_range.empty else 0
                upper_limit_growth = max_growth_val * 1.18 if max_growth_val > 0 else 100000
                fig_growth.update_layout(margin=dict(t=30, b=10, l=10, r=10), xaxis=dict(type='category', title_text=""), yaxis=dict(visible=False, range=[0, upper_limit_growth]), showlegend=False)
                st.plotly_chart(fig_growth, use_container_width=True)
            else: st.info("Tidak ada riwayat data asset dalam rentang tahun terpilih untuk membuat grafik tren komparasi.")
    except Exception as e: st.error(f"Gagal memproses data lembar 'Asset': {e}")

#==============================
# --- MENU 4: FINANCIAL ---
#==============================

elif st.session_state.page == "💸 Financial":
    export_url_financial = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet=Pencatatan"
    try:
        df_fin = pd.read_csv(export_url_financial, usecols=range(4), header=0, names=['TANGGAL', 'NAMA', 'JENIS', 'BIAYA'])
        st.markdown("### Financial Tracking")
        df_fin = df_fin.dropna(subset=['TANGGAL'])
        df_fin['TANGGAL'] = pd.to_datetime(df_fin['TANGGAL'], errors='coerce')
        df_fin['BIAYA'] = df_fin['BIAYA'].apply(clean_data)
        df_fin['JENIS'] = df_fin['JENIS'].astype(str).str.strip().str.upper()
        df_fin = df_fin.dropna(subset=['TANGGAL'])
        
        if not df_fin.empty:
            min_date, max_date = df_fin['TANGGAL'].min().to_pydatetime(), df_fin['TANGGAL'].max().to_pydatetime()
        else:
            min_date, max_date = datetime.now(), datetime.now()

        c_date1, c_date2 = st.columns(2)
        with c_date1: start_date = st.date_input("Dari Tanggal", min_date, key="fin_start")
        with c_date2: end_date = st.date_input("Sampai Tanggal", max_date, key="fin_end")
            
        df_filtered = df_fin[(df_fin['TANGGAL'].dt.date >= start_date) & (df_fin['TANGGAL'].dt.date <= end_date)]
        st.markdown("<br>", unsafe_allow_html=True)
        
        total_pendapatan = df_filtered[df_filtered['JENIS'] == 'PENDAPATAN']['BIAYA'].sum()
        total_needs = df_filtered[df_filtered['JENIS'] == 'NEEDS']['BIAYA'].sum()
        total_wants = df_filtered[df_filtered['JENIS'] == 'WANTS']['BIAYA'].sum()
        total_savings = df_filtered[df_filtered['JENIS'] == 'SAVINGS']['BIAYA'].sum()
        
        # Hitung sisa pendapatan
        sisa_pendapatan = total_pendapatan - (total_needs + total_wants + total_savings)
        total_pengeluaran = total_needs + total_wants + total_savings
        
        # Membuat 2 kolom sejajar untuk metrik finansial
        col_metric1, col_metric2, col_metric3 = st.columns([1, 1, 2])
        
        with col_metric1: 
            st.metric(label="TOTAL PENDAPATAN", value=format_full_rp(total_pendapatan))
            
        with col_metric2: 
            # Menampilkan Sisa Pendapatan dengan format Rp utuh yang Anda miliki
            st.metric(label="TOTAL PENGELUARAN", value=format_full_rp(total_pengeluaran))

        with col_metric3: 
            # Menampilkan Sisa Pendapatan dengan format Rp utuh yang Anda miliki
            st.metric(label="SISA PENDAPATAN", value=format_full_rp(sisa_pendapatan))            
            
        st.markdown("<br>", unsafe_allow_html=True)
        # ==============================================================================
        st.markdown("<br>", unsafe_allow_html=True)
        col_fin_pie, col_fin_bar = st.columns([1, 1.2])
        
        with col_fin_pie:
            st.caption("**Alokasi Pengeluaran (%)**")
            pie_data = pd.DataFrame({'Kategori': ['NEEDS', 'WANTS', 'SAVINGS'], 'Nilai': [total_needs, total_wants, total_savings]})
            if pie_data['Nilai'].sum() > 0:
                fig_fin_pie = px.pie(pie_data, values='Nilai', names='Kategori', color='Kategori', color_discrete_map={'NEEDS': "#72f34e", 'WANTS': '#ff7675', 'SAVINGS': "#633bf2"}, hole=0.3, height=280)
                fig_fin_pie.update_traces(textinfo='percent+label', textfont_size=11)
                fig_fin_pie.update_layout(margin=dict(t=10, b=10, l=10, r=10), showlegend=False)
                st.plotly_chart(fig_fin_pie, use_container_width=True)
            else: st.info("Tidak ada data pengeluaran (NEEDS, WANTS, SAVINGS) dalam range tanggal ini.")
                 
        with col_fin_bar:
            st.caption("**Realisasi Pengeluaran vs Target Alokasi (Rupiah)**")
            porsi_needs, porsi_wants, porsi_savings = total_pendapatan * 0.5, total_pendapatan * 0.25, total_pendapatan * 0.25
            bar_data = pd.DataFrame({
                'Kategori': ['NEEDS', 'NEEDS', 'WANTS', 'WANTS', 'SAVINGS', 'SAVINGS'],
                'Tipe': ['Realisasi', 'Porsi Target', 'Realisasi', 'Porsi Target', 'Realisasi', 'Porsi Target'],
                'Nilai Rp': [total_needs, porsi_needs, total_wants, porsi_wants, total_savings, porsi_savings]
            })
            if total_pendapatan > 0 or bar_data['Nilai Rp'].sum() > 0:
                fig_fin_bar = px.bar(bar_data, y='Kategori', x='Nilai Rp', color='Tipe', barmode='group', orientation='h', text='Nilai Rp', height=280, color_discrete_map={'Realisasi': "#5af533", 'Porsi Target': "#ec5e45"})
                fig_fin_bar.update_traces(texttemplate='Rp %{text:,.0f}', textposition='outside', textfont_size=10, cliponaxis=False)
                max_val = bar_data['Nilai Rp'].max() if not bar_data.empty else 0
                upper_limit = max_val * 1.25 if max_val > 0 else 100000
                fig_fin_bar.update_layout(margin=dict(t=10, b=10, l=10, r=40), xaxis=dict(visible=False, range=[0, upper_limit]), yaxis_title="", legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5, title_text=""))
                st.plotly_chart(fig_fin_bar, use_container_width=True)
            else: st.info("Isi data PENDAPATAN terlebih dahulu untuk memunculkan komparasi grafik target porsi budget.")
    except Exception as e: st.error(f"Gagal memproses data lembar 'Pencatatan': {e}")

# --- MENU 5: SCREENER (PERBAIKAN TOTAL - DETEKSI NILAI "OK" & TANPA KOLOM LOGIKA) ---
elif st.session_state.page == "🔍 Screener":
    st.title("🔍 Screener Saham Matriks")
    st.caption("Data dihitung otomatis oleh Google Sheets secara berkala dan disinkronkan langsung ke website.")
    
    # Tombol Refresh Tampilan
    if st.button("🔄 Refresh Tampilan Website", use_container_width=False):
        st.cache_data.clear()
        st.rerun()
        
    st.markdown("---")
    
    # URL Ekspor CSV khusus untuk TAB "Hasil Screener" Anda
    sheet_id_screener = "1dX4pHE9ZjsQH_IHGo54Wz-UKNWRwNsLQD4yoXU6JxUw"
    url_hasil_screener = f"https://docs.google.com/spreadsheets/d/{sheet_id_screener}/gviz/tq?tqx=out:csv&sheet=Hasil+Screener"
    
    try:
        # Membaca data hasil kalkulasi Apps Script dari Google Sheet (Cache 5 menit)
        @st.cache_data(ttl=300, show_spinner="Menarik data matriks dari Google Sheets...")
        def ambil_data_matriks_sheet():
            df = pd.read_csv(url_hasil_screener)
            # Bersihkan nama kolom menjadi huruf besar dan tanpa spasi di ujung-ujungnya
            df.columns = df.columns.str.strip().str.upper()
            return df

        df_raw_screener = ambil_data_matriks_sheet()
        
        if df_raw_screener.empty:
            st.warning("Tab 'Hasil Screener' di Google Sheets kosong. Silakan jalankan script di Google Sheet Anda terlebih dahulu.")
        else:
            # 1. HILANGKAN KOLOM YANG TIDAK ADA ISINYA (UNNAMED)
            kolom_valid = [c for c in df_raw_screener.columns if not c.startswith('UNNAMED')]
            df_raw_screener = df_raw_screener[kolom_valid]
            
            # Identifikasi nama kolom Close (Biasanya di indeks ke-1 / kolom kedua)
            col_close = df_raw_screener.columns[1]
            
            # Paksa kolom Close menjadi tipe data angka (float)
            df_raw_screener[col_close] = pd.to_numeric(df_raw_screener[col_close], errors='coerce')
            
            # FILTER DASAR MASTER: Hanya ambil saham dengan harga DI ATAS 50
            df_final_screener = df_raw_screener[df_raw_screener[col_close] > 50].copy()
            
            # ----------------==================================================
            # PANEL FILTER INTERAKTIF (LANGSUNG MEMILTER SAAT DICENTANG)
            # ----------------==================================================
            st.subheader("🎯 Kriteria Penyaringan Saham")
            
            col1, col2 = st.columns(2)
            
            with col1:
                filter_ma = st.checkbox("📈 Hanya Saham di Atas MA 50", value=False, key="inst_ma")
                filter_breakout = st.checkbox("💥 Hanya Saham yang Breakout High 20", value=False, key="inst_brk")
                filter_vol = st.checkbox("📊 Hanya Saham dengan Vol > MA Vol 20", value=False, key="inst_vol")
            
            with col2:
                # Checklist Saringan Stochastic
                aktif_stoch = st.checkbox("🔮 Aktifkan Filter Stochastic", value=False, key="inst_stoch_act")
                filter_stoch = "Semua"
                if aktif_stoch:
                    filter_stoch = st.selectbox(
                        "Pilih Kondisi Stochastic:", 
                        ["Golden Cross Murni", "%K di atas %D"],
                        label_visibility="collapsed"
                    )
                    
                # Checklist Saringan Supertrend    
                aktif_supertrend = st.checkbox("🛡️ Aktifkan Filter Supertrend", value=False, key="inst_strend_act")
                filter_supertrend = "Semua"
                if aktif_supertrend:
                    filter_supertrend = st.selectbox(
                        "Pilih Kondisi Supertrend:",
                        ["Harga Menyilang Supertrend (Cross Over)", "Harga Berada di Atas Supertrend"],
                        label_visibility="collapsed"
                    )

            st.markdown("---")
            
            # ----------------==================================================
            # EKSEKUSI PENYARINGAN DATA (MENCARI NILAI "OK" SECARA EKSAK)
            # ----------------==================================================
            
            # 1. Filter Moving Average
            if filter_ma and 'DIATAS MA50?' in df_final_screener.columns:
                df_final_screener = df_final_screener[df_final_screener['DIATAS MA50?'].astype(str).str.strip().str.upper() == 'OK']
                
            # 2. Filter Breakout High 20
            if filter_breakout and 'BREAKOUT HIGH (20)?' in df_final_screener.columns:
                df_final_screener = df_final_screener[df_final_screener['BREAKOUT HIGH (20)?'].astype(str).str.strip().str.upper() == 'OK']
            
            # 3. Filter Volume
            if filter_vol and 'VOL>MA VOL 20?' in df_final_screener.columns:
                df_final_screener = df_final_screener[df_final_screener['VOL>MA VOL 20?'].astype(str).str.strip().str.upper() == 'OK']
                
            # 4. Filter Stochastic
            if aktif_stoch:
                if filter_stoch == "Golden Cross Murni" and 'STOCH GOLDEN CROSS?' in df_final_screener.columns:
                    df_final_screener = df_final_screener[df_final_screener['STOCH GOLDEN CROSS?'].astype(str).str.strip().str.upper() == 'OK']
                elif filter_stoch == "%K di atas %D" and 'STOCH %K DI ATAS %D?' in df_final_screener.columns:
                    df_final_screener = df_final_screener[df_final_screener['STOCH %K DI ATAS %D?'].astype(str).str.strip().str.upper() == 'OK']
                
            # 5. Filter Supertrend
            if aktif_supertrend:
                if filter_supertrend == "Harga Menyilang Supertrend (Cross Over)" and 'CROSS SUPERTREND?' in df_final_screener.columns:
                    df_final_screener = df_final_screener[df_final_screener['CROSS SUPERTREND?'].astype(str).str.strip().str.upper() == 'OK']
                elif filter_supertrend == "Harga Berada di Atas Supertrend" and 'DIATAS SUPERTREND' in df_final_screener.columns:
                    # Asumsi 'DIATAS SUPERTREND' tidak menggunakan tanda tanya sesuai daftar Anda sebelumnya
                    df_final_screener = df_final_screener[df_final_screener['DIATAS SUPERTREND'].astype(str).str.strip().str.upper() == 'OK']

            # Tampilkan total emiten yang lolos seleksi filter saat ini
            st.metric(label="TOTAL SAHAM LOLOS SCREENER", value=f"{len(df_final_screener)} Emiten")
            
            # ----------------==================================================
            # ELIMINASI DAN PEMBERSIHAN TOTAL KOLOM LOGIKA (DIJAMIN HILANG)
            # ----------------==================================================
            kolom_yang_wajib_dihapus = [
                'DIATAS MA50?', 
                'BREAKOUT HIGH (20)?', 
                'VOL>MA VOL 20?', 
                'STOCH GOLDEN CROSS?', 
                'STOCH %K DI ATAS %D?', 
                'CROSS SUPERTREND?', 
                'DIATAS SUPERTREND'
            ]
            
            # Saring kolom data: Hanya ambil kolom yang TIDAK ada di dalam daftar hitam di atas
            kolom_tampilan_bersih = [c for c in df_final_screener.columns if c not in kolom_yang_wajib_dihapus]
            df_tampilan_tabel = df_final_screener[kolom_tampilan_bersih]
            
            # Tampilkan tabel interaktif bersih murni ke layar website Anda
            st.dataframe(df_tampilan_tabel, use_container_width=True, hide_index=True)
            
    except Exception as e:
        st.error(f"Gagal memuat data dari lembar 'Hasil Screener': {e}")

# ==============================================================================
# --- MENU 6: PLAN & SIZING (PERBAIKAN RUMUS HARGA 2 SESUAI KOREKSI) ---
# ==============================================================================
elif st.session_state.page == "📋 Plan & Sizing":
    st.markdown("### 📋 Lot Sizing & Money Management Plan")
    st.markdown("Pengukur porsi resiko, lot sizing dan alokasi cicil beli.")
    st.markdown("<br>", unsafe_allow_html=True)
    
    col_input1, col_input2, col_input3 = st.columns(3)
    
    with col_input1:
        modal = st.number_input("Modal Utama (Rp)", min_value=0.0, value=10000000.0, step=500000.0, format="%.0f")
        buy_price = st.number_input("Harga Beli / Buy (Rp)", min_value=1, value=1000, step=1)
        last_buy = st.number_input("Harga Pembelian Terakhir / Last Buy (Rp)", min_value=1, value=900, step=1)
        
    with col_input2:
        persen_resiko = st.number_input("Persen Resiko (%)", min_value=0.0, max_value=100.0, value=1.0, step=0.1) / 100.0
        resiko_rp = modal * persen_resiko
        st.text_input("Resiko Kerugian Toleransi", value=format_number_titik(resiko_rp), disabled=True)
        
        selisih_harga = buy_price - last_buy if buy_price != last_buy else 1
        buy_lot_raw = resiko_rp / selisih_harga / 100.0
        buy_lot = max(0, int(buy_lot_raw)) 
        st.text_input("Kapasitas Belanja Saham (Lot)", value=f"{buy_lot}", disabled=True)
        
    with col_input3:
        harga_persen_resiko = buy_price * 100.0 * buy_lot * (1.0 + 0.0015)
        st.text_input("Estimasi Total Transaksi", value=format_number_titik(harga_persen_resiko), disabled=True)
        
        st.markdown("**Rasio Cicil Beli:**")
        rc1, rc2, rc3 = st.columns(3)
        with rc1: rasio_cicil_1 = st.number_input("Rasio 1", min_value=1, value=1, step=1)
        with rc2: rasio_cicil_2 = st.number_input("Rasio 2", min_value=1, value=2, step=1)
        with rc3: rasio_cicil_3 = st.number_input("Rasio 3", min_value=1, value=3, step=1)
        
    st.markdown("<hr>", unsafe_allow_html=True)
    st.markdown("#### 📊 Rencana Alokasi Pembelian")
    
    total_rasio = float(rasio_cicil_1 + rasio_cicil_2 + rasio_cicil_3)
    
    biaya_1 = (rasio_cicil_1 / total_rasio) * harga_persen_resiko
    biaya_2 = (rasio_cicil_2 / total_rasio) * harga_persen_resiko
    biaya_3 = (rasio_cicil_3 / total_rasio) * harga_persen_resiko
    total_biaya = biaya_1 + biaya_2 + biaya_3
    
    # --- IMPLEMENTASI RUMUS KOREKSI USER ---
    harga_1 = float(buy_price)
    harga_2 = (total_rasio / (rasio_cicil_1 + rasio_cicil_3)) * (
        ((rasio_cicil_1 / total_rasio) * buy_price) + ((rasio_cicil_3 / total_rasio) * last_buy)
    )
    harga_3 = float(last_buy)
    
    # ... [Sisa kode kalkulasi tabel di bagian atas tetap sama] ...
    
    lot_1 = int(biaya_1 / harga_1 / 100.0) if harga_1 > 0 else 0
    lot_2 = int(biaya_2 / harga_2 / 100.0) if harga_2 > 0 else 0
    lot_3 = int(biaya_3 / harga_3 / 100.0) if harga_3 > 0 else 0
    total_lot = lot_1 + lot_2 + lot_3
    
    data_plan = {
        "Pembelian": ["Pembelian 1", "Pembelian 2", "Pembelian 3", "Total"],
        "Biaya Alokasi": [format_number_titik(biaya_1), format_number_titik(biaya_2), format_number_titik(biaya_3), format_number_titik(total_biaya)],
        "Harga": [format_number_desimal(harga_1), format_number_desimal(harga_2), format_number_desimal(harga_3), "-"],
        "Lot Bersih": [f"{lot_1}", f"{lot_2}", f"{lot_3}", f"{total_lot}"]
    }
    
    st.dataframe(pd.DataFrame(data_plan), use_container_width=True, hide_index=True)
    
    # ==============================================================================
    # --- TAMBAHAN KETERANGAN: AVERAGE PRICE BERTAHAP (LOGIKA 100% SEPAKAT) ---
    # ==============================================================================
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("#### 🎯 Kalkulasi Average Harga Saham")
    
    # LANGKAH 1: Hitung Average Harga Pertama (Kombinasi Pembelian 1 + Pembelian 2)
    total_lot_tahap_1 = lot_1 + lot_2
    if total_lot_tahap_1 > 0:
        average_harga_1 = ((harga_1 * lot_1) + (harga_2 * lot_2)) / total_lot_tahap_1
    else:
        average_harga_1 = 0.0
        
    # LANGKAH 2: Hitung Average Harga Final Bertahap (Rata-rata dari [Average Harga 1] dan [Pembelian 3])
    if total_lot > 0:
        # Kita gunakan basis (average_harga_1 * total_lot_tahap_1) untuk melebur porsi harga tahap awal
        average_harga_final = ((average_harga_1 * total_lot_tahap_1) + (harga_3 * lot_3)) / total_lot
    else:
        average_harga_final = 0.0

    # Menampilkan hasil ke visual kotak dashboard agar terbagi jelas tahapan logikanya
    avg_col1, avg_col2 = st.columns(2)
    with avg_col1:
        st.info(f"**Average Pertama (Pembelian 1 & 2):** \n### {format_number_desimal(average_harga_1)}")
        st.caption(f"Total : {total_lot_tahap_1} Lot")
        
    with avg_col2:
        st.success(f"**Average Price Final :** \n### {format_number_desimal(average_harga_final)}")
        st.caption(f"Total : {total_lot} Lot")

# --- MENU 7: AVERAGE ---
elif st.session_state.page == "⚖️ Average":
    st.markdown("### Kebutuhan Average")
    
    # Membagi tampilan menjadi 2 bagian (Kiri untuk Average Down, Kanan bisa untuk menu/fitur lain ke depannya)
    col_left, col_right = st.columns([1.1, 0.9])
    
    with col_left:
        st.markdown("<div style='background-color: rgba(255, 215, 0, 0.05); padding: 15px; border-radius: 10px; border: 1px solid rgba(255, 215, 0, 0.2);'>", unsafe_allow_html=True)
        st.markdown("#### 📉 Average Down")
        
        # input data numerik (menggunakan value minimal 0 atau 0.0)
        # st.number_input menggunakan step=1 untuk Lot (integer) dan step=0.01/1.0 untuk harga
        lot = st.number_input("Lot Kepemilikan Saat Ini", min_value=0, step=1, value=0)
        avg_price = st.number_input("Average Price Saat Ini", min_value=0.0, step=1.0, value=0.0)
        
        # Perhitungan Cost Value awal
        # Rumus: Lot x Avg Price x 100 x 100.15% (1.0015)
        cost_value = lot * avg_price * 100 * 1.0015
        
        # Menampilkan Cost Value dalam format Rupiah (menggunakan fungsi format_full_rp bawaan Anda)
        st.markdown(f"**Cost Value:** <span style='color:#FFD700; font-size:16px; font-weight:bold;'>{format_full_rp(cost_value)}</span>", unsafe_allow_html=True)
        
        st.markdown("<hr style='margin: 15px 0; border-color: rgba(255,255,255,0.1);'>", unsafe_allow_html=True)
        
        # Input untuk rencana pembelian baru (Average Down)
        lot_beli = st.number_input("Lot Rencana Beli", min_value=0, step=1, value=0)
        market_price = st.number_input("Market Price (Harga Beli Baru)", min_value=0.0, step=1.0, value=0.0)
        
        # Perhitungan Cost Value Rencana Beli Baru
        cost_value_avg = lot_beli * market_price * 100 * 1.0015
        
        # Menampilkan Cost Value Avg dalam format Rupiah
        st.markdown(f"**Cost Value Avg:** <span style='color:#4facfe; font-size:16px; font-weight:bold;'>{format_full_rp(cost_value_avg)}</span>", unsafe_allow_html=True)
        
        st.markdown("<hr style='margin: 15px 0; border-color: rgba(255,255,255,0.1);'>", unsafe_allow_html=True)
        
        # Perhitungan New Average Price
        total_lot = lot + lot_beli
        if total_lot > 0:
            new_avg_price = ((lot * avg_price) + (lot_beli * market_price)) / total_lot
        else:
            new_avg_price = 0.0
            
        # Menampilkan Hasil Akhir New Avg Price dengan kontras yang mencolok (Eye-Catchy)
        st.markdown(
            f"<div style='background-color: #1E293B; padding: 12px; border-radius: 8px; border-left: 5px solid #10B981;'>"
            f"<span style='font-size: 14px; color: #A0AEC0; display: block;'>New Avg. Price</span>"
            f"<span style='font-size: 24px; font-weight: bold; color: #10B981;'>{new_avg_price:,.2f}</span>"
            f"</div>", 
            unsafe_allow_html=True
        )
        st.markdown("</div>", unsafe_allow_html=True)
