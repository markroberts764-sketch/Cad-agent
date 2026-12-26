import os
import re
import traceback
from datetime import datetime
import streamlit as st
import cadquery as cq
from google import genai

# --- CONFIGURATIE ---
OUTPUT_DIR = "gegenereerde_modellen"
os.makedirs(OUTPUT_DIR, exist_ok=True)

st.set_page_config(page_title="3D CAD Agent", page_icon="📦", layout="centered")
st.title("📦 3D CAD Agent")
st.caption("Beschrijf je model in exacte millimeters. Ik genereer direct een .STL en .STEP.")

# API Key ophalen uit Streamlit Secrets, omgevingsvariabele of zijbalk
api_key = ""
try:
    api_key = st.secrets.get("GEMINI_API_KEY", "")
except Exception:
    pass
if not api_key:
    api_key = os.environ.get("GEMINI_API_KEY", "")
if not api_key:
    api_key = st.sidebar.text_input("Gemini API Key", type="password")

SYSTEM_PROMPT = """
Je bent een expert 3D CAD-engineer gespecialiseerd in Python CadQuery voor FDM 3D-printen.
Schrijf ALLEEN geldige Python-code die `cadquery as cq` gebruikt.
Regels:
1. Alle maten zijn in millimeters.
2. Wijs het uiteindelijke 3D-object ALTIJD toe aan een variabele genaamd `result`.
3. Importeer geen vreemde modules, alleen `import cadquery as cq` en eventueel `import math`.
4. Roep GEEN `cq.exporters.export` of `show_object` aan; dat doet het hoofdsysteem.
5. Printbaarheid: platte bodem op Z=0, standaard wanddikte 2.0 mm (tenzij anders gevraagd), geen zwevende delen, en houd fillets/chamfers veilig klein zodat de kernel niet crasht.
6. Geef de code terug binnen een ```python ... ``` blok.
"""

def extract_code(text: str) -> str:
    match = re.search(r"```python(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else text.strip()

def run_cadquery(code: str, base_filename: str):
    namespace = {"cq": cq}
    exec(code, namespace)
    if "result" not in namespace:
        raise ValueError("De code heeft geen variabele `result` aangemaakt.")

    stl_path = os.path.join(OUTPUT_DIR, f"{base_filename}.stl")
    step_path = os.path.join(OUTPUT_DIR, f"{base_filename}.step")

    cq.exporters.export(namespace["result"], stl_path)
    cq.exporters.export(namespace["result"], step_path)
    return stl_path, step_path

# --- INTERFACE ---
prompt = st.text_area(
    "Wat wil je laten maken?",
    placeholder="Bijv: Een ladebakje van 140x80 mm buitenmaat, 45 mm hoog, wanddikte 2.4 mm, verdeeld in 2 gelijke vakken met afgeronde binnenhoeken van 3 mm.",
    height=120,
)

naam = st.text_input("Bestandsnaam (optioneel)", placeholder="ladebakje_batterijen")

if st.button("🚀 Genereer 3D-model", use_container_width=True):
    if not api_key:
        st.error("Vul eerst je Gemini API key in (links in het menu of bij Streamlit Secrets).")
        st.stop()
    if not prompt.strip():
        st.warning("Typ eerst wat je wilt maken.")
        st.stop()

    client = genai.Client(api_key=api_key)
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", naam.strip()) if naam.strip() else f"model_{datetime.now().strftime('%H%M%S')}"

    current_prompt = f"{SYSTEM_PROMPT}\n\nOpdracht van de gebruiker:\n{prompt}"
    max_attempts = 3
    success = False

    with st.status("Model wordt ontworpen...", expanded=True) as status:
        for attempt in range(1, max_attempts + 1):
            st.write(f"Poging {attempt}/{max_attempts}: CAD-code schrijven...")
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=current_prompt,
            )
            code = extract_code(response.text)

            try:
                st.write("3D-geometrie berekenen en exporteren...")
                stl_path, step_path = run_cadquery(code, safe_name)
                success = True
                status.update(label="Klaar! Model succesvol gegenereerd.", state="complete")
                break
            except Exception as e:
                err_msg = traceback.format_exc()
                st.write(f"⚠️ Fout opgetreden, agent past de code aan... ({e})")
                current_prompt = (
                    f"{SYSTEM_PROMPT}\n\nOriginele opdracht:\n{prompt}\n\n"
                    f"Jouw vorige code:\n```python\n{code}\n```\n\n"
                    f"Foutmelding bij uitvoeren:\n{err_msg}\n\n"
                    f"Los deze fout op en geef de volledige werkende Python-code terug."
                )

    if success:
        st.success(f"Klaar! Download je bestand hieronder:")
        col1, col2 = st.columns(2)
        with col1:
            with open(stl_path, "rb") as f:
                st.download_button("⬇️ Download .STL", f, file_name=f"{safe_name}.stl", use_container_width=True)
        with col2:
            with open(step_path, "rb") as f:
                st.download_button("⬇️ Download .STEP", f, file_name=f"{safe_name}.step", use_container_width=True)

        with st.expander("Bekijk gegenereerde CAD-code"):
            st.code(code, language="python")
    else:
        st.error("Het lukte na 3 pogingen niet om een foutloos model te bouwen. Probeer de beschrijving iets simpeler te maken.")
