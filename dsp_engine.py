import math
import os
import threading
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf
from scipy import signal

try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except Exception:
    HAS_SOUNDDEVICE = False


SPEAKER_NAMES = [
    "Ch1: Stage L (舞台奥・下手)",
    "Ch2: Stage C (舞台奥・中央)",
    "Ch3: Stage R (舞台奥・上手)",
    "Ch4: Front L (客席前方・下手)",
    "Ch5: Front R (客席前方・上手)",
    "Ch6: Surround L (客席後方・下手)",
    "Ch7: Surround R (客席後方・上手)",
]


def speed_of_sound(temp_c: float) -> float:
    """気温 T(℃) から音速 c(m/s) を算出"""
    return 331.3 * math.sqrt(max(0.1, 1.0 + temp_c / 273.15))


def design_peq_biquad(freq: float, gain_db: float, q: float, fs: float) -> np.ndarray:
    """最小位相ピーキングEQのBiquad係数 (sos形式: [b0, b1, b2, 1, a1, a2]) を生成"""
    if abs(gain_db) < 0.05 or freq <= 10.0 or freq >= fs * 0.48:
        return np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]], dtype=np.float64)
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * freq / fs
    alpha = math.sin(w0) / (2.0 * max(0.1, q))
    cos_w0 = math.cos(w0)

    b0 = 1.0 + alpha * A
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / A

    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


@dataclass
class SpeakerConfig:
    ch: int
    name: str
    x: float
    y: float
    z: float
    delay_ms: float = 0.0
    trim_db: float = 0.0
    peq_bands: List[Dict[str, float]] = field(default_factory=list)


@dataclass
class CueItem:
    id: str
    name: str
    file_path: str
    zone_mode: str = "stage_focus"  # "stage_focus" | "full_360"
    start_x: float = 0.0
    start_y: float = 1.0
    end_x: float = 0.0
    end_y: float = 1.0
    width: float = 0.15
    gain_db: float = 0.0
    fade_in_sec: float = 0.2
    fade_out_sec: float = 0.5
    loop: bool = False
    disarmed: bool = False


class ActiveVoice:
    def __init__(self, cue: CueItem, audio_mono: np.ndarray, fs: int):
        self.cue = cue
        self.audio = audio_mono.astype(np.float32)
        self.fs = fs
        self.pos = 0
        self.total_samples = len(self.audio)
        self.stopping = False
        self.stop_fade_pos = 0
        self.stop_fade_samples = max(1, int(cue.fade_out_sec * fs))
        self.current_x = cue.start_x
        self.current_y = cue.start_y
        # 空気吸収用1次LPF状態 (7ch分)
        self.lpf_state = np.zeros(7, dtype=np.float32)
        # ハース効果用ディレイライン (7ch分, 最大50ms)
        max_delay = int(0.05 * fs) + 16
        self.haas_buf = np.zeros((7, max_delay), dtype=np.float32)
        self.haas_ptr = 0


class ImmersiveDSPEngine:
    def __init__(self, fs: int = 48000, block_size: int = 512):
        self.fs = fs
        self.block_size = block_size
        self.lock = threading.Lock()

        # 劇場座標系: 舞台奥中央=(0, 0), X=[-4.5, +4.5]m, Y=[0, 12]m(客席後方)
        self.speakers: List[SpeakerConfig] = [
            SpeakerConfig(0, SPEAKER_NAMES[0], -3.0, 0.5, 1.5),
            SpeakerConfig(1, SPEAKER_NAMES[1], 0.0, 0.2, 1.5),
            SpeakerConfig(2, SPEAKER_NAMES[2], 3.0, 0.5, 1.5),
            SpeakerConfig(3, SPEAKER_NAMES[3], -4.2, 3.5, 2.5),
            SpeakerConfig(4, SPEAKER_NAMES[4], 4.2, 3.5, 2.5),
            SpeakerConfig(5, SPEAKER_NAMES[5], -4.2, 9.5, 2.5),
            SpeakerConfig(6, SPEAKER_NAMES[6], 4.2, 9.5, 2.5),
        ]

        # 温度補正・補正バイパス設定
        self.meas_temp_c: float = 20.0
        self.live_temp_c: float = 20.0
        self.calibration_bypass: bool = False
        self.haas_strength: float = 0.65      # 0.0〜1.0 (ハース効果ディレイ強度)
        self.air_absorption: bool = True      # 距離連動高域減衰
        self.master_gain_db: float = 0.0

        # キャリブレーション用DSP状態 (7ch分)
        self.cal_sos: List[Optional[np.ndarray]] = [None] * 7
        self.cal_zi: List[Optional[np.ndarray]] = [None] * 7
        max_cal_delay = int(0.15 * fs) + 32
        self.cal_delay_buf = np.zeros((7, max_cal_delay), dtype=np.float32)
        self.cal_delay_ptr = 0
        self.cal_delay_samples = np.zeros(7, dtype=np.int32)
        self.cal_trim_linear = np.ones(7, dtype=np.float32)

        # ライブ試聴オブジェクト（キャンバス上でドラッグする音源）
        self.live_object = {
            "active": False,
            "x": 0.0,
            "y": 1.2,
            "width": 0.15,
            "zone_mode": "stage_focus",
            "gain_db": -6.0,
            "source_type": "pink",  # "pink" | "tone" | "pulse"
        }
        self._pink_b = np.zeros(7, dtype=np.float32)
        self._tone_phase = 0.0
        self._live_lpf_state = np.zeros(7, dtype=np.float32)
        self._live_haas_buf = np.zeros((7, int(0.05 * fs) + 16), dtype=np.float32)
        self._live_haas_ptr = 0

        # キューと再生ボイス
        self.cues: List[CueItem] = []
        self.active_voices: List[ActiveVoice] = []
        self.last_go_time: float = 0.0
        self.go_debounce_sec: float = 0.30  # 300ms二重打ち防止ロック

        # リアルタイムメーター（8ch分 dBFS）
        self.channel_peaks_db = [-90.0] * 8
        self.last_pan_gains = [0.0] * 7
        self.last_pan_delays_ms = [0.0] * 7

        # オーディオ出力ストリーム状態
        self.output_device: Optional[int] = None
        self.stream: Optional[object] = None
        self.running = False
        self.sim_thread: Optional[threading.Thread] = None
        self.hardware_active = False
        self.audio_status_msg = "未起動"

        self._init_default_cues()
        self.rebuild_calibration_filters()

    def _init_default_cues(self):
        """初回起動時にすぐ試せる内蔵テスト音源キューを作成"""
        os.makedirs("samples", exist_ok=True)
        demo_files = {
            "rain": ("samples/demo_rain.wav", self._gen_rain_sample()),
            "footsteps": ("samples/demo_footsteps.wav", self._gen_footsteps_sample()),
            "chime": ("samples/demo_chime.wav", self._gen_chime_sample()),
        }
        for key, (path, data) in demo_files.items():
            if not os.path.exists(path):
                sf.write(path, data, self.fs, subtype="PCM_24")

        self.cues = [
            CueItem(
                id="cue-1",
                name="Q1: 舞台下手ドアノック（舞台面定位）",
                file_path="samples/demo_footsteps.wav",
                zone_mode="stage_focus",
                start_x=-2.8,
                start_y=0.6,
                end_x=-2.8,
                end_y=0.6,
                width=0.05,
                gain_db=-2.0,
            ),
            CueItem(
                id="cue-2",
                name="Q2: 舞台下手→上手へ横切る足音",
                file_path="samples/demo_footsteps.wav",
                zone_mode="stage_focus",
                start_x=-3.2,
                start_y=1.0,
                end_x=3.2,
                end_y=1.0,
                width=0.10,
                gain_db=-1.0,
            ),
            CueItem(
                id="cue-3",
                name="Q3: 劇場全体を包む雨音（360°囲み）",
                file_path="samples/demo_rain.wav",
                zone_mode="full_360",
                start_x=0.0,
                start_y=4.5,
                end_x=0.0,
                end_y=4.5,
                width=0.75,
                gain_db=-6.0,
                loop=True,
            ),
            CueItem(
                id="cue-4",
                name="Q4: 舞台奥から客席後方へ抜ける残響チャイム",
                file_path="samples/demo_chime.wav",
                zone_mode="full_360",
                start_x=0.0,
                start_y=0.5,
                end_x=0.0,
                end_y=9.5,
                width=0.25,
                gain_db=-3.0,
            ),
        ]

    def _gen_rain_sample(self) -> np.ndarray:
        rng = np.random.default_rng(42)
        n = self.fs * 6
        white = rng.standard_normal(n).astype(np.float32)
        sos = signal.butter(2, [350, 6500], btype="bandpass", fs=self.fs, output="sos")
        rain = signal.sosfilt(sos, white) * 0.18
        fade = np.linspace(0, 1, int(0.3 * self.fs))
        rain[: len(fade)] *= fade
        rain[-len(fade):] *= fade[::-1]
        return rain.astype(np.float32)

    def _gen_footsteps_sample(self) -> np.ndarray:
        n = self.fs * 5
        out = np.zeros(n, dtype=np.float32)
        rng = np.random.default_rng(7)
        for step_idx in range(8):
            pos = int((0.3 + step_idx * 0.55) * self.fs)
            burst_len = int(0.09 * self.fs)
            if pos + burst_len >= n:
                break
            t = np.arange(burst_len) / self.fs
            env = np.exp(-t * 45.0)
            thump = np.sin(2 * np.pi * (110 + rng.uniform(-10, 10)) * t) * 0.5
            click = rng.standard_normal(burst_len) * 0.25
            out[pos : pos + burst_len] += (thump + click) * env * 0.65
        return out

    def _gen_chime_sample(self) -> np.ndarray:
        n = self.fs * 4
        t = np.arange(n) / self.fs
        env = np.exp(-t * 1.4) * (1.0 - np.exp(-t * 80.0))
        sig = (
            0.45 * np.sin(2 * np.pi * 523.25 * t)
            + 0.30 * np.sin(2 * np.pi * 659.25 * t)
            + 0.20 * np.sin(2 * np.pi * 783.99 * t)
            + 0.10 * np.sin(2 * np.pi * 1046.50 * t)
        ) * env
        return sig.astype(np.float32)

    def rebuild_calibration_filters(self):
        """測定された補正パラメータと現在室温からDSPフィルタ・ディレイを再構築"""
        c_meas = speed_of_sound(self.meas_temp_c)
        c_live = speed_of_sound(self.live_temp_c)
        temp_ratio = c_meas / c_live  # 室温上昇時は音速が速くなるため補正ディレイも比例調整

        for i, sp in enumerate(self.speakers):
            adj_delay_ms = max(0.0, sp.delay_ms * temp_ratio)
            self.cal_delay_samples[i] = int(round((adj_delay_ms / 1000.0) * self.fs))
            self.cal_trim_linear[i] = 10.0 ** (sp.trim_db / 20.0)

            if sp.peq_bands:
                sos_list = []
                for band in sp.peq_bands:
                    sos_b = design_peq_biquad(
                        band.get("freq", 100.0),
                        band.get("gain_db", 0.0),
                        band.get("q", 4.0),
                        self.fs,
                    )
                    sos_list.append(sos_b)
                full_sos = np.vstack(sos_list)
                self.cal_sos[i] = full_sos
                self.cal_zi[i] = np.zeros((full_sos.shape[0], 2), dtype=np.float64)
            else:
                self.cal_sos[i] = None
                self.cal_zi[i] = None

    def compute_panning_params(
        self, x: float, y: float, width: float, zone_mode: str
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        DBAP振幅重み・ハース効果ディレイ(samples)・空気吸収LPF係数を算出
        """
        c = speed_of_sound(self.live_temp_c)
        dists = np.zeros(7, dtype=np.float64)
        for i, sp in enumerate(self.speakers):
            dx = x - sp.x
            dy = y - sp.y
            dz = 1.5 - sp.z
            dists[i] = math.sqrt(dx * dx + dy * dy + dz * dz)

        # ゾーン重み付け
        zone_weights = np.ones(7, dtype=np.float64)
        if zone_mode == "stage_focus":
            # 舞台面Ch1-3を主軸にし、客席前方LRは-10dB補助、客席後方LRは遮断
            zone_weights = np.array([1.0, 1.0, 1.0, 0.316, 0.316, 0.0, 0.0], dtype=np.float64)

        # DBAP (Distance-Based Amplitude Panning)
        r_s = 0.55 + width * 2.5
        inv_d = zone_weights / np.sqrt(dists ** 2 + r_s ** 2)
        if width > 0.01:
            uniform = zone_weights / max(1e-6, np.linalg.norm(zone_weights))
            inv_d_norm = inv_d / max(1e-6, np.linalg.norm(inv_d))
            gains = (1.0 - width * 0.65) * inv_d_norm + (width * 0.65) * uniform
        else:
            gains = inv_d

        norm = np.linalg.norm(gains)
        if norm > 1e-8:
            gains = gains / norm

        # ハース効果（先行音効果）ディレイマトリクス: 最寄りスピーカー基準の微小遅延(最大14ms)
        min_dist = float(np.min(dists))
        rel_dists = np.maximum(0.0, dists - min_dist)
        delays_sec = np.minimum(0.014, (rel_dists / c) * self.haas_strength)
        delays_samples = np.round(delays_sec * self.fs).astype(np.int32)

        # 空気吸収1次LPF係数 alpha (距離が遠いほど高域を自然にロールオフ)
        if self.air_absorption:
            fc = np.clip(20000.0 * np.exp(-0.045 * dists), 2800.0, 20000.0)
            rc = 1.0 / (2.0 * math.pi * fc)
            dt = 1.0 / self.fs
            lpf_alpha = (dt / (rc + dt)).astype(np.float32)
        else:
            lpf_alpha = np.ones(7, dtype=np.float32)

        return gains.astype(np.float32), delays_samples, lpf_alpha

    def _render_spatial_block(
        self,
        mono_in: np.ndarray,
        gains: np.ndarray,
        delays_samples: np.ndarray,
        lpf_alpha: np.ndarray,
        haas_buf: np.ndarray,
        haas_ptr: int,
        lpf_state: np.ndarray,
    ) -> Tuple[np.ndarray, int, np.ndarray]:
        """モノラル1ブロックを7ch空間音響へレンダリング"""
        n = len(mono_in)
        buf_len = haas_buf.shape[1]
        out_7ch = np.zeros((n, 7), dtype=np.float32)

        idx_write = (haas_ptr + np.arange(n)) % buf_len
        for ch in range(7):
            g = gains[ch]
            if g < 1e-5:
                haas_buf[ch, idx_write] = 0.0
                continue
            scaled = mono_in * g
            # 空気吸収LPF
            a = float(lpf_alpha[ch])
            if a < 0.995:
                y_lpf = np.empty(n, dtype=np.float32)
                st = float(lpf_state[ch])
                for k in range(n):
                    st = st + a * (float(scaled[k]) - st)
                    y_lpf[k] = st
                lpf_state[ch] = st
                scaled = y_lpf

            haas_buf[ch, idx_write] = scaled
            d = int(delays_samples[ch])
            idx_read = (haas_ptr + np.arange(n) - d) % buf_len
            out_7ch[:, ch] = haas_buf[ch, idx_read]

        new_ptr = (haas_ptr + n) % buf_len
        return out_7ch, new_ptr, lpf_state

    def _apply_calibration_dsp(self, out_7ch: np.ndarray) -> np.ndarray:
        """最終段：ルームEQ + タイムアライメントディレイ + 出力トリム"""
        if self.calibration_bypass:
            return out_7ch

        n = out_7ch.shape[0]
        buf_len = self.cal_delay_buf.shape[1]
        processed = np.zeros_like(out_7ch)
        idx_write = (self.cal_delay_ptr + np.arange(n)) % buf_len

        for ch in range(7):
            sig = out_7ch[:, ch].astype(np.float64)
            # 1. 最小位相IIRルームEQ
            if self.cal_sos[ch] is not None and self.cal_zi[ch] is not None:
                sig, self.cal_zi[ch] = signal.sosfilt(
                    self.cal_sos[ch], sig, zi=self.cal_zi[ch]
                )
            # 2. 出力トリム
            sig = sig * float(self.cal_trim_linear[ch])
            # 3. タイムアライメントディレイ
            self.cal_delay_buf[ch, idx_write] = sig.astype(np.float32)
            d = int(self.cal_delay_samples[ch])
            idx_read = (self.cal_delay_ptr + np.arange(n) - d) % buf_len
            processed[:, ch] = self.cal_delay_buf[ch, idx_read]

        self.cal_delay_ptr = (self.cal_delay_ptr + n) % buf_len
        return processed

    def process_block(self, frames: int) -> np.ndarray:
        """リアルタイム8chブロック生成（Ch1-7: スピーカー, Ch8: 無音）"""
        with self.lock:
            mix_7ch = np.zeros((frames, 7), dtype=np.float32)

            # 1. ライブ試聴オブジェクト（キャンバスドラッグ中の連続テスト音）
            if self.live_object["active"]:
                mono_live = self._generate_live_test_source(frames)
                gains, delays, lpf_a = self.compute_panning_params(
                    self.live_object["x"],
                    self.live_object["y"],
                    self.live_object["width"],
                    self.live_object["zone_mode"],
                )
                self.last_pan_gains = [round(float(v), 4) for v in gains]
                self.last_pan_delays_ms = [round(float(d) * 1000.0 / self.fs, 2) for d in delays]
                rendered, self._live_haas_ptr, self._live_lpf_state = self._render_spatial_block(
                    mono_live,
                    gains,
                    delays,
                    lpf_a,
                    self._live_haas_buf,
                    self._live_haas_ptr,
                    self._live_lpf_state,
                )
                mix_7ch += rendered

            # 2. アクティブな演劇キューボイス群
            still_active: List[ActiveVoice] = []
            for v in self.active_voices:
                rem = v.total_samples - v.pos
                if rem <= 0:
                    if v.cue.loop and not v.stopping:
                        v.pos = 0
                        rem = v.total_samples
                    else:
                        continue

                take = min(frames, rem)
                chunk = np.zeros(frames, dtype=np.float32)
                chunk[:take] = v.audio[v.pos : v.pos + take]

                # 軌道の補間 (start_x, start_y -> end_x, end_y)
                progress = min(1.0, (v.pos + take * 0.5) / max(1, v.total_samples))
                v.current_x = v.cue.start_x + (v.cue.end_x - v.cue.start_x) * progress
                v.current_y = v.cue.start_y + (v.cue.end_y - v.cue.start_y) * progress

                # フェードイン・フェードアウト適用
                env = np.ones(frames, dtype=np.float32) * (10.0 ** (v.cue.gain_db / 20.0))
                fade_in_smp = int(v.cue.fade_in_sec * self.fs)
                if fade_in_smp > 0 and v.pos < fade_in_smp:
                    idx_arr = np.arange(v.pos, v.pos + frames)
                    env *= np.clip(idx_arr / fade_in_smp, 0.0, 1.0)

                if v.stopping:
                    idx_stop = np.arange(v.stop_fade_pos, v.stop_fade_pos + frames)
                    fade_out_env = np.clip(1.0 - idx_stop / v.stop_fade_samples, 0.0, 1.0)
                    env *= fade_out_env
                    v.stop_fade_pos += frames

                chunk *= env
                v.pos += take

                gains, delays, lpf_a = self.compute_panning_params(
                    v.current_x, v.current_y, v.cue.width, v.cue.zone_mode
                )
                if not self.live_object["active"]:
                    self.last_pan_gains = [round(float(g), 4) for g in gains]
                    self.last_pan_delays_ms = [round(float(d) * 1000.0 / self.fs, 2) for d in delays]

                rendered, v.haas_ptr, v.lpf_state = self._render_spatial_block(
                    chunk, gains, delays, lpf_a, v.haas_buf, v.haas_ptr, v.lpf_state
                )
                mix_7ch += rendered

                if v.stopping and v.stop_fade_pos >= v.stop_fade_samples:
                    continue
                if v.pos < v.total_samples or (v.cue.loop and not v.stopping):
                    still_active.append(v)

            self.active_voices = still_active

            # 3. 劇場キャリブレーション補正適用
            calibrated_7ch = self._apply_calibration_dsp(mix_7ch)

            # 4. マスターゲイン＆リミッター保護
            master_lin = 10.0 ** (self.master_gain_db / 20.0)
            calibrated_7ch = np.tanh(calibrated_7ch * master_lin)

            out_8ch = np.zeros((frames, 8), dtype=np.float32)
            out_8ch[:, :7] = calibrated_7ch

            # メーター更新
            for ch in range(8):
                peak = float(np.max(np.abs(out_8ch[:, ch])))
                db = 20.0 * math.log10(max(1e-5, peak))
                self.channel_peaks_db[ch] = round(db, 1)

            return out_8ch

    def _generate_live_test_source(self, frames: int) -> np.ndarray:
        src_type = self.live_object["source_type"]
        gain = 10.0 ** (self.live_object["gain_db"] / 20.0)
        if src_type == "tone":
            t = (np.arange(frames) + self._tone_phase) / self.fs
            self._tone_phase = (self._tone_phase + frames) % self.fs
            return (np.sin(2.0 * math.pi * 440.0 * t) * gain * 0.4).astype(np.float32)
        elif src_type == "pulse":
            t = (np.arange(frames) + self._tone_phase) / self.fs
            self._tone_phase = (self._tone_phase + frames) % self.fs
            gate = ((t * 2.0) % 1.0 < 0.12).astype(np.float32)
            rng = np.random.default_rng()
            return (rng.standard_normal(frames).astype(np.float32) * gate * gain * 0.5)
        else:
            # ピンクノイズ近似 (Voss-McCartney / Paul Kelletフィルタ)
            rng = np.random.default_rng()
            white = rng.standard_normal(frames).astype(np.float32)
            out = np.empty(frames, dtype=np.float32)
            b = self._pink_b
            for i in range(frames):
                w = float(white[i])
                b[0] = 0.99886 * b[0] + w * 0.0555179
                b[1] = 0.99332 * b[1] + w * 0.0750759
                b[2] = 0.96900 * b[2] + w * 0.1538520
                b[3] = 0.86650 * b[3] + w * 0.3104856
                b[4] = 0.55000 * b[4] + w * 0.5329522
                b[5] = -0.7616 * b[5] - w * 0.0168980
                out[i] = (b[0] + b[1] + b[2] + b[3] + b[4] + b[5] + b[6] + w * 0.5362) * 0.05
                b[6] = w * 0.115926
            return (out * gain).astype(np.float32)

    def start_audio_engine(self, device_id: Optional[int] = None):
        """8ch実機ストリーム開始（未接続時は仮想クロックで安全動作）"""
        self.stop_audio_engine()
        self.running = True
        self.output_device = device_id

        if HAS_SOUNDDEVICE:
            try:
                dev_info = (
                    sd.query_devices(device_id, "output")
                    if device_id is not None
                    else sd.query_devices(kind="output")
                )
                max_ch = int(dev_info.get("max_output_channels", 0))
                if max_ch >= 8:
                    def callback(outdata, frames, time_info, status):
                        outdata[:] = self.process_block(frames)

                    self.stream = sd.OutputStream(
                        samplerate=self.fs,
                        blocksize=self.block_size,
                        device=device_id,
                        channels=8,
                        dtype="float32",
                        callback=callback,
                    )
                    self.stream.start()
                    self.hardware_active = True
                    self.audio_status_msg = f"実機8ch稼働中: {dev_info['name']}"
                    return
            except Exception as e:
                self.audio_status_msg = f"仮想シミュレータ稼働中 (実機未接続: {e})"

        # フォールバック：仮想DSPクロックループ
        self.hardware_active = False
        if self.audio_status_msg == "未起動":
            self.audio_status_msg = "仮想シミュレータモード稼働中（GIGAPORT eX未接続でも全機能テスト可）"

        def sim_loop():
            dt = self.block_size / self.fs
            while self.running:
                t0 = time.perf_counter()
                self.process_block(self.block_size)
                elapsed = time.perf_counter() - t0
                if dt > elapsed:
                    time.sleep(dt - elapsed)

        self.sim_thread = threading.Thread(target=sim_loop, daemon=True)
        self.sim_thread.start()

    def stop_audio_engine(self):
        self.running = False
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        if self.sim_thread is not None:
            self.sim_thread.join(timeout=0.5)
            self.sim_thread = None

    def trigger_cue_go(self, cue_id: str) -> Dict:
        """二重打ちデバウンス保護付きキュー発火"""
        now = time.perf_counter()
        if (now - self.last_go_time) < self.go_debounce_sec:
            return {"status": "debounced", "message": "二重打ち防止ロック作動中（300ms）"}
        self.last_go_time = now

        target = next((c for c in self.cues if c.id == cue_id), None)
        if not target:
            return {"status": "error", "message": "キューが見つかりません"}
        if target.disarmed:
            return {"status": "skipped", "message": "Disarm状態のためスキップしました"}

        if not os.path.exists(target.file_path):
            audio = self._gen_chime_sample()
        else:
            data, file_fs = sf.read(target.file_path, dtype="float32", always_2d=True)
            mono = np.mean(data, axis=1)
            if file_fs != self.fs:
                num_samples = int(round(len(mono) * self.fs / file_fs))
                mono = signal.resample(mono, num_samples).astype(np.float32)
            audio = mono

        voice = ActiveVoice(target, audio, self.fs)
        with self.lock:
            self.active_voices.append(voice)
        return {"status": "playing", "cue_id": cue_id, "name": target.name}

    def stop_cue(self, cue_id: Optional[str] = None, immediate: bool = False):
        """フェードアウト停止またはPanic即時遮断"""
        with self.lock:
            if immediate:
                if cue_id is None:
                    self.active_voices.clear()
                    self.live_object["active"] = False
                else:
                    self.active_voices = [v for v in self.active_voices if v.cue.id != cue_id]
            else:
                for v in self.active_voices:
                    if cue_id is None or v.cue.id == cue_id:
                        v.stopping = True
                        v.stop_fade_pos = 0

    def export_ableton_stems(
        self, cue_id: str, output_dir: str = "exports", bake_calibration: bool = False
    ) -> Dict:
        """
        Ableton Live用 7ch個別モノラルWAVステム ＋ 8chインターリーブWAVを高速オフライン書き出し
        """
        target = next((c for c in self.cues if c.id == cue_id), None)
        if not target:
            raise ValueError("指定されたキューが存在しません")

        os.makedirs(output_dir, exist_ok=True)
        if os.path.exists(target.file_path):
            data, file_fs = sf.read(target.file_path, dtype="float32", always_2d=True)
            mono = np.mean(data, axis=1)
            if file_fs != self.fs:
                num_samples = int(round(len(mono) * self.fs / file_fs))
                mono = signal.resample(mono, num_samples).astype(np.float32)
        else:
            mono = self._gen_chime_sample()

        # 残響・ディレイのテール分 0.5秒を追加
        tail = np.zeros(int(0.5 * self.fs), dtype=np.float32)
        full_mono = np.concatenate([mono, tail])
        total_len = len(full_mono)

        # オフライン用の一時エンジンでクリーンにレンダリング
        temp_engine = ImmersiveDSPEngine(fs=self.fs, block_size=self.block_size)
        temp_engine.speakers = [SpeakerConfig(**asdict(sp)) for sp in self.speakers]
        temp_engine.meas_temp_c = self.meas_temp_c
        temp_engine.live_temp_c = self.live_temp_c
        temp_engine.calibration_bypass = not bake_calibration
        temp_engine.haas_strength = self.haas_strength
        temp_engine.air_absorption = self.air_absorption
        temp_engine.rebuild_calibration_filters()

        voice = ActiveVoice(target, full_mono, self.fs)
        rendered_8ch = np.zeros((total_len, 8), dtype=np.float32)

        for start in range(0, total_len, self.block_size):
            end = min(total_len, start + self.block_size)
            n = end - start
            chunk = full_mono[start:end]
            progress = min(1.0, (start + n * 0.5) / max(1, len(mono)))
            cx = target.start_x + (target.end_x - target.start_x) * progress
            cy = target.start_y + (target.end_y - target.start_y) * progress

            env = 10.0 ** (target.gain_db / 20.0)
            gains, delays, lpf_a = temp_engine.compute_panning_params(
                cx, cy, target.width, target.zone_mode
            )
            r7, voice.haas_ptr, voice.lpf_state = temp_engine._render_spatial_block(
                chunk * env,
                gains,
                delays,
                lpf_a,
                voice.haas_buf,
                voice.haas_ptr,
                voice.lpf_state,
            )
            cal7 = temp_engine._apply_calibration_dsp(r7)
            rendered_8ch[start:end, :7] = np.clip(cal7, -0.99, 0.99)

        safe_prefix = "".join(c if c.isalnum() or c in "-_" else "_" for c in target.id)
        ch_labels = ["Ch1_StageL", "Ch2_StageC", "Ch3_StageR", "Ch4_FrontL", "Ch5_FrontR", "Ch6_SurrL", "Ch7_SurrR"]
        exported_files = []

        for ch_idx, label in enumerate(ch_labels):
            fname = os.path.join(output_dir, f"{safe_prefix}_{label}.wav")
            sf.write(fname, rendered_8ch[:, ch_idx], self.fs, subtype="PCM_24")
            exported_files.append(fname)

        master_fname = os.path.join(output_dir, f"{safe_prefix}_Ableton_8ch_Master.wav")
        sf.write(master_fname, rendered_8ch, self.fs, subtype="PCM_24")
        exported_files.append(master_fname)

        return {
            "status": "exported",
            "bake_calibration": bake_calibration,
            "files": exported_files,
        }