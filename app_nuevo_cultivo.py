import streamlit as st
import pandas as pd
import sqlite3
import math
import io
from datetime import datetime, date, timedelta

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(page_title="Control de Cultivo Predictivo", layout="wide")

DB_NAME = "cultivo.db"

# --- FUNCIONES DE BASE DE DATOS ---
def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS configuracion (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cepa TEXT,
                    num_macetas INTEGER,
                    tamanio_maceta REAL,
                    fecha_germ TEXT,
                    fecha_pistilos TEXT,
                    banco TEXT,
                    thc TEXT,
                    dias_floracion INTEGER,
                    sabor_aroma TEXT,
                    genotipo TEXT)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS riegos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    maceta TEXT,
                    fecha TEXT,
                    etapa TEXT,
                    vpd_ideal TEXT,
                    vol_recomendado TEXT,
                    agua_in REAL,
                    ph_in REAL,
                    ppm_in INTEGER,
                    hubo_drenaje INTEGER,
                    drenaje_l TEXT,
                    ph_out TEXT,
                    ppm_out TEXT,
                    lechosos INTEGER,
                    ambar INTEGER,
                    temperatura REAL,
                    humedad REAL,
                    vpd_calc REAL)''')
    conn.commit()
    conn.close()

def guardar_configuracion(cepa, num_macetas, tamanio_maceta, fecha_germ, fecha_pistilos, banco, thc, dias_floracion, sabor_aroma, genotipo):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM configuracion")
    c.execute('''INSERT INTO configuracion (cepa, num_macetas, tamanio_maceta, fecha_germ, fecha_pistilos, banco, thc, dias_floracion, sabor_aroma, genotipo)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', 
              (cepa, num_macetas, tamanio_maceta, str(fecha_germ), str(fecha_pistilos) if fecha_pistilos else None, banco, thc, dias_floracion, sabor_aroma, genotipo))
    conn.commit()
    conn.close()

def cargar_configuracion():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        c.execute("SELECT cepa, num_macetas, tamanio_maceta, fecha_germ, fecha_pistilos, banco, thc, dias_floracion, sabor_aroma, genotipo FROM configuracion ORDER BY id DESC LIMIT 1")
        row = c.fetchone()
    except sqlite3.OperationalError:
        row = None
    conn.close()
    
    if row:
        return {
            "cepa": row[0],
            "num_macetas": row[1],
            "tamanio_maceta": row[2],
            "fecha_germ": date.fromisoformat(row[3]),
            "fecha_pistilos": date.fromisoformat(row[4]) if row[4] and row[4] != 'None' else None,
            "banco": row[5] if row[5] else "",
            "thc": row[6] if row[6] else "",
            "dias_floracion": int(row[7]) if row[7] else 65,
            "sabor_aroma": row[8] if row[8] else "",
            "genotipo": row[9] if row[9] else ""
        }
    return None

def insertar_o_actualizar_riego(datos):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    
    c.execute("SELECT id FROM riegos WHERE maceta=? AND fecha=?", (datos["maceta"], str(datos["fecha"])))
    row = c.fetchone()
    
    if row:
        c.execute('''UPDATE riegos SET 
                     etapa=?, vpd_ideal=?, vol_recomendado=?, agua_in=?, ph_in=?, ppm_in=?, 
                     hubo_drenaje=?, drenaje_l=?, ph_out=?, ppm_out=?, lechosos=?, ambar=?
                     WHERE id=?''',
                  (datos["etapa"], datos["vpd_ideal"], datos["vol_recomendado"],
                   datos["agua_in"], datos["ph_in"], datos["ppm_in"], datos["hubo_drenaje"],
                   str(datos["drenaje_l"]), str(datos["ph_out"]), str(datos["ppm_out"]), 
                   datos["lechosos"], datos["ambar"], row[0]))
    else:
        c.execute('''INSERT INTO riegos (maceta, fecha, etapa, vpd_ideal, vol_recomendado, agua_in, ph_in, ppm_in, hubo_drenaje, drenaje_l, ph_out, ppm_out, lechosos, ambar)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                  (datos["maceta"], str(datos["fecha"]), datos["etapa"], datos["vpd_ideal"], datos["vol_recomendado"],
                   datos["agua_in"], datos["ph_in"], datos["ppm_in"], datos["hubo_drenaje"],
                   str(datos["drenaje_l"]), str(datos["ph_out"]), str(datos["ppm_out"]), datos["lechosos"], datos["ambar"]))
    
    conn.commit()
    conn.close()

def cargar_historial_maceta(nombre_maceta):
    conn = sqlite3.connect(DB_NAME)
    query = "SELECT fecha, etapa, vpd_ideal, vol_recomendado, agua_in, ph_in, ppm_in, drenaje_l, ph_out, ppm_out, lechosos, ambar FROM riegos WHERE maceta = ? ORDER BY fecha ASC"
    df = pd.read_sql_query(query, conn, params=(nombre_maceta,))
    conn.close()
    df.columns = ["Fecha", "Etapa", "VPD Ideal", "Vol. Recomendado", "Agua In (L)", "pH In", "PPM In", "Drenaje (L)", "pH Out", "PPM Out", "% Lechosos", "% Ámbar"]
    return df

init_db()

# --- ALGORITMOS AGRONÓMICOS Y NUTRICIONALES ---
def obtener_info_semana(fecha_evaluacion, f_germ, f_pistilos_calc):
    if fecha_evaluacion < f_pistilos_calc:
        sem = ((fecha_evaluacion - f_germ).days // 7) + 1
        return "Veg", sem
    else:
        sem = ((fecha_evaluacion - f_pistilos_calc).days // 7) + 1
        return "Flora", sem

def calcular_etapa(fecha_actual, f_germ, f_pistilos_calc):
    dias_germ = (fecha_actual - f_germ).days
    if fecha_actual < f_pistilos_calc:
        return "Plántula" if dias_germ <= 14 else "Vegetativo"
    else:
        dias_flora = (fecha_actual - f_pistilos_calc).days
        if dias_flora <= 14: return "Transición/Estiramiento"
        elif dias_flora <= 45: return "Floración Base"
        elif dias_flora <= 60: return "Maduración / Tricomas"
        else: return "Lavado de Raíces"

def obtener_volumen_base(dia):
    if dia <= 0: return 0.05
    elif dia <= 3: return 0.10
    elif dia <= 6: return 0.15
    elif dia <= 9: return 0.20
    elif dia <= 12: return 0.20
    elif dia <= 15: return 0.30
    elif dia <= 18: return 0.40
    elif dia <= 21: return 0.50
    elif dia <= 24: return 0.60
    elif dia <= 28: return 0.80
    elif dia <= 32: return 1.00
    elif dia <= 36: return 1.20
    elif dia <= 40: return 1.50
    elif dia <= 44: return 1.80
    elif dia <= 48: return 2.00
    elif dia <= 52: return 2.50
    elif dia <= 56: return 3.00
    elif dia <= 60: return 3.50
    elif dia <= 64: return 4.00
    else: return 5.00

def calcular_compensacion(df_registros, fecha_evaluacion, f_germ):
    if df_registros.empty: return 0.0
    fechas = pd.to_datetime(df_registros["Fecha"]).dt.date
    df_pasado = df_registros[fechas < fecha_evaluacion]
    if df_pasado.empty: return 0.0
    
    ultimo = df_pasado.iloc[-1]
    fecha_ultimo = pd.to_datetime(ultimo["Fecha"]).date()
    dia_ultimo = (fecha_ultimo - f_germ).days
    
    if dia_ultimo < 25: return 0.0
    
    try:
        agua_str = str(ultimo["Agua In (L)"]).replace(" L", "").replace(",", ".").strip()
        agua_in = float(agua_str) if agua_str not in ["-", "N/A", ""] else 0.0
        
        dren_str = str(ultimo["Drenaje (L)"]).replace(" L", "").replace(",", ".").strip()
        dren_out = float(dren_str) if dren_str not in ["-", "N/A", ""] else 0.0
        
        if agua_in > 0:
            drenaje_ideal = agua_in * 0.10
            if dren_out < drenaje_ideal:
                return round(drenaje_ideal - dren_out, 2)
    except Exception:
        pass
    return 0.0

def obtener_valores_ideales_tierra(etapa, l_maceta, dias_germ=0, compensacion=0.0):
    vol_base = obtener_volumen_base(dias_germ)
    vol_final = vol_base + compensacion
    
    if vol_final < 1.0:
        vol_txt = f"{vol_final:.2f} L ({int(vol_final * 1000)} ml)"
    else:
        vol_txt = f"{vol_final:.2f} L"

    nota_comp = f" ➕ (Se sumaron {int(compensacion*1000)}ml para forzar el drenaje faltante)" if compensacion > 0 else ""

    if dias_germ <= 21: 
        nota_rad = "Riego perimetral leve (10-15cm del tallo) para expandir raíces."
    elif dias_germ <= 24: 
        nota_rad = "Expansión radicular. Riega buscando los bordes." + nota_comp
    elif dias_germ <= 49: 
        nota_rad = "Raíces establecidas. Busca siempre un 10% de drenaje." + nota_comp
    elif dias_germ <= 64: 
        nota_rad = "Alta demanda hídrica. Pico de consumo radicular." + nota_comp
    else: 
        nota_rad = "Fase de máxima absorción y cargas hídricas pesadas." + nota_comp

    referencias = {
        "Plántula": {"temp_ideal": "24 - 26", "hr_ideal": "65 - 75", "ph_in": "6.0 - 6.2", "ppm_in": "150 - 250", "ph_out": "N/A", "ppm_out": "N/A", "vol_txt": vol_txt, "nota": "Riego localizado. Cero drenaje."},
        "Vegetativo": {"temp_ideal": "24 - 28", "hr_ideal": "55 - 65", "ph_in": "6.2 - 6.4", "ppm_in": "400 - 600", "ph_out": "6.2 - 6.6", "ppm_out": "± 15% del In", "vol_txt": vol_txt, "nota": nota_rad},
        "Transición/Estiramiento": {"temp_ideal": "23 - 26", "hr_ideal": "55 - 60", "ph_in": "6.2 - 6.5", "ppm_in": "600 - 800", "ph_out": "6.2 - 6.6", "ppm_out": "Similar al In", "vol_txt": vol_txt, "nota": "Evita picos de calor extremo durante el estiramiento." + nota_comp},
        "Floración Base": {"temp_ideal": "22 - 26", "hr_ideal": "45 - 55", "ph_in": "6.2 - 6.5", "ppm_in": "800 - 1000", "ph_out": "6.2 - 6.6", "ppm_out": "+10% a 15% del In", "vol_txt": vol_txt, "nota": "Baja la humedad para prevenir Botrytis en los cogollos." + nota_comp},
        "Maduración / Tricomas": {"temp_ideal": "20 - 24", "hr_ideal": "40 - 50", "ph_in": "6.2 - 6.5", "ppm_in": "500 - 700", "ph_out": "6.2 - 6.6", "ppm_out": "Estable", "vol_txt": vol_txt, "nota": "Temperaturas bajas y aire seco fuerzan más producción de resina." + nota_comp},
        "Lavado de Raíces": {"temp_ideal": "20 - 24", "hr_ideal": "40 - 50", "ph_in": "6.0 - 6.3", "ppm_in": "0 - 100", "ph_out": "6.0 - 6.4", "ppm_out": "Descenso Drástico", "vol_txt": vol_txt, "nota": "Lixiviación masiva con agua pura." + nota_comp}
    }
    return referencias.get(etapa)

def obtener_receta_nutrientes(etapa_str, semana_num, volumen_l):
    receta_base = {}
    if etapa_str == "Veg":
        if semana_num == 1 or semana_num == 2:
            receta_base = {"Cal-Mag": 0.5, "Raizer": 0.5}
        elif semana_num == 3:
            receta_base = {"Cal-Mag": 0.5, "Wonderland A": 0.75, "Wonderland B": 0.75, "Wonderland C": 0.5, "Algae Plus": 0.25}
        elif semana_num == 4:
            receta_base = {"Cal-Mag": 0.5, "Wonderland A": 0.75, "Wonderland B": 0.75, "Wonderland C": 0.5, "Algae Plus": 0.33}
        else: # Semana 5+ Veg
            receta_base = {"Cal-Mag": 0.5, "Wonderland A": 0.75, "Wonderland B": 0.75, "Wonderland C": 0.5, "Algae Plus": 0.3, "Six Shoot": 0.5}
    else: # Flora
        if semana_num == 1:
            receta_base = {"Cal-Mag": 0.5, "Wonderland A": 0.5, "Wonderland B": 1.0, "Wonderland C": 0.73, "Algae Plus": 0.73, "Sugar Algae": 0.5, "Delta 9": 0.73}
        elif semana_num == 2:
            receta_base = {"Cal-Mag": 0.5, "Wonderland A": 0.5, "Wonderland B": 1.0, "Wonderland C": 0.75, "Algae Plus": 0.75, "Sugar Algae": 0.5}
        elif semana_num == 3:
            receta_base = {"Cal-Mag": 0.5, "Wonderland B": 1.24, "Wonderland C": 1.0, "Sugar Algae": 0.5, "Delta 9": 0.72, "Wonder Candy": 0.5}
        elif semana_num == 4:
            receta_base = {"Cal-Mag": 0.5, "Wonderland B": 1.23, "Wonderland C": 1.0, "Sugar Algae": 0.5, "Bloom": 0.28, "Wonder Candy": 0.5}
        elif 5 <= semana_num <= 7:
            receta_base = {"Cal-Mag": 0.5, "Wonderland B": 1.25, "Wonderland C": 1.0, "Sugar Algae": 0.5, "Bloom": 0.35, "Wonder Candy": 0.5}
        elif 8 <= semana_num <= 9:
            receta_base = {"Cal-Mag": 0.5, "Wonderland C": 1.2, "Sugar Algae": 0.4, "Wonder Candy": 0.75}
        else: # Semana 10+ Lavado
            receta_base = {"Solo Agua (Lavado de Raíces)": 0}

    mezcla_final = {}
    for producto, ratio in receta_base.items():
        if ratio == 0:
            mezcla_final[producto] = "Solo Agua"
        else:
            ml_totales = ratio * volumen_l
            mezcla_final[producto] = f"{ml_totales:.2f} ml"
            
    return mezcla_final

def generar_dias_riego(max_dias=120):
    dias = set()
    dia = 0
    while dia <= max_dias:
        dias.add(dia)
        if dia <= 23: dia += 3
        elif dia <= 70: dia += 4
        else: dia += 7
    return dias

# --- FORMATOS Y ESTILOS ---
def aplicar_formato_unidades(val, col):
    if val == "-" or pd.isnull(val) or val == "N/A" or val == "": return "-"
    try:
        v = float(val)
        v_str = f"{int(v)}" if v.is_integer() else f"{v:.1f}".replace(".", ",")
        if "pH" in col: return f"{v_str} pH"
        elif "PPM" in col: return f"{v_str} PPM"
        elif "Agua" in col or "Drenaje" in col: return f"{v_str} L"
        elif "%" in col: return f"{v_str} %"
        return v_str
    except ValueError:
        return val

def colorear_estado(val, parametro):
    if val == "-" or pd.isnull(val) or val == "": return ''
    try:
        limpio = str(val).replace(" pH", "").replace(" %", "").replace(",", ".").strip()
        v = float(limpio)
        if parametro == "pH In":
            if 6.1 <= v <= 6.5: return 'background-color: rgba(0, 255, 0, 0.15); color: #00ff00;'
            else: return 'background-color: rgba(255, 0, 0, 0.15); color: #ff0000;'
        elif parametro == "% Lechosos":
            if v >= 90: return 'background-color: rgba(0, 255, 0, 0.3); font-weight: bold;'
    except: pass
    
    # Resaltar la columna PPM Ideal como un botón para indicar que tiene Tooltip interactivo
    if parametro == "PPM Ideal" and val != "-" and val != "N/A":
        return 'background-color: rgba(0, 150, 255, 0.2); font-weight: bold; cursor: help; border: 1px solid #0096FF;'
        
    return ''

def generar_calendario_maestro(f_germ, f_pistilos_real, df_registros, l_maceta, dias_flora_banco):
    f_pistilos_calc = f_pistilos_real if f_pistilos_real else f_germ + timedelta(days=35)
    fecha_corte = f_pistilos_calc + timedelta(days=dias_flora_banco)
    fecha_fin = max(fecha_corte, date.today() + timedelta(days=7))
    rango_fechas = pd.date_range(start=f_germ, end=fecha_fin).date
    
    df_cal = pd.DataFrame({"Fecha": rango_fechas})
    df_cal["Día #"] = (df_cal["Fecha"] - f_germ).apply(lambda x: x.days)
    dias_riego = generar_dias_riego((fecha_fin - f_germ).days)
    
    def obtener_semana(row):
        fecha = row["Fecha"]
        if fecha < f_pistilos_calc:
            sem = ((fecha - f_germ).days // 7) + 1
            return f"Sem {sem} (Veg)"
        else:
            sem = ((fecha - f_pistilos_calc).days // 7) + 1
            return f"Sem {sem} (Flora)"
            
    df_cal["Semana"] = df_cal.apply(obtener_semana, axis=1)
    df_cal["Compensacion"] = df_cal["Fecha"].apply(lambda f: calcular_compensacion(df_registros, f, f_germ))
    
    df_cal["Etapa Proyectada"] = df_cal.apply(lambda r: calcular_etapa(r["Fecha"], f_germ, f_pistilos_calc) if r["Día #"] in dias_riego else "-", axis=1)
    df_cal["Temp Ideal"] = df_cal.apply(lambda r: obtener_valores_ideales_tierra(calcular_etapa(r["Fecha"], f_germ, f_pistilos_calc), l_maceta, r["Día #"], r["Compensacion"])["temp_ideal"] + " °C" if r["Día #"] in dias_riego else "-", axis=1)
    df_cal["Humedad Ideal"] = df_cal.apply(lambda r: obtener_valores_ideales_tierra(calcular_etapa(r["Fecha"], f_germ, f_pistilos_calc), l_maceta, r["Día #"], r["Compensacion"])["hr_ideal"] + " %" if r["Día #"] in dias_riego else "-", axis=1)
    df_cal["Vol. Recomendado"] = df_cal.apply(lambda r: obtener_valores_ideales_tierra(calcular_etapa(r["Fecha"], f_germ, f_pistilos_calc), l_maceta, r["Día #"], r["Compensacion"])["vol_txt"] if r["Día #"] in dias_riego else "-", axis=1)
    df_cal["pH Ideal"] = df_cal.apply(lambda r: obtener_valores_ideales_tierra(calcular_etapa(r["Fecha"], f_germ, f_pistilos_calc), l_maceta, r["Día #"], r["Compensacion"])["ph_in"] if r["Día #"] in dias_riego else "-", axis=1)
    df_cal["PPM Ideal"] = df_cal.apply(lambda r: obtener_valores_ideales_tierra(calcular_etapa(r["Fecha"], f_germ, f_pistilos_calc), l_maceta, r["Día #"], r["Compensacion"])["ppm_in"] if r["Día #"] in dias_riego else "-", axis=1)
    
    # Generar cadena de texto para el Tooltip Flotante de Nutrientes
    def generar_tooltip_receta(row):
        dia = row["Día #"]
        if dia not in dias_riego: return ""
        etapa_str, sem_num = obtener_info_semana(row["Fecha"], f_germ, f_pistilos_calc)
        vol_base = obtener_volumen_base(dia) # La proyección futura usa el volumen base (sin compensación)
        receta = obtener_receta_nutrientes(etapa_str, sem_num, vol_base)
        
        if receta.get("Solo Agua (Lavado de Raíces)"): return "🚿 Solo Agua (Lavado de Raíces)"
        partes = [f"{k}: {v}" for k, v in receta.items()]
        return "🧪 Receta: " + " | ".join(partes)

    df_cal["Receta_str"] = df_cal.apply(generar_tooltip_receta, axis=1)
    
    if not df_registros.empty:
        df_registros["Fecha"] = pd.to_datetime(df_registros["Fecha"]).dt.date
        cols_guardar = [c for c in df_registros.columns if c not in ["Etapa", "VPD Ideal", "Vol. Recomendado"]]
        df_completo = pd.merge(df_cal, df_registros[cols_guardar], on="Fecha", how="left")
    else:
        columnas_extra = ["Agua In (L)", "pH In", "PPM In", "Drenaje (L)", "pH Out", "PPM Out", "% Lechosos", "% Ámbar"]
        for col in columnas_extra:
            df_cal[col] = "-"
        df_completo = df_cal
        
    cols_ordenadas = ["Fecha", "Día #", "Semana", "Etapa Proyectada", "Temp Ideal", "Humedad Ideal", "Vol. Recomendado", "pH Ideal", "PPM Ideal", 
                      "Agua In (L)", "pH In", "PPM In", "Drenaje (L)", "pH Out", "PPM Out", "% Lechosos", "% Ámbar", "Receta_str"]
    
    cols_finales = [c for c in cols_ordenadas if c in df_completo.columns]
    cols_numericas = ["Agua In (L)", "pH In", "PPM In", "Drenaje (L)", "pH Out", "PPM Out", "% Lechosos", "% Ámbar"]
    for col in cols_numericas:
        if col in df_completo.columns:
            df_completo[col] = df_completo[col].apply(lambda x: aplicar_formato_unidades(x, col))
            
    return df_completo[cols_finales].fillna("-")

# --- INTERFAZ PRINCIPAL ---
st.title("🌱 Tracker de Cultivo Predictivo (Calendario Maestro)")

config_actual = cargar_configuracion()

with st.expander("⚙️ Configuración y Ficha Técnica del Cultivo", expanded=(config_actual is None)):
    st.markdown("##### Datos del Fabricante / Semilla")
    c_f1, c_f2, c_f3 = st.columns(3)
    nombre_cepa = c_f1.text_input("Nombre de la Cepa", config_actual["cepa"] if config_actual else "Ej: Gelato Fruits Auto")
    banco = c_f2.text_input("Banco de Semillas", config_actual["banco"] if config_actual else "Ej: Delirium Seeds")
    genotipo = c_f3.text_input("Genotipo", config_actual["genotipo"] if config_actual else "Ej: Sativa 60%")
    
    c_f4, c_f5, c_f6 = st.columns(3)
    thc = c_f4.text_input("THC (%)", config_actual["thc"] if config_actual else "Ej: 23%")
    sabor_aroma = c_f5.text_input("Sabor y Aromas", config_actual["sabor_aroma"] if config_actual else "Ej: Dulce, frutal y cremoso")
    dias_flora_banco = c_f6.number_input("Días de Floración (Según banco)", min_value=30, max_value=150, value=config_actual["dias_floracion"] if config_actual else 65)
    
    st.markdown("---")
    st.markdown("##### Entorno y Fechas")
    col1, col2, col3 = st.columns(3)
    num_macetas = col1.number_input("Cantidad de Macetas", min_value=1, value=config_actual["num_macetas"] if config_actual else 1)
    tamanio_maceta = col2.number_input("Tamaño de Maceta (Litros)", min_value=0.5, value=config_actual["tamanio_maceta"] if config_actual else 18.0, step=0.5)
    fecha_germ = col3.date_input("Fecha de Germinación", config_actual["fecha_germ"] if config_actual else date.today())
    
    st.markdown("---")
    dias_desde_germ = (date.today() - fecha_germ).days
    default_pist = config_actual["fecha_pistilos"] if config_actual else None
    fecha_pistilos = None
    
    if dias_desde_germ >= 30 or default_pist is not None:
        ya_florecio = st.checkbox("🌺 La planta ya mostró sus primeros pistilos (Transición a Floración)", value=(default_pist is not None))
        if ya_florecio:
            fecha_pistilos = st.date_input("Fecha de Primeros Pistilos", value=default_pist if default_pist else date.today())
    else:
        st.info(f"🌱 La planta se encuentra en el **Día {dias_desde_germ}**. La opción para declarar la floración aparecerá a partir del Día 30.")
    
    if st.button("Actualizar y Guardar Configuración"):
        guardar_configuracion(nombre_cepa, num_macetas, tamanio_maceta, fecha_germ, fecha_pistilos, banco, thc, dias_flora_banco, sabor_aroma, genotipo)
        st.success("Configuración almacenada correctamente.")
        st.rerun()

if config_actual:
    dias_totales = (date.today() - config_actual['fecha_germ']).days
    fase_actual_pistilos = config_actual["fecha_pistilos"] if config_actual["fecha_pistilos"] else config_actual["fecha_germ"] + timedelta(days=35)
    
    if date.today() < fase_actual_pistilos:
        sem_actual = (dias_totales // 7) + 1
        texto_sem_actual = f"Semana {sem_actual} (Veg)"
    else:
        dias_flora = (date.today() - fase_actual_pistilos).days
        sem_actual = (dias_flora // 7) + 1
        texto_sem_actual = f"Semana {sem_actual} (Flora)"
        
    st.markdown(f"## 🌿 {config_actual['cepa']} | Día: **{dias_totales}** | Fase: **{texto_sem_actual}**")
    
    txt_banco = config_actual.get('banco', '')
    txt_gen = config_actual.get('genotipo', '')
    txt_thc = config_actual.get('thc', '')
    txt_sabor = config_actual.get('sabor_aroma', '')
    
    header_info = f"🏢 **Banco:** {txt_banco}" if txt_banco else ""
    header_info += f" | 🧬 **Genotipo:** {txt_gen}" if txt_gen else ""
    header_info += f" | 🔬 **THC:** {txt_thc}" if txt_thc else ""
    header_info += f" | ⏱️ **Corte Ideal:** {config_actual['dias_floracion']} días de flora"
    st.markdown(header_info)
    if txt_sabor: st.caption(f"🍭 **Perfil de Terpenos:** {txt_sabor}")
    
    nombres_macetas = [f"Maceta_{i}" for i in range(1, config_actual["num_macetas"] + 1)]
    tabs = st.tabs(nombres_macetas)
    
    for idx, tab in enumerate(tabs):
        maceta_id = nombres_macetas[idx]
        df_registros = cargar_historial_maceta(maceta_id)
        
        with tab:
            metrics_container = st.container()
            st.markdown("---")
            
            fecha_riego = st.date_input("📅 Fecha de la Lectura", date.today(), key=f"f_{idx}")
            
            if not df_registros.empty:
                df_registros_temp = df_registros.copy()
                df_registros_temp["Fecha"] = pd.to_datetime(df_registros_temp["Fecha"]).dt.date
                if not df_registros_temp[df_registros_temp["Fecha"] == fecha_riego].empty:
                    st.warning(f"⚠️ **Atención:** Ya tienes datos guardados para el {fecha_riego}. Si guardas ahora, la información se sobreescribirá.")
            
            dias_calculo = (fecha_riego - config_actual["fecha_germ"]).days
            f_pistilos_calc = config_actual["fecha_pistilos"] if config_actual["fecha_pistilos"] else config_actual["fecha_germ"] + timedelta(days=35)
            
            etapa_str, semana_num = obtener_info_semana(fecha_riego, config_actual["fecha_germ"], f_pistilos_calc)
            etapa_actual = calcular_etapa(fecha_riego, config_actual["fecha_germ"], f_pistilos_calc)
            
            compensacion_drenaje = calcular_compensacion(df_registros, fecha_riego, config_actual["fecha_germ"])
            ideales = obtener_valores_ideales_tierra(etapa_actual, config_actual["tamanio_maceta"], dias_calculo, compensacion_drenaje)
            vol_default = obtener_volumen_base(dias_calculo) + compensacion_drenaje
            
            with metrics_container:
                st.info("⚖️ **Regla de Oro (Peso de la Maceta):** Los volúmenes sugeridos asumen que la maceta se ha vuelto liviana. Si al levantarla aún se siente pesada, retrasa el riego 1 o 2 días.")
                st.info(f"🌡️ **Ajuste en Controladores (Inkbird):** Configura la Temperatura a **{ideales['temp_ideal']} °C** y la Humedad a **{ideales['hr_ideal']} %**.")
                st.warning(f"💡 **Guía de Cultivo:** {ideales['nota']}")
                
                if compensacion_drenaje > 0:
                    st.error(f"⚠️ **Ajuste Automático de Drenaje:** El riego anterior no alcanzó el 10% de escurrimiento necesario. Se han sumado **{int(compensacion_drenaje*1000)} ml** para forzar el lavado de sales.")
                
                st.markdown(f"#### 🎯 Parámetros Objetivos para Tierra (**{etapa_actual}**)")
                m_col1, m_col3, m_col4, m_col5, m_col6 = st.columns(5)
                m_col1.metric("Volumen Sugerido", ideales["vol_txt"])
                m_col3.metric("pH Entrada Ideal", ideales["ph_in"])
                m_col4.metric("PPM Entrada Ideal", ideales["ppm_in"])
                m_col5.metric("pH Drenaje Ref.", ideales["ph_out"])
                m_col6.metric("PPM Drenaje Ref.", ideales["ppm_out"])
                
                st.markdown("#### 🧪 Receta de Nutrientes (Mezcla Exacta)")
                receta_calculada = obtener_receta_nutrientes(etapa_str, semana_num, vol_default)
                
                if receta_calculada.get("Solo Agua (Lavado de Raíces)"):
                    st.success("🚿 **Fase Final:** Solo aplicar agua ajustada en pH para el lavado de raíces.")
                else:
                    st.info(f"Para preparar exactamente **{vol_default:.2f} Litros**, agrega a tu agua:")
                    receta_str = " | ".join([f"**{k}:** {v}" for k, v in receta_calculada.items()])
                    st.success(f"💧 **Fórmula a Inyectar:** {receta_str}")

            with st.form(f"form_{maceta_id}"):
                c_in1, c_in2, c_in3 = st.columns(3)
                
                vol_in = c_in1.number_input(f"Volumen de Agua In (L)", min_value=0.0, value=vol_default, step=0.05, format="%.2f", key=f"vin_{idx}")
                ph_in = c_in2.number_input(f"pH Entrada In (pH)", min_value=0.0, max_value=14.0, value=6.3, step=0.1, format="%.1f", key=f"phin_{idx}")
                ppm_in = c_in3.number_input(f"PPM Entrada In (PPM)", min_value=0, step=10, key=f"ppmin_{idx}")
                
                hubo_drenaje = st.checkbox("¿Registrar parámetros de Drenaje (Runoff)?", value=False, key=f"dren_{idx}")
                vol_out, ph_out, ppm_out = "-", "-", "-"
                if hubo_drenaje:
                    c_out1, c_out2, c_out3 = st.columns(3)
                    vol_out = c_out1.number_input("Volumen Drenado Out (L)", min_value=0.0, step=0.01, format="%.2f", key=f"vout_{idx}")
                    ph_out = c_out2.number_input(f"pH Drenaje Out (pH)", min_value=0.0, max_value=14.0, value=6.4, step=0.1, format="%.1f", key=f"phout_{idx}")
                    ppm_out = c_out3.number_input(f"PPM Drenaje Out (PPM)", min_value=0, step=10, key=f"ppmout_{idx}")
                
                if dias_calculo > 85:
                    st.write("🔬 **Evaluación de Maduración (Tricomas):**")
                    c_tri1, c_tri2 = st.columns(2)
                    tric_lech = c_tri1.number_input("Tricomas Lechosos (%)", min_value=0, max_value=100, value=0, step=5, key=f"lech_{idx}")
                    tric_amb = c_tri2.number_input("Tricomas Ámbar (%)", min_value=0, max_value=100, value=0, step=5, key=f"amb_{idx}")
                else:
                    tric_lech, tric_amb = 0, 0
                
                if st.form_submit_button("Guardar en Calendario"):
                    registro = {
                        "maceta": maceta_id, "fecha": fecha_riego, "etapa": etapa_actual, "vpd_ideal": "", 
                        "vol_recomendado": ideales["vol_txt"], "agua_in": vol_in, "ph_in": ph_in, "ppm_in": ppm_in,
                        "hubo_drenaje": 1 if hubo_drenaje else 0, "drenaje_l": vol_out, "ph_out": ph_out, "ppm_out": ppm_out,
                        "lechosos": tric_lech, "ambar": tric_amb
                    }
                    insertar_o_actualizar_riego(registro)
                    st.success("Datos registrados/actualizados exitosamente.")
                    st.rerun()

            st.markdown("---")
            st.markdown("### 📅 Calendario Completo del Ciclo")
            
            df_calendario = generar_calendario_maestro(config_actual["fecha_germ"], config_actual["fecha_pistilos"], df_registros, config_actual["tamanio_maceta"], config_actual["dias_floracion"])
            
            # --- CONSTRUCCIÓN DE TOOLTIPS VISUALES PARA LA TABLA ---
            tooltips_df = pd.DataFrame("", index=df_calendario.index, columns=df_calendario.columns)
            tooltips_df["PPM Ideal"] = df_calendario["Receta_str"]
            
            df_display = df_calendario.drop(columns=["Receta_str"])
            tooltips_df = tooltips_df.drop(columns=["Receta_str"])
            
            def resaltar_fila_actual(row):
                if row["Fecha"] == date.today():
                    return ['background-color: rgba(255, 215, 0, 0.25); font-weight: bold; border-top: 2px solid #FFD700; border-bottom: 2px solid #FFD700; color: #FFD700;'] * len(row)
                return [''] * len(row)

            df_styled = df_display.style.apply(resaltar_fila_actual, axis=1) \
                                        .map(lambda x: colorear_estado(x, "pH In"), subset=["pH In"]) \
                                        .map(lambda x: colorear_estado(x, "% Lechosos"), subset=["% Lechosos"]) \
                                        .map(lambda x: colorear_estado(x, "PPM Ideal"), subset=["PPM Ideal"]) \
                                        .set_tooltips(tooltips_df)
            
            st.dataframe(df_styled, use_container_width=True, height=600)
            
            st.caption("ℹ️ *Las celdas de 'PPM Ideal' iluminadas en azul indican días de fertilización. Pasa el cursor sobre ellas para ver la receta en mililitros.*")
            
            st.markdown("#### 📥 Exportar Datos")
            buffer = io.BytesIO()
            with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
                df_display.to_excel(writer, index=False, sheet_name=f'Historial_{maceta_id}')
            
            st.download_button(
                label=f"Descargar Calendario de {maceta_id} a Excel (.xlsx)",
                data=buffer.getvalue(),
                file_name=f"Calendario_{config_actual['cepa']}_{maceta_id}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
else:
    st.info("Por favor, ingresa los parámetros iniciales en la Configuración arriba y presiona 'Actualizar y Guardar' para iniciar el entorno.")