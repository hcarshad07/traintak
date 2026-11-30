from datetime import datetime
import os
from flask import Flask, jsonify, render_template, request
from config import DEFAULT_WINDOW_HOURS, IST
from services.railcore import (
    RailCoreError,
    get_station_board,
    get_train_status,
    is_api_configured,
    search_stations,
)

app = Flask(__name__)

def current_ist():
    return datetime.now(IST).isoformat(timespec="seconds")

def json_error(err):
    return jsonify({
        "success": False,
        "error": err.to_dict(),
    }), err.status_code

@app.route("/")
def dashboard():
    station_param = request.args.get("station", "").strip().upper()
    return render_template(
        "dashboard.html",
        active_page="board",
        api_configured=is_api_configured(),
        initial_station=station_param,
        window_hours=DEFAULT_WINDOW_HOURS,
        ist_now=current_ist(),
    )

@app.route("/train")
@app.route("/train?<train_number>")
def train_details(train_number=None):
    run_date = request.args.get("date", "").strip()
    station_code = request.args.get("station", "").strip().upper()
    return render_template(
        "train_details.html",
        active_page="train",
        api_configured=is_api_configured(),
        train_number=(train_number or "").strip(),
        run_date=run_date,
        station_code=station_code,
        ist_now=current_ist(),
    )

@app.route("/api/stations/search")
def api_station_search():
    query = request.args.get("q", "")
    try:
        result = search_stations(query)
        return jsonify({
            "success": True,
            "data": result["data"],
            "meta": result["meta"],
        })
    except RailCoreError as err:
        return json_error(err)

@app.route("/api/stations/<station_code>/live")
def api_station_board(station_code):
    window_hours = request.args.get("window_hours", DEFAULT_WINDOW_HOURS)
    try:
        result = get_station_board(station_code, window_hours=window_hours)
        return jsonify({
            "success": True,
            "data": result["data"],
            "meta": result["meta"],
        })
    except RailCoreError as err:
        return json_error(err)

@app.route("/api/trains/<train_number>/live")
def api_train_status(train_number):
    run_date = request.args.get("date", "")
    try: 
        result = get_train_status(train_number, raw_date=run_date)
        return jsonify({
            "success": True,
            "data": result["data"],
            "meta": result["meta"],
        })
    except RailCoreError as err:
        return json_error(err)

if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=5000, debug=debug_mode)