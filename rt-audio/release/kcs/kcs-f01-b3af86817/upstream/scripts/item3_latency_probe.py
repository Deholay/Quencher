"""技術驗證，非合約交付。20-click loopback measurement, not a realtime guarantee.

Playback: scheduled clicks -> processor -> device output -> physical cable ->
device input. The recorded input is NOT passed through the processor a second
time. Hardware samples include interface buffering; core delay is also declared.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
import numpy as np
from item3_rt_host import CallbackHost, PROCESSORS as HOST_PROCESSORS, parse_device, simulate

# v17 needs the bounded drain/capture contract in its dedicated probe.
PROCESSORS = tuple(p for p in HOST_PROCESSORS if p != "transient_ar_v17")


def click_train(fs):
    onsets = np.arange(1, 21, dtype=np.int64)*(fs//2)
    template = np.zeros(32, dtype=np.float32)
    template[0] = .25
    source = np.zeros(11*fs, dtype=np.float32)
    for onset in onsets:
        source[onset:onset+len(template)] = template
    return source, onsets, template


def locate_clicks(recorded, onsets, template, fs, max_lag_ms=250):
    """Integer-sample correlation peaks in disjoint 0..250 ms return windows.

    Missing/weak peaks remain null. The six-times-pre-window-RMS rule is a
    measurement validity check, not an audio quality or acceptance threshold.
    """
    maximum = round(max_lag_ms*fs/1000)
    rows = []
    for ordinal, onset in enumerate(onsets, 1):
        segment = recorded[onset:onset+maximum+len(template)].astype(np.float64)
        row = {'click': ordinal, 'source_sample': int(onset), 'delay_samples': None,
               'delay_ms': None, 'return_sample': None, 'status': 'MISSING'}
        if len(segment) < maximum+len(template):
            row['reason'] = 'recording shorter than search window'
            rows.append(row)
            continue
        correlation = np.correlate(segment, template.astype(np.float64), mode='valid')
        lag = int(np.argmax(np.abs(correlation)))
        candidate = segment[lag:lag+len(template)]
        rms = float(np.sqrt(np.mean(recorded[max(0, onset-fs//10):onset].astype(np.float64)**2)))
        peak = float(abs(correlation[lag])/np.sum(template.astype(np.float64)**2)*np.max(np.abs(template)))
        denom = float(np.linalg.norm(candidate)*np.linalg.norm(template))
        normalized = float(abs(correlation[lag])/denom) if denom else None
        row.update(peak_amplitude=peak, pre_window_rms=rms,
                   normalized_correlation=normalized, peak_to_background_rms=peak/max(rms, 1e-12))
        if peak >= max(1e-5, 6*rms):
            row.update(status='DETECTED', delay_samples=lag, delay_ms=1000*lag/fs,
                       return_sample=int(onset)+lag)
        else:
            row['reason'] = 'peak below absolute floor or six times pre-window RMS'
        rows.append(row)
    valid = [r['delay_ms'] for r in rows if r['status'] == 'DETECTED']
    complete = len(valid) == len(onsets) == 20
    return {'clicks': rows, 'detected_clicks': len(valid),
            'median_ms': float(np.median(valid)) if complete else None,
            'worst_ms': max(valid) if complete else None,
            'status': 'COMPLETE' if complete else 'INCOMPLETE_DETECTION',
            'search_window_ms': [0, max_lag_ms], 'resolution_ms': 1000/fs,
            'estimator': 'absolute cross-correlation peak; integer-sample resolution; no algorithm-delay subtraction'}


def hardware_capture(source, fs, block, processor, device):
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError('Hardware mode requires sounddevice; --loopback-sim needs only NumPy') from exc
    padded = np.pad(source, (0, (-len(source)) % block)).astype(np.float32)
    played = np.zeros_like(padded)
    recorded = np.zeros_like(padded)
    host = CallbackHost(fs, processor)
    position = 0

    def callback(indata, outdata, frames, callback_time, status):
        nonlocal position
        outdata.fill(0)
        if frames != block or position+frames > len(padded):
            host.error = 'unexpected callback frame count'
            raise sd.CallbackAbort
        try:
            recorded[position:position+frames] = indata[:, 0]
            host.callback(padded[position:position+frames, None], outdata, frames, callback_time, status)
            played[position:position+frames] = outdata[:, 0]
            position += frames
        except Exception as exc:
            host.error = str(exc)
            outdata.fill(0)
            raise sd.CallbackAbort
        if position == len(padded):
            raise sd.CallbackStop

    with sd.Stream(samplerate=fs, blocksize=block, device=parse_device(device),
                   channels=1, dtype='float32', latency='low', callback=callback) as stream:
        previous = host.counts.copy()
        deadline = time.monotonic()+len(padded)/fs+10
        while stream.active and time.monotonic() < deadline:
            time.sleep(.05)
            if host.counts != previous:
                print(json.dumps({'processor': processor, 'callback_flags': host.counts.copy()}), flush=True)
                previous = host.counts.copy()
        device_metadata = {'reported_interface_latency_seconds': list(stream.latency),
                           'device': list(stream.device), 'sounddevice': sd.__version__,
                           'portaudio': list(sd.get_portaudio_version())}
    result = host.summary()
    result.update(mode='hardware', block=block, recorded_frames=position, **device_metadata)
    if position != len(padded) and host.error is None:
        result['callback_error'] = 'capture ended early or timed out'
    return played[:len(source)], recorded[:len(source)], result


def measure(fs, block, processor, loopback_sim, delay_blocks=2, device=None, capture_dir=None):
    if processor == "transient_ar_v17":
        raise ValueError("use item3_v17_latency_probe for bounded v17 capture")
    if capture_dir is not None:
        for kind in ('source', 'played', 'recorded'):
            existing = Path(capture_dir)/f'{fs}_{processor}_{kind}.npy'
            if existing.exists():
                raise FileExistsError(f'refusing to overwrite capture: {existing}')
    source, onsets, template = click_train(fs)
    if loopback_sim:
        played, recorded, metadata = simulate(source, fs, block, processor, delay_blocks*block)
    else:
        played, recorded, metadata = hardware_capture(source, fs, block, processor, device)
    result = locate_clicks(recorded, onsets, template, fs)
    result['stream'] = metadata
    result['scope'] = '技術驗證，非合約交付'
    result['click_count'] = 20
    result['spacing_ms'] = 500
    result['array_sha256'] = {name: hashlib.sha256(a.tobytes()).hexdigest()
                              for name, a in [('source', source), ('played', played), ('recorded', recorded)]}
    if any(metadata['callback_flags'].values()) or metadata['callback_error']:
        result['status'] = 'INVALID_CALLBACK_OR_XRUN'
    result['hardware_end_to_end_ms'] = (None if loopback_sim or result['status'] != 'COMPLETE'
                                       else {'median': result['median_ms'], 'worst': result['worst_ms']})
    result['hardware_status'] = '待錄音日實測' if loopback_sim else result['status']
    if capture_dir is not None:
        capture_dir = Path(capture_dir)
        capture_dir.mkdir(parents=True, exist_ok=True)
        result['capture_paths'] = {}
        for name, a in [('source', source), ('played', played), ('recorded', recorded)]:
            path = capture_dir/f'{fs}_{processor}_{name}.npy'
            if path.exists():
                raise FileExistsError(f'refusing to overwrite capture: {path}')
            np.save(path, a, allow_pickle=False)
            result['capture_paths'][name] = str(path.resolve())
    return result


def markdown_report(runs):
    lines = ['# 迴路延遲探針：軟體模擬紀錄', '', '技術驗證，非合約交付。此頁僅為 --loopback-sim；未開音訊裝置。', '',
             '**量測目標：端到端 ≤30 ms 含介面緩衝，演算法延遲另計。實機數字：待錄音日實測。**', '',
             '每組 20 個 click，間隔 500 ms。對原始發送 click 與錄回訊號做互相關峰值定位，逐次搜尋 0–250 ms，不扣除演算法延遲。全數偵測才給整組中位／最差；缺峰記 null，callback 錯誤或任何 xrun 使該組無效。', '',
             '| fs | processor | 模型回路 ms | 演算法 ms | 重採樣群延遲 ms | 模擬中位 ms | 模擬最差 ms | 實機中位／最差 |',
             '|---:|---|---:|---:|---:|---:|---:|---|']
    for r in runs:
        s = r['stream']
        lines.append(f"| {s['device_fs']} | {s['processor']} | {s['simulated_return_delay_ms']:.6f} | {s['algorithm_latency_ms']} | {s['resampling_group_delay_ms']} | {r['median_ms']} | {r['worst_ms']} | 待錄音日實測 |")
    lines += ['', '模型回路延遲是指定的 block 數，並非音效卡延遲；上表保留所有實測模擬值，包括超過 30 ms 的結果。這只揭露所選 buffer 模型與處理路徑的加總，不是實機通過或失敗判定。', '',
              '48k 的 FIR 群延遲與 click 峰值估計分開記錄；有限頻響、訊號變形、量化、裝置時鐘與雜訊可能影響實測定位。搜尋窗之外、沒有足夠峰值或出現 xrun，皆須保留無效結果，不以零值或模擬值填入。', '',
              '| fs / processor | 每次模擬延遲 ms（click 1–20） |', '|---|---|']
    for r in runs:
        s = r['stream']
        lines.append(f"| {s['device_fs']} / {s['processor']} | "+', '.join('null' if c['delay_ms'] is None else f"{c['delay_ms']:.6f}" for c in r['clicks'])+' |')
    lines += ['', '完整未捨入值、峰值、背景 RMS、原始陣列 SHA256、AR 計數與 callback flags 見 sim_results.json。SHA 不替代已執行的逐次互相關內容核對。實際命令見 probe_commands.json；測試見 probe_tests.log。', '',
              '同機 wall-clock 含 instrumentation，非硬體 deadline、非端到端即時驗證。軟體迴路不以 wall-clock 等時驅動，callback budget 超時次數不冒充 PortAudio underrun。', '',
              '硬體模式會將處理後 click 輸出至裝置，再用同一個全雙工 Stream 錄回實體迴路；不把錄回音訊再處理一次。請用輸出至輸入的實體迴路接線與適當電平，`--capture-dir` 指向新目錄以保留 source／played／recorded 的 float32 NPY，既有錄音不覆寫。', '',
              '```bash', 'python scripts/item3_latency_probe.py --loopback-sim --fs 16000 --block 128 --output /tmp/probe16.json',
              'python scripts/item3_latency_probe.py --loopback-sim --fs 48000 --block 128 --output /tmp/probe48.json',
              '# 錄音日才執行（需 sounddevice / PortAudio）：',
              'python scripts/item3_latency_probe.py --device DEVICE --fs 48000 --block 128 --capture-dir /path/new_session --output /path/new_session/probe.json', '```', '']
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--device')
    ap.add_argument('--fs', type=int, choices=(16000, 48000), default=16000)
    ap.add_argument('--block', type=int, default=128)
    ap.add_argument('--processor', choices=('all',)+PROCESSORS, default='all')
    ap.add_argument('--loopback-sim', action='store_true')
    ap.add_argument('--sim-delay-blocks', type=int, default=2)
    ap.add_argument('--capture-dir', type=Path)
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    if args.block <= 0 or args.sim_delay_blocks < 0:
        ap.error('positive block and nonnegative delay required')
    if not args.loopback_sim and args.capture_dir is None:
        ap.error('hardware mode requires --capture-dir for raw recordings')
    names = PROCESSORS if args.processor == 'all' else (args.processor,)
    runs = [measure(args.fs, args.block, name, args.loopback_sim, args.sim_delay_blocks,
                    args.device, args.capture_dir) for name in names]
    result = {'scope': '技術驗證，非合約交付', 'mode': 'loopback-sim' if args.loopback_sim else 'hardware', 'runs': runs}
    text = json.dumps(result, indent=2, ensure_ascii=False)+'\n'
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    if any(r['status'] != 'COMPLETE' for r in runs):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
