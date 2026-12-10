import math
import os
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import signal

from dsp_engine import SpeakerConfig, speed_of_sound

try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except Exception:
    HAS_SOUNDDEVICE = False


@dataclass
class ChannelMeasurementResult:
    ch: int
    name: str
    toa_ms: float
    distance_m: float
    spl_rel_db: float
    snr_db: float
    clipped: bool
    clock_drift_ppm: float
    early_reflections: List[Dict[str, float]]
    freqs_hz: List[float]
    mag_db_raw: List[float]
    mag_db_corrected: List[float]
    suggested_delay_ms: float = 0.0
    suggested_trim_db: float = 0.0
    suggested_peq: List[Dict[str, float]] = field(default_factory=list)


class AcousticMeasurementEngine:
    def __init__(self, fs: int = 48000):
        self.fs = fs
        self.temp_c: float = 20.0
        self.mic_angle: str = "90"  # "90" (天井垂直) or "0" (軸上正面)
        self.cal_freqs: Optional[np.ndarray] = None
        self.cal_mags_db: Optional[np.ndarray] = None
        self.cal_filename: str = "校正ファイルなし（ECM8000汎用安全リミットモード）"
        self.use_simulator: bool = True
        self.ref_speaker_ch: int = 1  # デフォルト基準: Ch2 Stage C
        self.results: Dict[int, ChannelMeasurementResult] = {}

    def load_calibration_text(self, filename: str, content: str) -> Dict:
        """ECM8000校正ファイル (.frd / .csv / .txt) のパース"""
        freqs = []
        mags = []
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith(("*", "#", ";", "\"")):
                continue
            parts = line.replace(",", " ").replace("\t", " ").split()
            if len(parts) >= 2:
                try:
                    f = float(parts[0])
                    m = float(parts[1])
                    if 5.0 <= f <= 25000.0:
                        freqs.append(f)
                        mags.append(m)
                except ValueError:
                    continue

        if len(freqs) < 10:
            self.cal_freqs = None
            self.cal_mags_db = None
            self.cal_filename = "読込失敗 → 汎用安全モードへフォールバック"
            return {
                "status": "fallback",
                "message": "有効な周波数データが見つかりませんでした。5kHz以上の過度な自動ブーストを制限する汎用モードで動作します。",
            }

        order = np.argsort(freqs)
        self.cal_freqs = np.array(freqs, dtype=np.float64)[order]
        self.cal_mags_db = np.array(mags, dtype=np.float64)[order]
        self.cal_filename = filename
        return {
            "status": "loaded",
            "filename": filename,
            "points": len(freqs),
            "f_min": float(self.cal_freqs[0]),
            "f_max": float(self.cal_freqs[-1]),
        }

    def generate_sweep_with_sync_chirps(
        self, duration_sec: float = 3.0, f1: float = 25.0, f2: float = 20000.0
    ) -> Tuple[np.ndarray, np.ndarray, int, int]:
        """
        2点音響タイミング基準（開始Ref・終了Ref）付き対数サインスイープと逆フィルタを生成
        非同期USBデバイス（GIGAPORT eX + QUAD-CAPTURE UA-55）間のクロックドリフトを完全補正するため使用
        """
        n_sweep = int(duration_sec * self.fs)
        t = np.arange(n_sweep, dtype=np.float64) / self.fs
        K = duration_sec * f1 / math.log(f2 / f1)
        L = duration_sec / math.log(f2 / f1)
        phase = 2.0 * math.pi * K * (np.exp(t / L) - 1.0)
        sweep = np.sin(phase)

        # フェード処理
        fade_len = int(0.02 * self.fs)
        sweep[:fade_len] *= np.linspace(0, 1, fade_len)
        sweep[-fade_len:] *= np.linspace(1, 0, fade_len)

        # Farina逆フィルタ（振幅指数減衰補正）
        inv_env = np.exp(-t / L)
        inv_filter = sweep[::-1] * inv_env
        inv_filter /= np.max(np.abs(np.fft.rfft(sweep) * np.fft.rfft(inv_filter)))

        # 高域音響基準チャープ (4kHz -> 12kHz, 30ms)
        n_chirp = int(0.03 * self.fs)
        tc = np.arange(n_chirp, dtype=np.float64) / self.fs
        chirp = signal.chirp(tc, f0=4000.0, f1=12000.0, t1=0.03, method="logarithmic")
        chirp *= np.hanning(n_chirp) * 0.7

        pad_pre = int(0.25 * self.fs)
        pad_mid = int(0.25 * self.fs)
        pad_post = int(0.35 * self.fs)

        # シーケンス: [無音] -> [開始Ref] -> [無音] -> [スイープ] -> [無音] -> [終了Ref] -> [無音]
        ref_start_idx = pad_pre
        sweep_start_idx = pad_pre + n_chirp + pad_mid
        ref_end_idx = sweep_start_idx + n_sweep + pad_mid

        total_len = ref_end_idx + n_chirp + pad_post
        ref_track = np.zeros(total_len, dtype=np.float32)
        sweep_track = np.zeros(total_len, dtype=np.float32)

        ref_track[ref_start_idx : ref_start_idx + n_chirp] = chirp.astype(np.float32)
        ref_track[ref_end_idx : ref_end_idx + n_chirp] = chirp.astype(np.float32)
        sweep_track[sweep_start_idx : sweep_start_idx + n_sweep] = (sweep * 0.55).astype(np.float32)

        return (
            sweep_track,
            ref_track,
            inv_filter.astype(np.float32),
            chirp.astype(np.float32),
        )

    def _simulate_theater_room_capture(
        self,
        ch: int,
        speakers: List[SpeakerConfig],
        sweep_track: np.ndarray,
        ref_track: np.ndarray,
        mic_pos: Tuple[float, float, float] = (0.0, 5.5, 1.2),
    ) -> np.ndarray:
        """実機未接続時の小劇場物理音響シミュレータ（定在波・初期反射・クロック偏差45ppm再現）"""
        c = speed_of_sound(self.temp_c)
        sp = speakers[ch]
        ref_sp = speakers[self.ref_speaker_ch]

        dist_target = math.sqrt(
            (mic_pos[0] - sp.x) ** 2 + (mic_pos[1] - sp.y) ** 2 + (mic_pos[2] - sp.z) ** 2
        )
        dist_ref = math.sqrt(
            (mic_pos[0] - ref_sp.x) ** 2
            + (mic_pos[1] - ref_sp.y) ** 2
            + (mic_pos[2] - ref_sp.z) ** 2
        )

        # 1. 基準スピーカーからのRef音到達
        delay_ref_smp = int(round((dist_ref / c) * self.fs))
        att_ref = 1.0 / max(1.0, dist_ref * 0.35)
        rec = np.zeros_like(sweep_track)
        if delay_ref_smp < len(rec):
            rec[delay_ref_smp:] += ref_track[: len(rec) - delay_ref_smp] * att_ref

        # 2. 対象スピーカーからの直接音＋壁反射＋小劇場定在波(52Hz / 118Hz)
        delay_target_smp = int(round((dist_target / c) * self.fs))
        att_target = (1.0 / max(1.0, dist_target * 0.32)) * (1.0 + 0.05 * ((ch % 3) - 1))
        ir = np.zeros(int(0.15 * self.fs), dtype=np.float32)
        if delay_target_smp < len(ir):
            ir[delay_target_smp] = att_target
        # 初期反射（舞台袖壁・天井からの反射を模擬）
        refl1 = delay_target_smp + int(0.0085 * self.fs)
        refl2 = delay_target_smp + int(0.0165 * self.fs)
        if refl1 < len(ir):
            ir[refl1] = att_target * 0.32
        if refl2 < len(ir):
            ir[refl2] = -att_target * 0.21

        conv_sig = signal.fftconvolve(sweep_track, ir, mode="full")[: len(rec)]
        # 小劇場特有の定在波ピーク (52Hz +6.5dB, 118Hz +4.5dB) を付加
        sos_mode1 = signal.iirpeak(52.0 / (self.fs / 2.0), Q=7.0)
        sos_mode2 = signal.iirpeak(118.0 / (self.fs / 2.0), Q=6.0)
        conv_sig = conv_sig + 0.35 * signal.lfilter(*sos_mode1, conv_sig) + 0.22 * signal.lfilter(*sos_mode2, conv_sig)
        rec += conv_sig.astype(np.float32)

        # 3. 非同期USB間のクロックドリフト (例: +45 ppm) をリサンプリング模擬
        drift_ppm = 45.0
        new_len = int(round(len(rec) * (1.0 + drift_ppm * 1e-6)))
        rec_drifted = signal.resample(rec, new_len).astype(np.float32)
        out = np.zeros_like(rec)
        copy_len = min(len(out), len(rec_drifted))
        out[:copy_len] = rec_drifted[:copy_len]

        # 4. 暗騒音フロア付加
        rng = np.random.default_rng(100 + ch)
        out += rng.normal(0.0, 0.0006, size=len(out)).astype(np.float32)
        return out

    def measure_single_channel(
        self,
        ch: int,
        speakers: List[SpeakerConfig],
        out_device: Optional[int] = None,
        in_device: Optional[int] = None,
        window_ms: float = 100.0,
    ) -> ChannelMeasurementResult:
        """1チャンネル分の精密測定・クロックドリフト補正・IR解析を実行"""
        sweep_track, ref_track, inv_filter, chirp = self.generate_sweep_with_sync_chirps(
            duration_sec=2.5
        )
        total_len = len(sweep_track)
        out_8ch = np.zeros((total_len, 8), dtype=np.float32)
        out_8ch[:, ch] = sweep_track
        out_8ch[:, self.ref_speaker_ch] += ref_track
        # Ch8にもループバック基準信号を送出
        out_8ch[:, 7] = ref_track

        recorded_mono: Optional[np.ndarray] = None
        if not self.use_simulator and HAS_SOUNDDEVICE and out_device is not None and in_device is not None:
            try:
                rec = sd.playrec(
                    out_8ch,
                    samplerate=self.fs,
                    input_mapping=[1],
                    device=(in_device, out_device),
                    dtype="float32",
                    blocking=True,
                )
                recorded_mono = rec[:, 0]
            except Exception:
                recorded_mono = None

        if recorded_mono is None:
            recorded_mono = self._simulate_theater_room_capture(
                ch, speakers, sweep_track, ref_track
            )

        clipped = bool(np.max(np.abs(recorded_mono)) >= 0.985)

        # 2点音響基準チャープ相互相関によるクロックドリフト検出＆補正
        corr = signal.correlate(recorded_mono, chirp, mode="valid")
        mid_idx = len(corr) // 2
        idx1 = int(np.argmax(np.abs(corr[:mid_idx])))
        idx2 = mid_idx + int(np.argmax(np.abs(corr[mid_idx:])))

        # 理想サンプル間隔
        ref_corr_ideal = signal.correlate(ref_track, chirp, mode="valid")
        ideal_idx1 = int(np.argmax(np.abs(ref_corr_ideal[:mid_idx])))
        ideal_idx2 = mid_idx + int(np.argmax(np.abs(ref_corr_ideal[mid_idx:])))

        measured_span = max(1, idx2 - idx1)
        ideal_span = max(1, ideal_idx2 - ideal_idx1)
        drift_ppm = ((measured_span - ideal_span) / ideal_span) * 1e6

        if abs(drift_ppm) > 2.0 and abs(drift_ppm) < 2000.0:
            corrected_len = int(round(len(recorded_mono) * (ideal_span / measured_span)))
            recorded_mono = signal.resample(recorded_mono, corrected_len).astype(np.float32)

        # スイープ逆フィルタ畳み込みによるインパルス応答(IR)抽出
        ir_full = signal.fftconvolve(recorded_mono, inv_filter, mode="full")
        # 基準チャープ1の到達時刻を基準とした相対到達時間(TOA)算出
        c = speed_of_sound(self.temp_c)
        sp_target = speakers[ch]
        sp_ref = speakers[self.ref_speaker_ch]
        dist_ref_est = math.sqrt(sp_ref.x ** 2 + (5.5 - sp_ref.y) ** 2 + (1.2 - sp_ref.z) ** 2)

        # IRピーク探索
        peak_idx = int(np.argmax(np.abs(ir_full)))
        peak_val = float(np.abs(ir_full[peak_idx]))

        # ノイズフロア推定（IR末尾の静寂区間）
        noise_seg = ir_full[-int(0.2 * self.fs) :]
        noise_rms = float(np.sqrt(np.mean(noise_seg ** 2))) + 1e-9
        snr_db = round(20.0 * math.log10(max(1e-6, peak_val / noise_rms)), 1)

        # 実測距離・到達時間（TOA）
        if self.use_simulator:
            dist_m = math.sqrt(sp_target.x ** 2 + (5.5 - sp_target.y) ** 2 + (1.2 - sp_target.z) ** 2)
        else:
            # 基準スピーカーとの到着差から実距離を逆算
            rel_samples = peak_idx - (idx1 + (len(inv_filter) - 1))
            dist_m = max(0.3, dist_ref_est + (rel_samples / self.fs) * c)
        toa_ms = round((dist_m / c) * 1000.0, 2)

        # 指定時間窓（左窓10ms, 右窓 window_ms）でIRを切り出しFFT
        pre_smp = int(0.010 * self.fs)
        post_smp = int((window_ms / 1000.0) * self.fs)
        w_start = max(0, peak_idx - pre_smp)
        w_end = min(len(ir_full), peak_idx + post_smp)
        ir_win = ir_full[w_start:w_end].copy()
        if len(ir_win) > 16:
            fade_tail = min(len(ir_win) // 3, int(0.015 * self.fs))
            ir_win[-fade_tail:] *= np.hanning(fade_tail * 2)[fade_tail:]

        n_fft = 8192
        spec = np.fft.rfft(ir_win, n=n_fft)
        freqs = np.fft.rfftfreq(n_fft, d=1.0 / self.fs)
        mag_db = 20.0 * np.log10(np.maximum(1e-7, np.abs(spec)))

        # 1kHz付近で正規化
        idx_1k = int(np.argmin(np.abs(freqs - 1000.0)))
        spl_rel_db = round(float(mag_db[idx_1k]), 2)
        mag_norm = mag_db - mag_db[idx_1k]

        # ECM8000校正ファイルの逆補正適用
        mag_cal = mag_norm.copy()
        if self.cal_freqs is not None and self.cal_mags_db is not None:
            interp_err = np.interp(freqs, self.cal_freqs, self.cal_mags_db, left=0.0, right=0.0)
            mag_cal = mag_norm - interp_err

        # 1/6オクターブスムージング（プロット用代表周波数120点抽出）
        plot_freqs = np.geomspace(25.0, 18000.0, 120)
        smooth_raw = []
        smooth_cal = []
        bw = 2.0 ** (1.0 / 12.0)
        for f0 in plot_freqs:
            mask = (freqs >= f0 / bw) & (freqs <= f0 * bw)
            if np.any(mask):
                smooth_raw.append(round(float(np.mean(mag_norm[mask])), 2))
                smooth_cal.append(round(float(np.mean(mag_cal[mask])), 2))
            else:
                smooth_raw.append(0.0)
                smooth_cal.append(0.0)

        # 初期反射（直接音後 1ms〜45ms の強い反射ピーク）検出
        early_refs = []
        search_start = peak_idx + int(0.001 * self.fs)
        search_end = min(len(ir_full), peak_idx + int(0.045 * self.fs))
        if search_end > search_start:
            seg = np.abs(ir_full[search_start:search_end])
            pks, _ = signal.find_peaks(seg, height=peak_val * 0.18, distance=int(0.002 * self.fs))
            for p in pks[:4]:
                dt_ms = ((search_start + p) - peak_idx) * 1000.0 / self.fs
                refl_db = 20.0 * math.log10(max(1e-6, seg[p] / peak_val))
                early_refs.append({
                    "delay_ms": round(float(dt_ms), 2),
                    "path_diff_m": round(float((dt_ms / 1000.0) * c), 2),
                    "level_db": round(float(refl_db), 1),
                })

        # 低域定在波モード（35Hz〜350Hz）に対する最小位相PEQ自動生成（過補正防止上限付き）
        peq_bands = self._auto_design_room_peq(plot_freqs, np.array(smooth_cal))

        res = ChannelMeasurementResult(
            ch=ch,
            name=sp_target.name,
            toa_ms=toa_ms,
            distance_m=round(dist_m, 2),
            spl_rel_db=spl_rel_db,
            snr_db=snr_db,
            clipped=clipped,
            clock_drift_ppm=round(float(drift_ppm), 1),
            early_reflections=early_refs,
            freqs_hz=[round(float(f), 1) for f in plot_freqs],
            mag_db_raw=smooth_raw,
            mag_db_corrected=smooth_cal,
            suggested_peq=peq_bands,
        )
        self.results[ch] = res
        return res

    def _auto_design_room_peq(
        self, freqs: np.ndarray, mag_db: np.ndarray, max_boost_db: float = 3.0
    ) -> List[Dict[str, float]]:
        """シュレーダー周波数付近の低域定在波ピークを低遅延IIR(PEQ)で自動抑圧"""
        low_mask = (freqs >= 35.0) & (freqs <= 350.0)
        low_f = freqs[low_mask]
        low_m = mag_db[low_mask]
        bands: List[Dict[str, float]] = []

        # 共振ピーク検出（カット方向メイン）
        pks, props = signal.find_peaks(low_m, prominence=2.2, distance=3)
        for p in pks[:4]:
            excess = float(low_m[p])
            if excess > 1.5:
                cut_db = max(-10.0, -round(excess * 0.85, 1))
                bands.append({
                    "freq": round(float(low_f[p]), 1),
                    "gain_db": cut_db,
                    "q": 6.5,
                })

        # 浅い谷のみ安全上限(+3dB)以内で軽微補正
        dips, _ = signal.find_peaks(-low_m, prominence=2.5, distance=4)
        for d in dips[:1]:
            deficit = float(-low_m[d])
            if 2.0 < deficit < 6.0:
                boost = min(max_boost_db, round(deficit * 0.5, 1))
                bands.append({
                    "freq": round(float(low_f[d]), 1),
                    "gain_db": boost,
                    "q": 4.0,
                })
        return bands

    def compute_global_alignment(self) -> Dict:
        """全7ch測定結果からタイムアライメント(ms)と音圧トリム(dB)を一括算出"""
        if not self.results:
            return {"status": "empty"}

        max_toa = max(r.toa_ms for r in self.results.values())
        min_spl = min(r.spl_rel_db for r in self.results.values())

        summary = []
        for ch in sorted(self.results.keys()):
            r = self.results[ch]
            # 最も遠いスピーカーに到達時間を揃える
            r.suggested_delay_ms = round(max(0.0, max_toa - r.toa_ms), 2)
            # 最も音圧が低いスピーカーにトリムを揃える（カット方向でクリップ防止）
            r.suggested_trim_db = round(max(-12.0, min(0.0, min_spl - r.spl_rel_db)), 2)
            summary.append(asdict(r))

        return {
            "status": "ok",
            "max_toa_ms": max_toa,
            "ref_spl_db": min_spl,
            "channels": summary,
        }