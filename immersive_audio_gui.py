import json
import math
import os
import sys
import threading
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import customtkinter as ctk
import numpy as np
import scipy.signal as signal
import sounddevice as sd
import soundfile as sf
import tkinter as tk
from tkinter import filedialog


# ==============================================================================
# データモデル定義
# ==============================================================================
@dataclass
class SpeakerChannel:
    ch_index: int          # 0-based (0..6 -> 1ch..7ch)
    name: str              # 表示名 (L, R, C, Sub, LS, RS, Rear)
    x: float               # 空間X座標 [m] (中央=0, 左=-, 右=+)
    y: float               # 空間Y座標 [m] (舞台奥=0, 客席後方=+)
    trim_db: float = 0.0   # 個別ゲイン補正 [dB]
    delay_ms: float = 0.0  # 個別ディレイ補正 [ms]
    mute: bool = False
    solo: bool = False


@dataclass
class TheaterConfig:
    room_width: float = 12.0      # 劇場横幅 [m]
    room_depth: float = 16.0      # 劇場奥行 [m]
    temperature_c: float = 20.0   # 室温 [℃] (音速計算用)
    rolloff_factor: float = 1.2   # 距離減衰カーブ係数
    air_absorption: float = 0.35  # 空気吸収(高域減衰)強度 0.0~1.0
    source_x: float = 0.0         # 音源X座標 [m]
    source_y: float = 3.0         # 音源Y座標 [m]
    listener_x: float = 0.0       # 基準リスニングポイントX [m]
    listener_y: float = 9.5       # 基準リスニングポイントY [m]
    speakers: List[SpeakerChannel] = field(default_factory=lambda: [
        SpeakerChannel(0, "1: L (舞台左)",   -4.5, 1.5),
        SpeakerChannel(1, "2: R (舞台右)",    4.5, 1.5),
        SpeakerChannel(2, "3: C (舞台中央)",  0.0, 1.0),
        SpeakerChannel(3, "4: Sub (低域)",   -2.0, 1.2),
        SpeakerChannel(4, "5: LS (客席左)",  -5.5, 8.5),
        SpeakerChannel(5, "6: RS (客席右)",   5.5, 8.5),
        SpeakerChannel(6, "7: Rear (後方)",   0.0, 14.5),
    ])


# ==============================================================================
# 音響測定・物理キャリブレーションエンジン
# ==============================================================================
class MeasurementEngine:
    @staticmethod
    def speed_of_sound(temp_c: float) -> float:
        """気温から音速 [m/s] を算出"""
        return 331.5 + 0.61 * temp_c

    @classmethod
    def calculate_alignment(cls, config: TheaterConfig) -> Dict[int, Tuple[float, float, float]]:
        """
        基準リスニングポイントに対する各スピーカー(1~7ch)の
        (距離[m], 推奨ディレイ補正[ms], 推奨ゲイン補正[dB]) を算出する。
        最も遠いスピーカーに到達時間を合わせ、最も近いスピーカーに音圧を揃える基準。
        """
        c = cls.speed_of_sound(config.temperature_c)
        distances: Dict[int, float] = {}

        for sp in config.speakers:
            dx = sp.x - config.listener_x
            dy = sp.y - config.listener_y
            dist = max(0.2, math.hypot(dx, dy))
            distances[sp.ch_index] = dist

        max_dist = max(distances.values())
        min_dist = min(distances.values())

        results: Dict[int, Tuple[float, float, float]] = {}
        for sp in config.speakers:
            d = distances[sp.ch_index]
            # 一番遠いスピーカーとの到達時間差をディレイとして付与
            delay_ms = ((max_dist - d) / c) * 1000.0
            # 距離減衰差（逆距離則ベース）をゲインで補正（最大 +12dB まで制限）
            gain_db = min(12.0, 20.0 * math.log10(d / min_dist))
            results[sp.ch_index] = (round(d, 2), round(delay_ms, 2), round(gain_db, 2))

        return results


# ==============================================================================
# 7ch空間DSP + 8ch同期リファレンス オーディオエンジン
# ==============================================================================
class ImmersiveAudioEngine:
    MAX_DELAY_MS = 120.0

    def __init__(self, config: TheaterConfig, on_status_callback=None):
        self.config = config
        self.on_status = on_status_callback
        self.lock = threading.Lock()

        self.stream: Optional[sd.OutputStream] = None
        self.is_running = False
        self.is_playing = False
        self.active_channels = 8
        self.sample_rate = 48000
        self.device_index: Optional[int] = None

        # マスター・ソース状態
        self.master_gain_db = -6.0
        self.source_mode = "test"        # "test" or "file"
        self.test_type = "pink"          # "pink", "sine", "sweep", "scan"
        self.single_ch_test: Optional[int] = None  # 0..7 の単発テスト

        # 8ch 同期信号状態
        self.sync_mode = "pulse"         # "pulse", "pilot", "trigger", "off"
        self.sync_gain_db = -6.0

        # 音声ファイルバッファ (mono float32)
        self.file_data: Optional[np.ndarray] = None
        self.file_pos = 0
        self.file_loop = True
        self.file_name = "未選択"

        # 内部オシレータ・フィルタ状態
        self._phase = 0.0
        self._sweep_phase = 0.0
        self._sync_counter = 0
        self._scan_counter = 0
        self._pink_b = np.zeros(7, dtype=np.float64)
        self._lpf_states = np.zeros(7, dtype=np.float32)

        # ディレイライン用リングバッファ (7ch x max_samples)
        self._max_delay_samples = int(48000 * (self.MAX_DELAY_MS / 1000.0)) + 16
        self._delay_buffer = np.zeros((7, self._max_delay_samples), dtype=np.float32)
        self._delay_write_idx = 0

        # メーター表示用ピーク値 (8ch)
        self.peak_levels = np.zeros(8, dtype=np.float32)

    def _emit_status(self, msg: str, is_error: bool = False):
        if self.on_status:
            self.on_status(msg, is_error)

    @staticmethod
    def list_output_devices() -> List[Tuple[int, str, int]]:
        """利用可能な出力オーディオデバイス一覧を返す: [(id, 表示名, 最大ch数), ...]"""
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
        result = []
        for idx, dev in enumerate(devices):
            max_out = int(dev.get("max_output_channels", 0))
            if max_out > 0:
                api_name = hostapis[dev["hostapi"]]["name"]
                label = f"[{idx}] {dev['name']} ({api_name} / {max_out}ch)"
                result.append((idx, label, max_out))
        return result

    def load_audio_file(self, filepath: str) -> bool:
        try:
            data, sr = sf.read(filepath, dtype="float32", always_2d=True)
            # モノラル化（複数チャンネルの音源は平均化して空間音源ソースにする）
            mono = np.mean(data, axis=1)
            if sr != self.sample_rate:
                num_samples = int(len(mono) * (self.sample_rate / sr))
                mono = signal.resample(mono, num_samples).astype(np.float32)

            with self.lock:
                self.file_data = mono
                self.file_pos = 0
                self.file_name = os.path.basename(filepath)
                self.source_mode = "file"
            self._emit_status(f"音源読込完了: {self.file_name} ({len(mono)/self.sample_rate:.1f}秒)")
            return True
        except Exception as e:
            self._emit_status(f"音源読込エラー: {e}", is_error=True)
            return False

    def start_stream(self, device_index: Optional[int] = None) -> bool:
        self.stop_stream()
        try:
            if device_index is None:
                device_index = sd.default.device[1]
            dev_info = sd.query_devices(device_index)
            max_out = int(dev_info["max_output_channels"])
            if max_out <= 0:
                self._emit_status("選択されたデバイスには出力チャンネルがありません。", is_error=True)
                return False

            # 8ch以上なら8chで開く。それ未満(2ch等)なら最大チャンネル数で開きダウンミックス
            target_ch = 8 if max_out >= 8 else min(2, max_out)
            preferred_sr = 48000

            try:
                sd.check_output_settings(device=device_index, channels=target_ch, samplerate=preferred_sr)
                sr = preferred_sr
            except Exception:
                sr = int(dev_info.get("default_samplerate", 44100))

            with self.lock:
                self.device_index = device_index
                self.active_channels = target_ch
                self.sample_rate = sr
                self._max_delay_samples = int(sr * (self.MAX_DELAY_MS / 1000.0)) + 16
                self._delay_buffer = np.zeros((7, self._max_delay_samples), dtype=np.float32)
                self._delay_write_idx = 0
                self._lpf_states = np.zeros(7, dtype=np.float32)

            self.stream = sd.OutputStream(
                device=device_index,
                channels=target_ch,
                samplerate=sr,
                blocksize=1024,
                dtype="float32",
                callback=self._audio_callback,
            )
            self.stream.start()
            self.is_running = True

            mode_text = (
                f"8ch独立出力モード (1-7chサラウンド + 8ch同期信号) @ {sr}Hz"
                if target_ch == 8
                else f"{target_ch}ch安全フォールバックモード (ステレオダウンミックス) @ {sr}Hz"
            )
            self._emit_status(f"オーディオエンジン稼働中: {dev_info['name']} | {mode_text}")
            return True

        except Exception as e:
            self.is_running = False
            self._emit_status(f"デバイス開始失敗: {e}", is_error=True)
            return False

    def stop_stream(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        self.is_running = False
        self.peak_levels.fill(0.0)

    def _generate_mono_source(self, frames: int) -> np.ndarray:
        """再生中のモノラル原音信号を生成"""
        if self.source_mode == "file" and self.file_data is not None and len(self.file_data) > 0:
            out = np.zeros(frames, dtype=np.float32)
            rem = frames
            write_offset = 0
            total_len = len(self.file_data)

            while rem > 0:
                avail = total_len - self.file_pos
                if avail <= 0:
                    if self.file_loop:
                        self.file_pos = 0
                        avail = total_len
                    else:
                        self.is_playing = False
                        break
                chunk = min(rem, avail)
                out[write_offset:write_offset + chunk] = self.file_data[self.file_pos:self.file_pos + chunk]
                self.file_pos += chunk
                write_offset += chunk
                rem -= chunk
            return out

        # テストジェネレーター
        t = np.arange(frames, dtype=np.float64) / self.sample_rate
        if self.test_type == "sine":
            freq = 1000.0
            sig = 0.35 * np.sin(self._phase + 2.0 * np.pi * freq * t)
            self._phase = (self._phase + 2.0 * np.pi * freq * (frames / self.sample_rate)) % (2.0 * np.pi)
            return sig.astype(np.float32)

        elif self.test_type == "sweep":
            # 4秒周期の対数スイープ (40Hz -> 12kHz)
            period = 4.0
            f0, f1 = 40.0, 12000.0
            k = (f1 / f0) ** (1.0 / period)
            local_t = (self._sweep_phase + t) % period
            inst_phase = 2.0 * np.pi * f0 * ((k ** local_t - 1.0) / np.log(k))
            self._sweep_phase = (self._sweep_phase + frames / self.sample_rate) % period
            return (0.35 * np.sin(inst_phase)).astype(np.float32)

        else:
            # ピンクノイズ (Paul Kellet's refined method)
            white = np.random.uniform(-1.0, 1.0, frames)
            pink = np.empty(frames, dtype=np.float64)
            b0, b1, b2, b3, b4, b5, b6 = self._pink_b
            for i in range(frames):
                w = white[i]
                b0 = 0.99886 * b0 + w * 0.0555179
                b1 = 0.99332 * b1 + w * 0.0750759
                b2 = 0.96900 * b2 + w * 0.1538520
                b3 = 0.86650 * b3 + w * 0.3104856
                b4 = 0.55000 * b4 + w * 0.5329522
                b5 = -0.7616 * b5 - w * 0.0168980
                pink[i] = b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362
                b6 = w * 0.115926
            self._pink_b[:] = [b0, b1, b2, b3, b4, b5, b6]
            return (pink * 0.08).astype(np.float32)

    def _generate_sync_channel(self, frames: int) -> np.ndarray:
        """8ch 同期リファレンス信号を生成"""
        if self.sync_mode == "off" or not self.is_playing:
            return np.zeros(frames, dtype=np.float32)

        gain = 10.0 ** (self.sync_gain_db / 20.0)
        out = np.zeros(frames, dtype=np.float32)
        sr = self.sample_rate

        if self.sync_mode == "pilot":
            # 1kHz 連続パイロットトーン
            idx = np.arange(frames, dtype=np.float64) + self._sync_counter
            out = (0.5 * gain * np.sin(2.0 * np.pi * 1000.0 * idx / sr)).astype(np.float32)
            self._sync_counter = (self._sync_counter + frames) % sr

        elif self.sync_mode == "pulse":
            # 1秒ごと(1Hz)の精密クリックパルス (先頭15msの2kHzバースト)
            pulse_len = int(0.015 * sr)
            for i in range(frames):
                pos = (self._sync_counter + i) % sr
                if pos < pulse_len:
                    env = 1.0 - (pos / pulse_len)
                    out[i] = 0.8 * gain * env * math.sin(2.0 * np.pi * 2000.0 * pos / sr)
            self._sync_counter = (self._sync_counter + frames) % sr

        elif self.sync_mode == "trigger":
            # 30fps相当 (約33.3ms周期) のフレーム同期トリガー矩形パルス
            frame_period = max(1, int(sr / 30.0))
            trig_width = max(1, int(0.002 * sr))
            for i in range(frames):
                pos = (self._sync_counter + i) % frame_period
                out[i] = (0.7 * gain) if pos < trig_width else (-0.1 * gain)
            self._sync_counter = (self._sync_counter + frames) % frame_period

        return out

    def _audio_callback(self, outdata: np.ndarray, frames: int, time_info, status):
        outdata.fill(0.0)

        with self.lock:
            if not self.is_playing:
                self.peak_levels *= 0.85
                return

            master_lin = 10.0 ** (self.master_gain_db / 20.0)
            mono_src = self._generate_mono_source(frames) * master_lin

            # 8ch分の内部ワークバッファを用意
            bus8 = np.zeros((frames, 8), dtype=np.float32)

            # 1) 単発チャンネルテストボタン押下中、または Auto Ch Scan 中のルーティング
            if self.single_ch_test is not None:
                ch = self.single_ch_test
                if ch == 7:
                    bus8[:, 7] = self._generate_sync_channel(frames)
                    if np.max(np.abs(bus8[:, 7])) < 1e-4:
                        bus8[:, 7] = mono_src
                else:
                    bus8[:, ch] = mono_src

            elif self.source_mode == "test" and self.test_type == "scan":
                # 1.2秒ごとに 1ch -> 2ch -> ... -> 8ch を自動巡回
                step_samples = int(1.2 * self.sample_rate)
                for i in range(frames):
                    active_ch = ((self._scan_counter + i) // step_samples) % 8
                    bus8[i, active_ch] = mono_src[i]
                self._scan_counter = (self._scan_counter + frames) % (step_samples * 8)

            else:
                # 2) 通常 7ch 空間パンニング + ディレイライン + 空気吸収 + 8ch 同期信号
                any_solo = any(sp.solo for sp in self.config.speakers)
                src_x = self.config.source_x
                src_y = self.config.source_y
                rolloff = self.config.rolloff_factor
                air_abs = self.config.air_absorption

                # リングバッファへ原音を書き込み
                w_idx = self._delay_write_idx
                buf_len = self._max_delay_samples

                for sp in self.config.speakers:
                    ch = sp.ch_index
                    if sp.mute or (any_solo and not sp.solo):
                        continue

                    # 音源からスピーカーまでの距離によるパンニングゲイン
                    dist = max(0.3, math.hypot(src_x - sp.x, src_y - sp.y))
                    spatial_gain = 1.0 / (dist ** rolloff)
                    # Sub(ch4)は距離減衰を緩やかにして低域の均一性を確保
                    if ch == 3:
                        spatial_gain = 0.65 / (dist ** (rolloff * 0.4))

                    trim_lin = 10.0 ** (sp.trim_db / 20.0)
                    total_gain = min(1.5, spatial_gain * trim_lin)

                    # ディレイサンプル数算出
                    delay_samples = int(np.clip((sp.delay_ms / 1000.0) * self.sample_rate, 0, buf_len - frames - 1))

                    # リングバッファ書き込み & 遅延読み出し
                    indices_w = (w_idx + np.arange(frames)) % buf_len
                    self._delay_buffer[ch, indices_w] = mono_src * total_gain

                    indices_r = (w_idx - delay_samples + np.arange(frames)) % buf_len
                    ch_sig = self._delay_buffer[ch, indices_r]

                    # 距離に応じた簡易空気吸収フィルタ (1次IIRローパス)
                    if air_abs > 0.01:
                        alpha = float(np.clip(1.0 / (1.0 + air_abs * dist * 0.12), 0.15, 1.0))
                        z = self._lpf_states[ch]
                        # 高速ベクトル化フィルタ
                        b = [alpha]
                        a = [1.0, -(1.0 - alpha)]
                        ch_sig, zf = signal.lfilter(b, a, ch_sig, zi=[z * (1.0 - alpha)])
                        self._lpf_states[ch] = float(zf[0]) / max(1e-6, (1.0 - alpha))

                    bus8[:, ch] = ch_sig

                self._delay_write_idx = (w_idx + frames) % buf_len

                # 8ch 同期信号
                bus8[:, 7] = self._generate_sync_channel(frames)

            # ピークレベル更新（メーター表示用）
            current_peaks = np.max(np.abs(bus8), axis=0)
            self.peak_levels = np.maximum(current_peaks, self.peak_levels * 0.75)

            # 出力デバイスへのマッピング
            if self.active_channels == 8:
                np.clip(bus8, -0.98, 0.98, out=outdata)
            elif self.active_channels == 2:
                # 2chデバイス選択時は 7ch をステレオへ安全にダウンミックスして出力
                left = (
                    bus8[:, 0]
                    + 0.707 * bus8[:, 2]
                    + 0.5 * bus8[:, 3]
                    + 0.85 * bus8[:, 4]
                    + 0.6 * bus8[:, 6]
                )
                right = (
                    bus8[:, 1]
                    + 0.707 * bus8[:, 2]
                    + 0.5 * bus8[:, 3]
                    + 0.85 * bus8[:, 5]
                    + 0.6 * bus8[:, 6]
                )
                # ch8単発テスト時は2chでも確認できるよう両chに出力
                if self.single_ch_test == 7:
                    left += bus8[:, 7]
                    right += bus8[:, 7]
                outdata[:, 0] = np.clip(left, -0.98, 0.98)
                outdata[:, 1] = np.clip(right, -0.98, 0.98)
            else:
                outdata[:, 0] = np.clip(np.mean(bus8[:, :7], axis=1), -0.98, 0.98)


# ==============================================================================
# メイン デスクトップ GUI アプリケーション (CustomTkinter)
# ==============================================================================
class ImmersiveAudioApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("小劇場イマーシブ音響システム (7ch Surround + 8ch Sync Ref)")
        self.geometry("1280x820")
        self.minsize(1120, 740)

        self.config_data = TheaterConfig()
        self.engine = ImmersiveAudioEngine(self.config_data, on_status_callback=self.set_status)

        # ドラッグ状態管理
        self._drag_target: Optional[Tuple[str, int]] = None  # ("source", 0), ("listener", 0), ("speaker", ch_idx)
        self._canvas_metrics = {"scale": 30.0, "ox": 50.0, "oy": 30.0}

        # UI構築
        self._build_layout()
        self._refresh_devices(auto_start=True)

        # 定期UI更新ループ (レベルメーター & 座標情報)
        self.after(40, self._ui_tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # --------------------------------------------------------------------------
    # UI レイアウト構築
    # --------------------------------------------------------------------------
    def _build_layout(self):
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)

        # === 左ペイン: デバイス設定 + 2D舞台マップ + 8chレベルメーター ===
        left_frame = ctk.CTkFrame(self, corner_radius=8)
        left_frame.grid(row=0, column=0, padx=(10, 5), pady=(10, 5), sticky="nsew")
        left_frame.grid_rowconfigure(1, weight=1)
        left_frame.grid_columnconfigure(0, weight=1)

        # 1) デバイス選択バー
        dev_bar = ctk.CTkFrame(left_frame, fg_color="#1e1e24")
        dev_bar.grid(row=0, column=0, padx=8, pady=(8, 4), sticky="ew")
        dev_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(dev_bar, text="出力デバイス:", font=("Yu Gothic UI", 12, "bold")).grid(
            row=0, column=0, padx=(10, 6), pady=8
        )
        self.device_var = ctk.StringVar(value="デバイス検索中...")
        self.device_combo = ctk.CTkComboBox(
            dev_bar, variable=self.device_var, command=self._on_device_selected, width=420
        )
        self.device_combo.grid(row=0, column=1, padx=4, pady=8, sticky="ew")

        ctk.CTkButton(dev_bar, text="再読込", width=70, command=lambda: self._refresh_devices(True)).grid(
            row=0, column=2, padx=(4, 10), pady=8
        )

        # 2) 2D 舞台・客席空間キャンバス
        canvas_container = ctk.CTkFrame(left_frame, fg_color="#121318")
        canvas_container.grid(row=1, column=0, padx=8, pady=4, sticky="nsew")
        canvas_container.grid_rowconfigure(0, weight=1)
        canvas_container.grid_columnconfigure(0, weight=1)

        self.stage_canvas = tk.Canvas(
            canvas_container, bg="#121318", highlightthickness=0, cursor="hand2"
        )
        self.stage_canvas.grid(row=0, column=0, sticky="nsew")
        self.stage_canvas.bind("<Configure>", lambda e: self._draw_stage_map())
        self.stage_canvas.bind("<ButtonPress-1>", self._on_canvas_press)
        self.stage_canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.stage_canvas.bind("<ButtonRelease-1>", self._on_canvas_release)

        # 座標読み取りバー
        self.coord_label = ctk.CTkLabel(
            canvas_container,
            text="音源位置: X=0.0m, Y=3.0m | 赤丸(音源)・青四角(1-7ch)・緑菱形(基準点)をドラッグ移動可能",
            font=("Yu Gothic UI", 11),
            text_color="#a0aec0",
        )
        self.coord_label.grid(row=1, column=0, pady=(2, 4))

        # 3) 8ch リアルタイム出力メーター & 単発テストボタン
        meter_frame = ctk.CTkFrame(left_frame, fg_color="#1a1c23")
        meter_frame.grid(row=2, column=0, padx=8, pady=(4, 8), sticky="ew")

        ctk.CTkLabel(
            meter_frame,
            text="8ch リアルタイム出力レベル & 単発チャンネルチェック (押している間だけ該当ch出力)",
            font=("Yu Gothic UI", 11, "bold"),
            text_color="#cbd5e1",
        ).pack(anchor="w", padx=10, pady=(6, 4))

        meters_grid = ctk.CTkFrame(meter_frame, fg_color="transparent")
        meters_grid.pack(fill="x", padx=8, pady=(0, 8))

        self.meter_bars: List[ctk.CTkProgressBar] = []
        self.mute_vars: List[tk.BooleanVar] = []
        ch_labels = ["1:L", "2:R", "3:C", "4:Sub", "5:LS", "6:RS", "7:Rear", "8:Sync"]

        for i in range(8):
            meters_grid.grid_columnconfigure(i, weight=1)
            col = ctk.CTkFrame(meters_grid, fg_color="#252832", corner_radius=6)
            col.grid(row=0, column=i, padx=3, sticky="nsew")

            ctk.CTkLabel(col, text=ch_labels[i], font=("Yu Gothic UI", 11, "bold")).pack(pady=(4, 2))

            bar = ctk.CTkProgressBar(col, orientation="vertical", height=75, width=16)
            bar.set(0.0)
            bar.pack(pady=2)
            self.meter_bars.append(bar)

            btn_test = ctk.CTkButton(
                col,
                text="TEST",
                width=54,
                height=22,
                font=("Yu Gothic UI", 10, "bold"),
                fg_color="#2b6cb0",
                hover_color="#3182ce",
            )
            btn_test.pack(pady=(3, 2))
            btn_test.bind("<ButtonPress-1>", lambda e, ch=i: self._start_single_test(ch))
            btn_test.bind("<ButtonRelease-1>", lambda e: self._stop_single_test())

            if i < 7:
                m_var = tk.BooleanVar(value=False)
                self.mute_vars.append(m_var)
                chk = ctk.CTkCheckBox(
                    col,
                    text="Mute",
                    variable=m_var,
                    width=50,
                    checkbox_width=14,
                    checkbox_height=14,
                    font=("Yu Gothic UI", 10),
                    command=lambda ch=i: self._toggle_mute(ch),
                )
                chk.pack(pady=(1, 4))
            else:
                ctk.CTkLabel(col, text="REF OUT", font=("Yu Gothic UI", 9), text_color="#68d391").pack(pady=(2, 5))

        # === 右ペイン: コントロールパネル (スクロール可能) ===
        right_scroll = ctk.CTkScrollableFrame(self, corner_radius=8)
        right_scroll.grid(row=0, column=1, padx=(5, 10), pady=(10, 5), sticky="nsew")

        # --- セクション A: 再生 & テスト音源コントロール ---
        sec_play = ctk.CTkFrame(right_scroll, fg_color="#1e1e24")
        sec_play.pack(fill="x", padx=6, pady=(6, 8))

        ctk.CTkLabel(sec_play, text="1. 音源・テストジェネレーター制御", font=("Yu Gothic UI", 13, "bold")).pack(
            anchor="w", padx=10, pady=(8, 6)
        )

        play_btn_row = ctk.CTkFrame(sec_play, fg_color="transparent")
        play_btn_row.pack(fill="x", padx=10, pady=4)

        self.btn_play = ctk.CTkButton(
            play_btn_row,
            text="▶ 再生 / テスト開始",
            font=("Yu Gothic UI", 12, "bold"),
            fg_color="#2f855a",
            hover_color="#38a169",
            height=36,
            command=self._toggle_playback,
        )
        self.btn_play.pack(side="left", expand=True, fill="x", padx=(0, 4))

        self.btn_stop = ctk.CTkButton(
            play_btn_row,
            text="■ 停止",
            font=("Yu Gothic UI", 12, "bold"),
            fg_color="#9b2c2c",
            hover_color="#c53030",
            width=90,
            height=36,
            command=self._stop_playback,
        )
        self.btn_stop.pack(side="right", padx=(4, 0))

        # ソース種別選択
        self.source_mode_var = tk.StringVar(value="test")
        mode_row = ctk.CTkFrame(sec_play, fg_color="transparent")
        mode_row.pack(fill="x", padx=10, pady=(6, 2))
        ctk.CTkRadioButton(
            mode_row, text="内蔵テスト信号", variable=self.source_mode_var, value="test", command=self._sync_params
        ).pack(side="left", padx=(0, 12))
        ctk.CTkRadioButton(
            mode_row, text="音声ファイル (WAV/FLAC)", variable=self.source_mode_var, value="file", command=self._sync_params
        ).pack(side="left")

        # テスト波形タイプ
        test_row = ctk.CTkFrame(sec_play, fg_color="transparent")
        test_row.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(test_row, text="テスト波形:", width=80, anchor="w").pack(side="left")
        self.test_type_var = tk.StringVar(value="Pink Noise (空間定位確認)")
        self.test_combo = ctk.CTkComboBox(
            test_row,
            variable=self.test_type_var,
            values=[
                "Pink Noise (空間定位確認)",
                "1kHz Sine (レベル校正)",
                "Log Sweep (周波数特性)",
                "Auto Ch Scan (1→8ch自動巡回)",
            ],
            command=lambda _: self._sync_params(),
        )
        self.test_combo.pack(side="left", fill="x", expand=True)

        # ファイル選択行
        file_row = ctk.CTkFrame(sec_play, fg_color="transparent")
        file_row.pack(fill="x", padx=10, pady=4)
        ctk.CTkButton(file_row, text="音源ファイル選択...", width=130, command=self._choose_audio_file).pack(side="left")
        self.file_label = ctk.CTkLabel(file_row, text="未選択", text_color="#a0aec0", anchor="w")
        self.file_label.pack(side="left", padx=8, fill="x", expand=True)

        # マスターボリューム
        vol_row = ctk.CTkFrame(sec_play, fg_color="transparent")
        vol_row.pack(fill="x", padx=10, pady=(4, 10))
        self.master_vol_label = ctk.CTkLabel(vol_row, text="マスター出力: -6.0 dB", width=135, anchor="w")
        self.master_vol_label.pack(side="left")
        self.master_slider = ctk.CTkSlider(
            vol_row, from_=-40.0, to=6.0, number_of_steps=92, command=self._on_master_vol_change
        )
        self.master_slider.set(-6.0)
        self.master_slider.pack(side="left", fill="x", expand=True)

        # --- セクション B: 8ch 同期リファレンス信号設定 ---
        sec_sync = ctk.CTkFrame(right_scroll, fg_color="#1e1e24")
        sec_sync.pack(fill="x", padx=6, pady=6)

        ctk.CTkLabel(sec_sync, text="2. 8ch 同期リファレンス出力 (Sync Ref)", font=("Yu Gothic UI", 13, "bold")).pack(
            anchor="w", padx=10, pady=(8, 4)
        )

        sync_mode_row = ctk.CTkFrame(sec_sync, fg_color="transparent")
        sync_mode_row.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(sync_mode_row, text="同期信号:", width=80, anchor="w").pack(side="left")
        self.sync_mode_var = tk.StringVar(value="Sync Pulse (1Hz クリック)")
        ctk.CTkComboBox(
            sync_mode_row,
            variable=self.sync_mode_var,
            values=[
                "Sync Pulse (1Hz クリック)",
                "Pilot Tone (1kHz 連続基準)",
                "Trigger Burst (30fps 同期パルス)",
                "Off (無音)",
            ],
            command=lambda _: self._sync_params(),
        ).pack(side="left", fill="x", expand=True)

        sync_vol_row = ctk.CTkFrame(sec_sync, fg_color="transparent")
        sync_vol_row.pack(fill="x", padx=10, pady=(4, 10))
        self.sync_vol_label = ctk.CTkLabel(sync_vol_row, text="8ch 出力レベル: -6.0 dB", width=135, anchor="w")
        self.sync_vol_label.pack(side="left")
        self.sync_slider = ctk.CTkSlider(
            sync_vol_row, from_=-40.0, to=0.0, number_of_steps=80, command=self._on_sync_vol_change
        )
        self.sync_slider.set(-6.0)
        self.sync_slider.pack(side="left", fill="x", expand=True)

        # --- セクション C: 劇場物理音響・ディレイ自動キャリブレーション ---
        sec_calib = ctk.CTkFrame(right_scroll, fg_color="#1e1e24")
        sec_calib.pack(fill="x", padx=6, pady=6)

        ctk.CTkLabel(sec_calib, text="3. 空間物理パラメータ & 自動ディレイ補正", font=("Yu Gothic UI", 13, "bold")).pack(
            anchor="w", padx=10, pady=(8, 4)
        )

        dim_row = ctk.CTkFrame(sec_calib, fg_color="transparent")
        dim_row.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(dim_row, text="幅[m]:").pack(side="left")
        self.width_entry = ctk.CTkEntry(dim_row, width=52)
        self.width_entry.insert(0, "12.0")
        self.width_entry.pack(side="left", padx=(4, 10))

        ctk.CTkLabel(dim_row, text="奥行[m]:").pack(side="left")
        self.depth_entry = ctk.CTkEntry(dim_row, width=52)
        self.depth_entry.insert(0, "16.0")
        self.depth_entry.pack(side="left", padx=(4, 10))

        ctk.CTkLabel(dim_row, text="室温[℃]:").pack(side="left")
        self.temp_entry = ctk.CTkEntry(dim_row, width=48)
        self.temp_entry.insert(0, "20.0")
        self.temp_entry.pack(side="left", padx=(4, 6))

        ctk.CTkButton(dim_row, text="寸法適用", width=68, command=self._apply_room_dims).pack(side="right")

        # 距離減衰・空気吸収スライダー
        roll_row = ctk.CTkFrame(sec_calib, fg_color="transparent")
        roll_row.pack(fill="x", padx=10, pady=3)
        self.rolloff_label = ctk.CTkLabel(roll_row, text="距離減衰係数: 1.20", width=135, anchor="w")
        self.rolloff_label.pack(side="left")
        self.rolloff_slider = ctk.CTkSlider(
            roll_row, from_=0.4, to=2.5, number_of_steps=42, command=self._on_acoustic_slider
        )
        self.rolloff_slider.set(1.2)
        self.rolloff_slider.pack(side="left", fill="x", expand=True)

        air_row = ctk.CTkFrame(sec_calib, fg_color="transparent")
        air_row.pack(fill="x", padx=10, pady=3)
        self.air_label = ctk.CTkLabel(air_row, text="空気吸収減衰: 0.35", width=135, anchor="w")
        self.air_label.pack(side="left")
        self.air_slider = ctk.CTkSlider(
            air_row, from_=0.0, to=1.0, number_of_steps=50, command=self._on_acoustic_slider
        )
        self.air_slider.set(0.35)
        self.air_slider.pack(side="left", fill="x", expand=True)

        # 自動補正ボタン & プリセット保存/読込
        calib_btn_row = ctk.CTkFrame(sec_calib, fg_color="transparent")
        calib_btn_row.pack(fill="x", padx=10, pady=(6, 4))
        ctk.CTkButton(
            calib_btn_row,
            text="基準点からディレイ＆ゲインを自動補正",
            fg_color="#2b6cb0",
            hover_color="#3182ce",
            command=self._run_auto_calibration,
        ).pack(fill="x")

        # 各chの補正値一覧テキスト表示
        self.align_textbox = ctk.CTkTextbox(sec_calib, height=130, font=("Consolas", 11))
        self.align_textbox.pack(fill="x", padx=10, pady=(4, 6))
        self._update_alignment_display()

        preset_row = ctk.CTkFrame(sec_calib, fg_color="transparent")
        preset_row.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(preset_row, text="設定保存 (JSON)", width=140, command=self._save_preset).pack(
            side="left", expand=True, fill="x", padx=(0, 4)
        )
        ctk.CTkButton(preset_row, text="設定読込 (JSON)", width=140, command=self._load_preset).pack(
            side="right", expand=True, fill="x", padx=(4, 0)
        )

        # === 最下部ステータスバー ===
        status_bar = ctk.CTkFrame(self, height=28, corner_radius=0, fg_color="#111317")
        status_bar.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.status_label = ctk.CTkLabel(
            status_bar, text="初期化完了", font=("Yu Gothic UI", 11), text_color="#68d391", anchor="w"
        )
        self.status_label.pack(fill="x", padx=12, pady=3)

    # --------------------------------------------------------------------------
    # デバイス制御・再生アクション
    # --------------------------------------------------------------------------
    def set_status(self, msg: str, is_error: bool = False):
        def _update():
            self.status_label.configure(
                text=msg, text_color="#fc8181" if is_error else "#68d391"
            )
        self.after(0, _update)

    def _refresh_devices(self, auto_start: bool = False):
        self.device_list = ImmersiveAudioEngine.list_output_devices()
        if not self.device_list:
            self.device_combo.configure(values=["出力デバイスが見つかりません"])
            self.set_status("エラー: 利用可能なオーディオ出力デバイスがありません。", is_error=True)
            return

        labels = [item[1] for item in self.device_list]
        self.device_combo.configure(values=labels)

        # 8ch以上のデバイス（GIGAPORT eX等）があれば優先選択、なければ既定デバイス
        selected_idx = 0
        for i, (dev_id, _, max_ch) in enumerate(self.device_list):
            if max_ch >= 8:
                selected_idx = i
                break
        else:
            default_out = sd.default.device[1]
            for i, (dev_id, _, _) in enumerate(self.device_list):
                if dev_id == default_out:
                    selected_idx = i
                    break

        self.device_combo.set(labels[selected_idx])
        if auto_start:
            self.engine.start_stream(self.device_list[selected_idx][0])

    def _on_device_selected(self, choice: str):
        for dev_id, label, _ in self.device_list:
            if label == choice:
                self.engine.start_stream(dev_id)
                break

    def _toggle_playback(self):
        if not self.engine.is_running:
            self._on_device_selected(self.device_var.get())
        with self.engine.lock:
            self.engine.is_playing = not self.engine.is_playing
            playing = self.engine.is_playing

        if playing:
            self.btn_play.configure(text="❚❚ 一時停止", fg_color="#d69e2e", hover_color="#b7791f")
        else:
            self.btn_play.configure(text="▶ 再生 / テスト開始", fg_color="#2f855a", hover_color="#38a169")

    def _stop_playback(self):
        with self.engine.lock:
            self.engine.is_playing = False
            self.engine.file_pos = 0
            self.engine._scan_counter = 0
        self.btn_play.configure(text="▶ 再生 / テスト開始", fg_color="#2f855a", hover_color="#38a169")

    def _start_single_test(self, ch_idx: int):
        if not self.engine.is_running:
            self._on_device_selected(self.device_var.get())
        with self.engine.lock:
            self._was_playing_before_single = self.engine.is_playing
            self.engine.single_ch_test = ch_idx
            self.engine.is_playing = True

    def _stop_single_test(self):
        with self.engine.lock:
            self.engine.single_ch_test = None
            if not getattr(self, "_was_playing_before_single", False):
                self.engine.is_playing = False

    def _toggle_mute(self, ch_idx: int):
        with self.engine.lock:
            self.config_data.speakers[ch_idx].mute = self.mute_vars[ch_idx].get()

    def _choose_audio_file(self):
        path = filedialog.askopenfilename(
            title="再生する音源ファイルを選択",
            filetypes=[("Audio Files", "*.wav *.flac *.ogg *.aiff"), ("All Files", "*.*")],
        )
        if path:
            if self.engine.load_audio_file(path):
                self.source_mode_var.set("file")
                self.file_label.configure(text=os.path.basename(path), text_color="#e2e8f0")

    def _sync_params(self):
        test_map = {
            "Pink Noise (空間定位確認)": "pink",
            "1kHz Sine (レベル校正)": "sine",
            "Log Sweep (周波数特性)": "sweep",
            "Auto Ch Scan (1→8ch自動巡回)": "scan",
        }
        sync_map = {
            "Sync Pulse (1Hz クリック)": "pulse",
            "Pilot Tone (1kHz 連続基準)": "pilot",
            "Trigger Burst (30fps 同期パルス)": "trigger",
            "Off (無音)": "off",
        }
        with self.engine.lock:
            self.engine.source_mode = self.source_mode_var.get()
            self.engine.test_type = test_map.get(self.test_type_var.get(), "pink")
            self.engine.sync_mode = sync_map.get(self.sync_mode_var.get(), "pulse")

    def _on_master_vol_change(self, val: float):
        self.master_vol_label.configure(text=f"マスター出力: {val:.1f} dB")
        with self.engine.lock:
            self.engine.master_gain_db = float(val)

    def _on_sync_vol_change(self, val: float):
        self.sync_vol_label.configure(text=f"8ch 出力レベル: {val:.1f} dB")
        with self.engine.lock:
            self.engine.sync_gain_db = float(val)

    def _on_acoustic_slider(self, _=None):
        r = self.rolloff_slider.get()
        a = self.air_slider.get()
        self.rolloff_label.configure(text=f"距離減衰係数: {r:.2f}")
        self.air_label.configure(text=f"空気吸収減衰: {a:.2f}")
        with self.engine.lock:
            self.config_data.rolloff_factor = float(r)
            self.config_data.air_absorption = float(a)

    # --------------------------------------------------------------------------
    # 空間キャリブレーション & プリセット
    # --------------------------------------------------------------------------
    def _apply_room_dims(self):
        try:
            w = float(np.clip(float(self.width_entry.get()), 3.0, 50.0))
            d = float(np.clip(float(self.depth_entry.get()), 4.0, 60.0))
            t = float(np.clip(float(self.temp_entry.get()), -10.0, 45.0))
            with self.engine.lock:
                self.config_data.room_width = w
                self.config_data.room_depth = d
                self.config_data.temperature_c = t
            self._draw_stage_map()
            self._update_alignment_display()
            self.set_status(f"空間寸法を更新: 幅{w}m × 奥行{d}m (室温{t}℃ / 音速{MeasurementEngine.speed_of_sound(t):.1f}m/s)")
        except ValueError:
            self.set_status("数値入力エラー: 幅・奥行・室温には半角数値を入力してください。", is_error=True)

    def _run_auto_calibration(self):
        align = MeasurementEngine.calculate_alignment(self.config_data)
        with self.engine.lock:
            for sp in self.config_data.speakers:
                _, delay_ms, gain_db = align[sp.ch_index]
                sp.delay_ms = delay_ms
                sp.trim_db = gain_db
        self._update_alignment_display()
        self.set_status("基準リスニングポイントに基づき1-7chのディレイとゲイン補正を自動適用しました。")

    def _update_alignment_display(self):
        align = MeasurementEngine.calculate_alignment(self.config_data)
        lines = ["CH | 距離[m] | Delay[ms] | Gain[dB]"]
        lines.append("-" * 39)
        for sp in self.config_data.speakers:
            dist, _, _ = align[sp.ch_index]
            lines.append(
                f"{sp.ch_index+1}ch|  {dist:5.2f}  |   {sp.delay_ms:6.2f}  |  {sp.trim_db:+6.2f}"
            )
        self.align_textbox.configure(state="normal")
        self.align_textbox.delete("1.0", "end")
        self.align_textbox.insert("1.0", "\n".join(lines))
        self.align_textbox.configure(state="disabled")

    def _save_preset(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON Preset", "*.json")],
            initialfile="theater_preset.json",
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(asdict(self.config_data), f, ensure_ascii=False, indent=2)
            self.set_status(f"プリセットを保存しました: {os.path.basename(path)}")

    def _load_preset(self):
        path = filedialog.askopenfilename(filetypes=[("JSON Preset", "*.json")])
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                speakers = [SpeakerChannel(**s) for s in raw.pop("speakers")]
                new_cfg = TheaterConfig(**raw, speakers=speakers)
                with self.engine.lock:
                    self.config_data = new_cfg
                    self.engine.config = new_cfg
                self.width_entry.delete(0, "end")
                self.width_entry.insert(0, str(new_cfg.room_width))
                self.depth_entry.delete(0, "end")
                self.depth_entry.insert(0, str(new_cfg.room_depth))
                self.temp_entry.delete(0, "end")
                self.temp_entry.insert(0, str(new_cfg.temperature_c))
                self._draw_stage_map()
                self._update_alignment_display()
                self.set_status(f"プリセットを読み込みました: {os.path.basename(path)}")
            except Exception as e:
                self.set_status(f"プリセット読込失敗: {e}", is_error=True)

    # --------------------------------------------------------------------------
    # 2D 舞台・客席キャンバス描画 & ドラッグ操作
    # --------------------------------------------------------------------------
    def _world_to_canvas(self, wx: float, wy: float) -> Tuple[float, float]:
        m = self._canvas_metrics
        cx = m["ox"] + (wx + self.config_data.room_width / 2.0) * m["scale"]
        cy = m["oy"] + wy * m["scale"]
        return cx, cy

    def _canvas_to_world(self, cx: float, cy: float) -> Tuple[float, float]:
        m = self._canvas_metrics
        wx = ((cx - m["ox"]) / m["scale"]) - (self.config_data.room_width / 2.0)
        wy = (cy - m["oy"]) / m["scale"]
        hw = self.config_data.room_width / 2.0
        wx = float(np.clip(wx, -hw, hw))
        wy = float(np.clip(wy, 0.0, self.config_data.room_depth))
        return wx, wy

    def _draw_stage_map(self):
        c = self.stage_canvas
        c.delete("all")
        cw = max(200, c.winfo_width())
        ch = max(200, c.winfo_height())

        pad = 36.0
        rw = self.config_data.room_width
        rd = self.config_data.room_depth
        scale = min((cw - pad * 2) / rw, (ch - pad * 2) / rd)
        ox = (cw - rw * scale) / 2.0
        oy = (ch - rd * scale) / 2.0
        self._canvas_metrics = {"scale": scale, "ox": ox, "oy": oy}

        # 部屋外枠
        x0, y0 = ox, oy
        x1, y1 = ox + rw * scale, oy + rd * scale
        c.create_rectangle(x0, y0, x1, y1, fill="#181b22", outline="#4a5568", width=2)

        # 舞台エリア (奥行き30%をステージとして色分け)
        stage_y = oy + (rd * 0.30) * scale
        c.create_rectangle(x0, y0, x1, stage_y, fill="#22202e", outline="")
        c.create_line(x0, stage_y, x1, stage_y, fill="#805ad5", dash=(4, 4), width=1.5)
        c.create_text(x0 + 42, y0 + 14, text="STAGE (舞台)", fill="#b794f4", font=("Yu Gothic UI", 10, "bold"))
        c.create_text(x0 + 48, stage_y + 14, text="AUDIENCE (客席)", fill="#63b3ed", font=("Yu Gothic UI", 10, "bold"))

        # 1m グリッド線
        for gx in range(int(-rw // 2), int(rw // 2) + 1):
            px, _ = self._world_to_canvas(gx, 0)
            c.create_line(px, y0, px, y1, fill="#252934", width=1)
        for gy in range(0, int(rd) + 1):
            _, py = self._world_to_canvas(0, gy)
            c.create_line(x0, py, x1, py, fill="#252934", width=1)

        # 音源と各スピーカーを結ぶエネルギーライン
        sx, sy = self._world_to_canvas(self.config_data.source_x, self.config_data.source_y)
        for sp in self.config_data.speakers:
            spx, spy = self._world_to_canvas(sp.x, sp.y)
            dist = max(0.3, math.hypot(self.config_data.source_x - sp.x, self.config_data.source_y - sp.y))
            intensity = min(1.0, 2.2 / dist)
            line_w = 1.0 + intensity * 2.5
            color = "#2b6cb0" if not sp.mute else "#4a5568"
            c.create_line(sx, sy, spx, spy, fill=color, width=line_w)

        # リスニング基準点 (緑の菱形)
        lx, ly = self._world_to_canvas(self.config_data.listener_x, self.config_data.listener_y)
        c.create_polygon(lx, ly - 9, lx + 9, ly, lx, ly + 9, lx - 9, ly, fill="#48bb78", outline="#ffffff", width=1.5)
        c.create_text(lx, ly + 17, text="基準点", fill="#9ae6b4", font=("Yu Gothic UI", 9, "bold"))

        # スピーカー 1-7ch (青い四角)
        for sp in self.config_data.speakers:
            spx, spy = self._world_to_canvas(sp.x, sp.y)
            fill_col = "#3182ce" if not sp.mute else "#718096"
            c.create_rectangle(spx - 10, spy - 10, spx + 10, spy + 10, fill=fill_col, outline="#ebf8ff", width=1.5)
            c.create_text(spx, spy, text=str(sp.ch_index + 1), fill="white", font=("Yu Gothic UI", 9, "bold"))
            c.create_text(spx, spy - 17, text=sp.name.split(":")[1].strip(), fill="#bee3f8", font=("Yu Gothic UI", 9))

        # 音源オブジェクト (赤い二重円)
        c.create_oval(sx - 18, sy - 18, sx + 18, sy + 18, outline="#fc8181", width=1.5, dash=(2, 2))
        c.create_oval(sx - 11, sy - 11, sx + 11, sy + 11, fill="#e53e3e", outline="#fff5f5", width=2)
        c.create_text(sx, sy - 23, text="SOUND SOURCE", fill="#feb2b2", font=("Yu Gothic UI", 9, "bold"))

    def _on_canvas_press(self, event):
        # クリック位置に最も近いドラッグ対象を判定 (音源 > 基準点 > スピーカー)
        sx, sy = self._world_to_canvas(self.config_data.source_x, self.config_data.source_y)
        if math.hypot(event.x - sx, event.y - sy) <= 22:
            self._drag_target = ("source", 0)
            return

        lx, ly = self._world_to_canvas(self.config_data.listener_x, self.config_data.listener_y)
        if math.hypot(event.x - lx, event.y - ly) <= 18:
            self._drag_target = ("listener", 0)
            return

        for sp in self.config_data.speakers:
            spx, spy = self._world_to_canvas(sp.x, sp.y)
            if math.hypot(event.x - spx, event.y - spy) <= 18:
                self._drag_target = ("speaker", sp.ch_index)
                return

    def _on_canvas_drag(self, event):
        if not self._drag_target:
            return
        wx, wy = self._canvas_to_world(event.x, event.y)
        kind, idx = self._drag_target

        with self.engine.lock:
            if kind == "source":
                self.config_data.source_x = wx
                self.config_data.source_y = wy
            elif kind == "listener":
                self.config_data.listener_x = wx
                self.config_data.listener_y = wy
            elif kind == "speaker":
                self.config_data.speakers[idx].x = wx
                self.config_data.speakers[idx].y = wy

        self.coord_label.configure(
            text=f"音源位置: X={self.config_data.source_x:+.1f}m, Y={self.config_data.source_y:.1f}m | "
                 f"基準点: X={self.config_data.listener_x:+.1f}m, Y={self.config_data.listener_y:.1f}m"
        )
        self._draw_stage_map()
        if kind in ("listener", "speaker"):
            self._update_alignment_display()

    def _on_canvas_release(self, _event):
        self._drag_target = None

    # --------------------------------------------------------------------------
    # 定期 UI 更新 & 終了処理
    # --------------------------------------------------------------------------
    def _ui_tick(self):
        peaks = self.engine.peak_levels
        for i in range(8):
            # 対数スケール風に見やすく変換
            val = float(np.clip(peaks[i] ** 0.55, 0.0, 1.0))
            self.meter_bars[i].set(val)
        self.after(40, self._ui_tick)

    def _on_close(self):
        self.engine.stop_stream()
        self.destroy()


if __name__ == "__main__":
    app = ImmersiveAudioApp()
    app.mainloop()