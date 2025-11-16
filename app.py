
from flask import Flask, jsonify, render_template, request, send_from_directory
import requests
import pickle
import os
import subprocess
from datetime import datetime

app = Flask(__name__, static_folder='static', template_folder='templates')

WEATHER_API_KEY = "d5ece5648ce79a1f893f16b132495d53"
TOMTOM_API_KEY = "c0D43A1t4LKtOxm76y8pHWXIViiZyFvf"

model = None
MODEL_PATH = "weather_model.pkl"
if os.path.exists(MODEL_PATH):
    try:
        with open(MODEL_PATH, "rb") as f:
            model = pickle.load(f)
    except Exception as e:
        print("Could not load ML model:", repr(e))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/get_data')
def get_data():
    default_lat = 28.4029
    default_lon = 77.0524
    default_city = "Gurgaon Sohna Road"
    lat = request.args.get('lat', type=float)
    lon = request.args.get('lon', type=float)
    if lat is None or lon is None:
        lat, lon = default_lat, default_lon
    try:
        weather_url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={WEATHER_API_KEY}&units=metric"
        weather_data = requests.get(weather_url, timeout=8).json()
        aqi_url = f"https://api.openweathermap.org/data/2.5/air_pollution?lat={lat}&lon={lon}&appid={WEATHER_API_KEY}"
        aqi_data = requests.get(aqi_url, timeout=8).json()
        aqi_estimate = "--"
        aqi_desc = "Unavailable"
        if "list" in aqi_data and aqi_data["list"]:
            aqi_value = aqi_data["list"][0]["main"].get("aqi", 0)
            aqi_map = {
                1: ("Good 😊", 50),
                2: ("Fair 🙂", 100),
                3: ("Moderate 😐", 150),
                4: ("Poor 😷", 200),
                5: ("Very Poor 🤢", 300),
            }
            aqi_desc, aqi_estimate = aqi_map.get(aqi_value, ("Unknown", "--"))
        city = weather_data.get("name") or default_city
        temp = weather_data.get("main", {}).get("temp", "--")
        feels_like = weather_data.get("main", {}).get("feels_like", "--")
        humidity = weather_data.get("main", {}).get("humidity", "--")
        pressure = weather_data.get("main", {}).get("pressure", "--")
        wind_speed = weather_data.get("wind", {}).get("speed", "--")
        condition = weather_data.get("weather", [{}])[0].get("description", "--").title()
        predicted_temp = "--"
        try:
            if model and isinstance(temp, (int, float)):
                predicted_temp = model.predict([[float(temp)]])[0]
        except Exception as e:
            print("ML predict error:", repr(e))
            predicted_temp = "--"
        temp_trend = "--"
        try:
            if isinstance(temp, (int, float)) and isinstance(predicted_temp, (int, float)):
                diff = float(temp) - float(predicted_temp)
                if diff > 1:
                    temp_trend = "Next week will be warmer"
                elif diff < -1:
                    temp_trend = "Next week will be cooler"
                else:
                    temp_trend = "Next week will be almost same"
        except Exception:
            temp_trend = "--"
        traffic_status = "Moderate"
        try:
            tomtom_url = f"https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json?point={lat},{lon}&key={TOMTOM_API_KEY}"
            tomtom_data = requests.get(tomtom_url, timeout=6).json()
            if "flowSegmentData" in tomtom_data:
                current_speed = tomtom_data["flowSegmentData"].get("currentSpeed", 0)
                free_flow_speed = tomtom_data["flowSegmentData"].get("freeFlowSpeed", 1)
                if free_flow_speed:
                    congestion_level = (1 - current_speed / free_flow_speed) * 100
                    if congestion_level < 25:
                        traffic_status = "Light"
                    elif congestion_level < 75:
                        traffic_status = "Moderate"
                    else:
                        traffic_status = "Heavy"
        except Exception:
            traffic_status = "Moderate"
        return jsonify({
            "city": city,
            "temp": round(temp, 2) if isinstance(temp, (int, float)) else temp,
            "humidity": humidity,
            "pressure": pressure,
            "condition": condition,
            "wind_speed": wind_speed,
            "predicted_temp": round(predicted_temp, 2) if isinstance(predicted_temp, (int, float)) else predicted_temp,
            "aqi": aqi_estimate,
            "aqi_desc": aqi_desc,
            "traffic": traffic_status,
            "feels_like": feels_like,
            "temp_trend": temp_trend
        })
    except Exception as e:
        print("Error in get_data:", repr(e))
        return jsonify({
            "city": default_city, "temp": "--", "humidity": "--", "pressure": "--",
            "condition": "--", "predicted_temp": "--", "aqi": "--", "aqi_desc": "--",
            "traffic": "--", "feels_like": "--", "temp_trend": "--"
        })

@app.route('/saarthi', methods=['POST'])
def chat():
    try:
        user_input = request.json.get('message', '').strip()
        if not user_input:
            return jsonify({'reply': "Please type something!"})
        exe_name = 'saarthi'
        if os.name == 'nt':
            exe_name += '.exe'
        base = os.path.dirname(os.path.abspath(__file__))
        exe_path = os.path.join(base, exe_name)
        if not os.path.exists(exe_path):
            return jsonify({'reply': 'Chat service unavailable: Saarthi executable not found. Compile saarthi.cpp to create it.'})
        if os.name != 'nt':
            try:
                st = os.stat(exe_path)
                if not (st.st_mode & 0o111):
                    os.chmod(exe_path, st.st_mode | 0o755)
            except Exception as e:
                print("Could not set executable bit:", repr(e))
        try:
            process = subprocess.Popen([exe_path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=base)
            try:
                output, error = process.communicate(input=user_input + '\n', timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    output, error = process.communicate(timeout=2)
                except Exception:
                    output, error = "", "Process killed due to timeout"
            if error:
                print("Saarthi stderr:", error.strip())
            out_lines = [line.strip() for line in output.splitlines() if line.strip()]
            reply = out_lines[-1] if out_lines else "Hmm, I didn't quite get that."
            if reply.lower().startswith("saarthi:"):
                reply = reply.split(':', 1)[1].strip()
            return jsonify({'reply': reply})
        except Exception as e:
            print("Error running Saarthi:", repr(e))
            return jsonify({'reply': 'Chat service unavailable right now.'})
    except Exception as e:
        print("Chat Service General Error:", repr(e))
        return jsonify({'reply': 'Chat service unavailable right now.'})

@app.route('/manifest.json')
def manifest():
    return send_from_directory('static', 'manifest.json')

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port, debug=True)
