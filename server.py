"""
Small Flask server for the pronunciation-editor UI.
Serves chapter list (mp3 + text), pronunciation map CRUD, and static frontend.
"""
import json
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder="ui", static_url_path="")
CORS(app)

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config_ui.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "Blood_Audio"
DEFAULT_PRON_MAP_PATH = PROJECT_ROOT / "pronunciation_map.example.json"


def get_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, encoding="utf-8") as f:
            c = json.load(f)
        return c
    return {
        "output_dir": str(DEFAULT_OUTPUT_DIR),
        "pronunciation_map_path": str(DEFAULT_PRON_MAP_PATH),
    }


def get_output_dir():
    p = Path(get_config()["output_dir"])
    out_dir = p if p.is_absolute() else PROJECT_ROOT / p
    if out_dir.exists():
        return out_dir
    # Auto-detect: look for any *_Audio folder with .mp3 files
    for candidate in PROJECT_ROOT.iterdir():
        if candidate.is_dir() and candidate.name.endswith("_Audio"):
            if any(candidate.glob("*.mp3")):
                return candidate
    return out_dir


def get_pronunciation_map_path():
    p = Path(get_config().get("pronunciation_map_path", str(DEFAULT_PRON_MAP_PATH)))
    return p if p.is_absolute() else PROJECT_ROOT / p


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/chapters", methods=["GET"])
def api_chapters():
    out_dir = get_output_dir()
    if not out_dir.exists():
        return jsonify([])
    chapters = []
    for mp3 in sorted(out_dir.glob("*.mp3")):
        txt = mp3.with_suffix(".txt")
        if not txt.exists():
            continue
        text = txt.read_text(encoding="utf-8")
        timings_path = mp3.with_suffix(".timings.json")
        timings = None
        if timings_path.exists():
            try:
                with open(timings_path, encoding="utf-8") as f:
                    timings = json.load(f)
            except Exception:
                timings = None
        # title from filename: 07_Chapter_Title -> "07 - Chapter Title"
        name = mp3.stem
        if "_" in name:
            idx, rest = name.split("_", 1)
            title = f"{idx} - {rest.replace('_', ' ')}"
        else:
            title = name
        chapters.append({
            "id": mp3.stem,
            "title": title,
            "mp3_url": f"/api/audio/{mp3.name}",
            "text": text,
            "timings": timings,
        })
    return jsonify(chapters)


@app.route("/api/audio/<filename>", methods=["GET"])
def api_audio(filename):
    out_dir = get_output_dir()
    path = out_dir / filename
    if not path.is_file() or path.suffix.lower() != ".mp3":
        return jsonify({"error": "not found"}), 404
    return send_from_directory(out_dir, filename, mimetype="audio/mpeg")


@app.route("/api/niqqud", methods=["POST"])
def api_niqqud():
    """Run niqqud automation on text. Requires playwright."""
    print("[NIQUD] בקשת ניקוד התקבלה", flush=True)
    body = request.get_json(force=True, silent=True) or {}
    text = (body.get("text") or "").strip()
    wait_override = body.get("wait_sec")
    if not text:
        print("[NIQUD] שגיאה: לא הוזן טקסט", flush=True)
        return jsonify({"error": "לא הוזן טקסט"}), 400
    print(f"[NIQUD] טקסט: {text[:50]}{'...' if len(text) > 50 else ''}", flush=True)
    try:
        print("[NIQUD] טוען niqqud_automation...", flush=True)
        from niqqud_automation import run_automation
        print("[NIQUD] מריץ run_automation...", flush=True)
        raw = run_automation(text, wait_sec_override=int(wait_override) if isinstance(wait_override, (int, float)) else None)
        print(f"[NIQUD] תגובה גולמית: {raw[:200]}...", flush=True)
        result = json.loads(raw)
        if "error" in result:
            print(f"[NIQUD] שגיאה מהסקריפט: {result['error']}", flush=True)
            return jsonify(result), 500
        out_text = result.get("text", "")
        inp_has_n = any("\u05B0" <= c <= "\u05BD" or c == "\u05BF" for c in text[:200])
        out_has_n = any("\u05B0" <= c <= "\u05BD" or c == "\u05BF" for c in out_text[:200])
        same = out_text.strip() == text.strip()
        print(f"[NIQUD] הצלחה: in_niqqud={inp_has_n} out_niqqud={out_has_n} same_as_input={same} len={len(out_text)}", flush=True)
        return jsonify(result)
    except ImportError as e:
        print(f"[NIQUD] ImportError: {e}", flush=True)
        return jsonify({
            "error": "להפעלת ניקוד אוטומטי: pip install playwright && playwright install chromium"
        }), 503
    except Exception as e:
        print(f"[NIQUD] Exception: {type(e).__name__}: {e}", flush=True)
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/config", methods=["GET"])
def api_config():
    c = get_config()
    pron_path = get_pronunciation_map_path()
    out_dir = get_output_dir()
    niqqud = (c.get("niqqud_automation") or {}).get("preset") or (c.get("niqqud_automation") or {}).get("url")
    return jsonify({
        "output_dir": str(out_dir),
        "pronunciation_map_path": str(pron_path),
        "epub_path": c.get("epub_path"),
        "niqqud_automation": bool(niqqud),
    })


@app.route("/api/pronunciation-map", methods=["GET"])
def api_get_pronunciation_map():
    path = get_pronunciation_map_path()
    if not path.exists():
        return jsonify({"data": {}, "saved_to": str(path)})
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return jsonify({"data": data, "saved_to": str(path)})


@app.route("/api/pronunciation-map", methods=["POST"])
def api_post_pronunciation_map():
    path = get_pronunciation_map_path()
    if path.exists():
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    body = request.get_json(force=True, silent=True) or {}
    print(f"[PRON-MAP] POST received, entries={len(body)}", flush=True)
    if isinstance(body, dict) and "key" in body and "value" in body:
        key = str(body["key"]).strip()
        value = str(body["value"]).strip()
        if key:
            data[key] = value
    elif isinstance(body, dict):
        for k, v in body.items():
            if k in ("key", "value"):
                continue
            k = str(k).strip()
            if k:
                data[k] = str(v).strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[PRON-MAP] נשמר ל-{path} ({len(data)} ערכים)", flush=True)
    return jsonify({"data": data, "saved_to": str(path)})


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory(app.static_folder, path)


if __name__ == "__main__":
    # Port 5000 is used by AirPlay on macOS Monterey+; use 5001 instead
    app.run(host="127.0.0.1", port=5001, debug=True)
