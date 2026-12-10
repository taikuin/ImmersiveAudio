import asyncio
import sys
import threading
import webbrowser

# PyInstaller(.exe)実行時に同梱されたstaticフォルダのパスを正しく参照させる
if getattr(sys, "frozen", False):
    os.chdir(sys._MEIPASS)

import os
from dataclasses import asdict
from typing import List, Optional

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from dsp_engine import CueItem, ImmersiveDSPEngine, HAS_SOUNDDEVICE
from measurement_engine import AcousticMeasurementEngine

try:
    import sounddevice as sd
except Exception:
    sd = None

app = FastAPI(title="Small Theater Immersive Audio Controller")
dsp = ImmersiveDSPEngine(fs=48000, block_size=512)
meas = AcousticMeasurementEngine(fs=48000)

os.makedirs("static", exist_ok=True)
os.makedirs("samples", exist_ok=True)
os.makedirs("exports", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


class LiveObjectUpdate(BaseModel):
    active: bool
    x: float
    y: float
    width: float
    zone_mode: str
    gain_db: float
    source_type: str = "pink"


class EnvironmentUpdate(BaseModel):
    meas_temp_c: Optional[float] = None
    live_temp_c: Optional[float] = None
    calibration_bypass: Optional[bool] = None
    haas_strength: Optional[float] = None
    air_absorption: Optional[bool] = None
    master_gain_db: Optional[float] = None


class SpeakerUpdate(BaseModel):
    ch: int
    x: float
    y: float
    z: float
    delay_ms: float
    trim_db: float


class CueCreate(BaseModel):
    name: str
    file_path: str
    zone_mode: str = "stage_focus"
    start_x: float = 0.0
    start_y: float = 1.0
    end_x: float = 0.0
    end_y: float = 1.0
    width: float = 0.15
    gain_db: float = 0.0
    loop: bool = False


class MeasureChannelRequest(BaseModel):
    ch: int
    temp_c: float = 20.0
    mic_angle: str = "90"
    use_simulator: bool = True
    out_device: Optional[int] = None
    in_device: Optional[int] = None
    window_ms: float = 100.0
    ref_speaker_ch: int = 1


class ExportRequest(BaseModel):
    cue_id: str
    bake_calibration: bool = False


@app.on_event("startup")
def on_startup():
    dsp.start_audio_engine()


@app.on_event("shutdown")
def on_shutdown():
    dsp.stop_audio_engine()


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/api/devices")
def list_audio_devices():
    """Windowsオーディオデバイス一覧（GIGAPORT eX / QUAD-CAPTURE検出用）"""
    if not HAS_SOUNDDEVICE or sd is None:
        return {"devices": [], "hostapis": [], "simulator_only": True}
    try:
        devs = sd.query_devices()
        apis = sd.query_hostapis()
        out_list = []
        for idx, d in enumerate(devs):
            api_name = apis[d["hostapi"]]["name"] if d["hostapi"] < len(apis) else ""
            out_list.append({
                "id": idx,
                "name": d["name"],
                "hostapi": api_name,
                "max_in": d["max_input_channels"],
                "max_out": d["max_output_channels"],
                "default_sr": d["default_samplerate"],
            })
        return {"devices": out_list, "simulator_only": False}
    except Exception as e:
        return {"devices": [], "error": str(e), "simulator_only": True}


@app.post("/api/audio/select-output")
def select_output_device(device_id: Optional[int] = None):
    dsp.start_audio_engine(device_id=device_id)
    return {
        "hardware_active": dsp.hardware_active,
        "status_msg": dsp.audio_status_msg,
    }


@app.get("/api/state")
def get_state():
    return {
        "speakers": [asdict(s) for s in dsp.speakers],
        "cues": [asdict(c) for c in dsp.cues],
        "live_object": dsp.live_object,
        "meas_temp_c": dsp.meas_temp_c,
        "live_temp_c": dsp.live_temp_c,
        "calibration_bypass": dsp.calibration_bypass,
        "haas_strength": dsp.haas_strength,
        "air_absorption": dsp.air_absorption,
        "master_gain_db": dsp.master_gain_db,
        "hardware_active": dsp.hardware_active,
        "audio_status_msg": dsp.audio_status_msg,
        "cal_filename": meas.cal_filename,
    }


@app.post("/api/live-object")
def update_live_object(payload: LiveObjectUpdate):
    with dsp.lock:
        dsp.live_object.update(payload.model_dump())
    return {"status": "ok", "live_object": dsp.live_object}


@app.post("/api/environment")
def update_environment(payload: EnvironmentUpdate):
    with dsp.lock:
        if payload.meas_temp_c is not None:
            dsp.meas_temp_c = payload.meas_temp_c
        if payload.live_temp_c is not None:
            dsp.live_temp_c = payload.live_temp_c
        if payload.calibration_bypass is not None:
            dsp.calibration_bypass = payload.calibration_bypass
        if payload.haas_strength is not None:
            dsp.haas_strength = payload.haas_strength
        if payload.air_absorption is not None:
            dsp.air_absorption = payload.air_absorption
        if payload.master_gain_db is not None:
            dsp.master_gain_db = payload.master_gain_db
        dsp.rebuild_calibration_filters()
    return {"status": "ok"}


@app.post("/api/speakers/update")
def update_speaker(payload: SpeakerUpdate):
    with dsp.lock:
        if 0 <= payload.ch < 7:
            sp = dsp.speakers[payload.ch]
            sp.x = payload.x
            sp.y = payload.y
            sp.z = payload.z
            sp.delay_ms = payload.delay_ms
            sp.trim_db = payload.trim_db
            dsp.rebuild_calibration_filters()
    return {"status": "ok"}


@app.post("/api/cues/go/{cue_id}")
def cue_go(cue_id: str):
    return dsp.trigger_cue_go(cue_id)


@app.post("/api/cues/stop")
def cue_stop(cue_id: Optional[str] = None, immediate: bool = False):
    dsp.stop_cue(cue_id=cue_id, immediate=immediate)
    return {"status": "stopped"}


@app.post("/api/cues/toggle-disarm/{cue_id}")
def toggle_disarm(cue_id: str):
    for c in dsp.cues:
        if c.id == cue_id:
            c.disarmed = not c.disarmed
            return {"status": "ok", "disarmed": c.disarmed}
    raise HTTPException(status_code=404, detail="Cue not found")


@app.post("/api/cues/upload")
async def upload_cue_audio(
    file: UploadFile = File(...),
    name: str = "新規効果音",
    zone_mode: str = "stage_focus",
    start_x: float = 0.0,
    start_y: float = 1.0,
    end_x: float = 0.0,
    end_y: float = 1.0,
):
    save_path = os.path.join("samples", file.filename)
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)
    new_cue = CueItem(
        id=f"cue-{len(dsp.cues) + 1}",
        name=name,
        file_path=save_path,
        zone_mode=zone_mode,
        start_x=start_x,
        start_y=start_y,
        end_x=end_x,
        end_y=end_y,
    )
    dsp.cues.append(new_cue)
    return {"status": "created", "cue": asdict(new_cue)}


@app.post("/api/export/ableton")
def export_ableton(payload: ExportRequest):
    try:
        return dsp.export_ableton_stems(
            cue_id=payload.cue_id, bake_calibration=payload.bake_calibration
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/measure/upload-cal")
async def upload_calibration_file(file: UploadFile = File(...)):
    raw = await file.read()
    try:
        text = raw.decode("utf-8", errors="ignore")
    except Exception:
        text = ""
    return meas.load_calibration_text(file.filename, text)


@app.post("/api/measure/channel")
def run_measure_channel(req: MeasureChannelRequest):
    meas.temp_c = req.temp_c
    meas.mic_angle = req.mic_angle
    meas.use_simulator = req.use_simulator
    meas.ref_speaker_ch = req.ref_speaker_ch
    res = meas.measure_single_channel(
        ch=req.ch,
        speakers=dsp.speakers,
        out_device=req.out_device,
        in_device=req.in_device,
        window_ms=req.window_ms,
    )
    return asdict(res)


@app.post("/api/measure/apply-all")
def apply_all_calibration():
    """全チャンネル測定結果を計算し、本番DSPエンジンへ即時適用"""
    alignment = meas.compute_global_alignment()
    if alignment.get("status") != "ok":
        raise HTTPException(status_code=400, detail="測定データがまだありません")

    with dsp.lock:
        dsp.meas_temp_c = meas.temp_c
        dsp.live_temp_c = meas.temp_c
        for ch, res in meas.results.items():
            if 0 <= ch < 7:
                dsp.speakers[ch].delay_ms = res.suggested_delay_ms
                dsp.speakers[ch].trim_db = res.suggested_trim_db
                dsp.speakers[ch].peq_bands = res.suggested_peq
        dsp.calibration_bypass = False
        dsp.rebuild_calibration_filters()

    return {
        "status": "applied",
        "alignment": alignment,
        "speakers": [asdict(s) for s in dsp.speakers],
    }


@app.websocket("/ws/telemetry")
async def websocket_telemetry(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            active_list = [
                {
                    "id": v.cue.id,
                    "name": v.cue.name,
                    "x": round(v.current_x, 2),
                    "y": round(v.current_y, 2),
                    "progress": round(v.pos / max(1, v.total_samples), 3),
                }
                for v in dsp.active_voices
            ]
            await ws.send_json({
                "peaks_db": dsp.channel_peaks_db,
                "pan_gains": dsp.last_pan_gains,
                "pan_delays_ms": dsp.last_pan_delays_ms,
                "active_voices": active_list,
            })
            await asyncio.sleep(0.05)  # 20fpsテレメトリ
    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    # 1.2秒後にブラウザを自動で開く
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8000")).start()
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)