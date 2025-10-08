import os
from flask import Flask, render_template, request, jsonify
from simulator import run_simulation
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)

@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")

def _parse_headless(value, default=True):
    if value is None:
        return default
    v = str(value).strip().lower()
    return v in ("true", "1", "on", "yes", "y")

@app.route("/simular", methods=["POST"])
def simular():
    # Aceita tanto JSON quanto form-urlencoded
    if request.is_json:
        data = request.get_json(silent=True) or {}
        cpf = (data.get("cpf") or "").strip()
        headless = _parse_headless(data.get("headless"), default=True)
    else:
        cpf = (request.form.get("cpf") or "").strip()
        headless = _parse_headless(request.form.get("headless"), default=True)

    # Obs: Selenium Manager resolve o driver; CHROMEDRIVER_PATH é opcional
    chrome_driver_path = os.environ.get("CHROMEDRIVER_PATH")

    try:
        res = run_simulation(cpf, headless=headless, chrome_driver_path=chrome_driver_path)
    except Exception as e:
        # Se der erro inesperado, mande mensagem clara para o front
        return jsonify({"success": False, "message": f"Erro no backend: {type(e).__name__}: {e}"})

    # Normaliza de acordo com o retorno REAL do simulator.py
    if isinstance(res, dict):
        # Já vem no formato {"success": True/False, "message": "...", "saldo": ...}
        success = bool(res.get("success", False))
        msg = res.get("message") or res.get("mensagem") or ("OK" if success else "Falha desconhecida.")
        saldo = res.get("saldo", 0.0)
        # força float quando existir
        try:
            saldo = float(saldo) if saldo is not None else 0.0
        except:
            saldo = 0.0
        return jsonify({"success": success, "message": msg, "saldo": saldo})

    # Caso retorne algo não-dict (incomum), garante uma mensagem
    return jsonify({"success": False, "message": str(res) or "Erro desconhecido."})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
