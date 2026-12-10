// Device round-trip latency over a physical cable: output -> cable -> input.
//
// One duplex PortAudio stream plays a 20 ms linear chirp (500-6000 Hz) on output
// channel 0 every --interval-ms and records one input channel. Output and input
// sample indices come from the same callback sequence, so
//   round trip = (input index where the chirp arrives) - (output index it was written at)
// covers DAC, cable, ADC, driver/host buffers and the callback buffers in both
// directions. It is what an in-callback passthrough adds; a processor's own
// fixed delay (P3 delay_frames, P2 code latency) adds on top of it.
//
// Chirp only on output channel 0: a stereo 3.5 mm -> TRS cable into a balanced
// input puts L on hot and R on cold, so the same signal on both would cancel.

#include <portaudio.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace {

constexpr double kPi = 3.14159265358979323846;

struct Options {
    int device = -1;
    double sample_rate = 48000.0;
    unsigned long frames = 128;
    int in_channel = 0;
    int trials = 20;
    double interval_ms = 500.0;
    double level_dbfs = -18.0;
    double search_ms = 200.0;
    double suggested_ms = 1.0; // as the live apps; <0: PortAudio defaultLow*Latency
};

struct State {
    std::vector<float> chirp;
    std::vector<float> recorded;   // input channel, preallocated
    std::vector<long> emitted;     // output index of each chirp start
    long interval = 0, first = 0, total = 0;
    int in_channels = 1, out_channels = 1, in_channel = 0;
    std::atomic<long> cursor{0};
    std::atomic<long> status_flags{0};
};

int callback(const void* in, void* out, unsigned long frames, const PaStreamCallbackTimeInfo*,
             PaStreamCallbackFlags flags, void* user) {
    auto& s = *static_cast<State*>(user);
    if (flags) s.status_flags.fetch_or(static_cast<long>(flags), std::memory_order_relaxed);
    const long base = s.cursor.load(std::memory_order_relaxed);
    auto* o = static_cast<float*>(out);
    const auto* x = static_cast<const float*>(in);
    const long n_chirp = static_cast<long>(s.chirp.size());
    for (unsigned long f = 0; f < frames; ++f) {
        const long n = base + static_cast<long>(f);
        float y = 0.0F;
        if (n >= s.first) {
            const long k = (n - s.first) % s.interval;
            const long trial = (n - s.first) / s.interval;
            if (trial < static_cast<long>(s.emitted.size()) && k < n_chirp) y = s.chirp[k];
        }
        for (int c = 0; c < s.out_channels; ++c) o[f * s.out_channels + c] = (c == 0) ? y : 0.0F;
        if (n < s.total) s.recorded[n] = x ? x[f * s.in_channels + s.in_channel] : 0.0F;
    }
    s.cursor.store(base + static_cast<long>(frames), std::memory_order_relaxed);
    return base + static_cast<long>(frames) >= s.total ? paComplete : paContinue;
}

[[noreturn]] void usage(int code) {
    std::fprintf(code ? stderr : stdout,
        "loopback_latency: device round trip over a cable (output ch 1 -> input)\n"
        "  --list                 list devices and exit\n"
        "  --device N             duplex device index (required)\n"
        "  --frames N             frames per callback (default 128)\n"
        "  --in-channel N         input channel, 1-based (default 1)\n"
        "  --trials N             chirps (default 20)\n"
        "  --interval-ms X        chirp spacing (default 500)\n"
        "  --level-dbfs X         chirp peak (default -18)\n"
        "  --sample-rate HZ       (default 48000)\n"
        "  --suggested-ms X       PortAudio suggested latency, both directions\n"
        "                         (default 1, as the live apps; -1 = PortAudio device default)\n");
    std::exit(code);
}

double arg_number(int& i, int argc, char** argv) {
    if (i + 1 >= argc) usage(2);
    char* end = nullptr;
    const double v = std::strtod(argv[++i], &end);
    if (!end || *end || !std::isfinite(v)) usage(2);
    return v;
}

// Whole number in [lo, hi]: checked before the cast (an out-of-range double -> int is UB).
long arg_int(int& i, int argc, char** argv, long lo, long hi) {
    const double v = arg_number(i, argc, argv);
    if (v != std::floor(v) || v < static_cast<double>(lo) || v > static_cast<double>(hi)) usage(2);
    return static_cast<long>(v);
}

void list_devices() {
    for (int i = 0; i < Pa_GetDeviceCount(); ++i) {
        const PaDeviceInfo* d = Pa_GetDeviceInfo(i);
        std::printf("%d: %s in=%d out=%d rate=%.0f\n", i, d->name, d->maxInputChannels, d->maxOutputChannels,
                    d->defaultSampleRate);
    }
}

} // namespace

int main(int argc, char** argv) {
    Options opt;
    bool list = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help") usage(0);
        else if (a == "--list") list = true;
        else if (a == "--device") opt.device = static_cast<int>(arg_int(i, argc, argv, 0, 4096));
        else if (a == "--frames") opt.frames = static_cast<unsigned long>(arg_int(i, argc, argv, 1, 4096));
        else if (a == "--in-channel") opt.in_channel = static_cast<int>(arg_int(i, argc, argv, 1, 1024)) - 1;
        else if (a == "--trials") opt.trials = static_cast<int>(arg_int(i, argc, argv, 1, 1000));
        else if (a == "--interval-ms") opt.interval_ms = arg_number(i, argc, argv);
        else if (a == "--level-dbfs") opt.level_dbfs = arg_number(i, argc, argv);
        else if (a == "--sample-rate") opt.sample_rate = arg_number(i, argc, argv);
        else if (a == "--suggested-ms") opt.suggested_ms = arg_number(i, argc, argv);
        else usage(2);
    }
    // The recording buffer is sized from these: keep it bounded (<= 1 h at <= 384 kHz).
    if (!(opt.sample_rate >= 8000.0 && opt.sample_rate <= 384000.0) ||
        1.5 + opt.trials * opt.interval_ms / 1000.0 > 3600.0 ||
        opt.suggested_ms > 1000.0 || opt.level_dbfs < -120.0) {
        usage(2);
    }
    if (Pa_Initialize() != paNoError) { std::fprintf(stderr, "Pa_Initialize failed\n"); return 1; }
    struct Term { ~Term() { Pa_Terminate(); } } term;
    if (list) { list_devices(); return 0; }
    if (opt.device < 0 || opt.device >= Pa_GetDeviceCount() || opt.frames < 1 || opt.frames > 4096 ||
        opt.trials < 1 || opt.trials > 1000 || opt.level_dbfs > -1.0 || opt.interval_ms < opt.search_ms + 30.0) {
        usage(2);
    }
    const PaDeviceInfo* dev = Pa_GetDeviceInfo(opt.device);
    if (opt.in_channel < 0 || opt.in_channel >= dev->maxInputChannels || dev->maxOutputChannels < 1) {
        std::fprintf(stderr, "device %d needs >=1 output and input channel %d\n", opt.device, opt.in_channel + 1);
        return 2;
    }

    State s;
    const double fs = opt.sample_rate;
    const long n_chirp = std::lround(0.020 * fs);
    const double amp = std::pow(10.0, opt.level_dbfs / 20.0), f0 = 500.0, f1 = 6000.0, T = 0.020;
    const long taper = std::lround(0.001 * fs);
    s.chirp.resize(n_chirp);
    for (long k = 0; k < n_chirp; ++k) {
        const double t = k / fs;
        double w = 1.0;
        if (k < taper) w = 0.5 - 0.5 * std::cos(kPi * k / taper);
        else if (k >= n_chirp - taper) w = 0.5 - 0.5 * std::cos(kPi * (n_chirp - 1 - k) / taper);
        s.chirp[k] = static_cast<float>(amp * w * std::sin(2 * kPi * (f0 * t + (f1 - f0) / (2 * T) * t * t)));
    }
    s.interval = std::lround(opt.interval_ms / 1000.0 * fs);
    s.first = std::lround(1.0 * fs); // 1 s settle before the first chirp
    s.emitted.resize(opt.trials);
    for (int t = 0; t < opt.trials; ++t) s.emitted[t] = s.first + t * s.interval;
    s.total = s.first + opt.trials * s.interval + std::lround(0.5 * fs);
    s.recorded.assign(s.total, 0.0F);
    s.in_channels = dev->maxInputChannels;
    s.out_channels = std::min(dev->maxOutputChannels, 2);
    s.in_channel = opt.in_channel;

    const double sin = opt.suggested_ms >= 0 ? opt.suggested_ms / 1000.0 : dev->defaultLowInputLatency;
    const double sout = opt.suggested_ms >= 0 ? opt.suggested_ms / 1000.0 : dev->defaultLowOutputLatency;
    PaStreamParameters ip{opt.device, s.in_channels, paFloat32, sin, nullptr};
    PaStreamParameters op{opt.device, s.out_channels, paFloat32, sout, nullptr};
    PaStream* stream = nullptr;
    PaError e = Pa_OpenStream(&stream, &ip, &op, fs, opt.frames, paClipOff, callback, &s);
    if (e != paNoError) { std::fprintf(stderr, "Pa_OpenStream: %s\n", Pa_GetErrorText(e)); return 1; }
    const PaStreamInfo* info = Pa_GetStreamInfo(stream);
    std::printf("device %d: %s | fs=%.0f frames=%lu in_ch=%d/%d\n", opt.device, dev->name, info->sampleRate,
                opt.frames, opt.in_channel + 1, s.in_channels);
    std::printf("PortAudio reported: input=%.3f ms output=%.3f ms (sum %.3f ms; estimate, not measured)\n",
                info->inputLatency * 1e3, info->outputLatency * 1e3, (info->inputLatency + info->outputLatency) * 1e3);
    if ((e = Pa_StartStream(stream)) != paNoError) { std::fprintf(stderr, "Pa_StartStream: %s\n", Pa_GetErrorText(e)); return 1; }
    while (Pa_IsStreamActive(stream) == 1) Pa_Sleep(50);
    Pa_CloseStream(stream);

    // Analysis: normalised cross-correlation of the recorded input with the chirp.
    double chirp_energy = 0;
    for (float v : s.chirp) chirp_energy += double(v) * v;
    float in_peak = 0;
    for (float v : s.recorded) in_peak = std::max(in_peak, std::fabs(v));
    const long search = std::lround(opt.search_ms / 1000.0 * fs);
    std::vector<double> lags;
    int invalid = 0;
    std::printf("trial  lag_samples  lag_ms   corr   polarity\n");
    for (int t = 0; t < opt.trials; ++t) {
        const long e0 = s.emitted[t];
        double best = 0, best_signed = 0;
        long best_lag = -1;
        for (long lag = 0; lag <= search && e0 + lag + n_chirp <= s.total; ++lag) {
            double dot = 0, en = 0;
            for (long k = 0; k < n_chirp; ++k) {
                const double x = s.recorded[e0 + lag + k];
                dot += x * s.chirp[k];
                en += x * x;
            }
            const double c = en > 0 ? dot / std::sqrt(en * chirp_energy) : 0;
            if (std::fabs(c) > best) { best = std::fabs(c); best_signed = c; best_lag = lag; }
        }
        const bool ok = best >= 0.8 && best_lag > 0 && best_lag < search;
        if (ok) lags.push_back(best_lag * 1000.0 / fs); else ++invalid;
        std::printf("%5d  %11ld  %7.3f  %5.3f  %s%s\n", t + 1, best_lag, best_lag * 1000.0 / fs, best,
                    best_signed < 0 ? "inverted" : "normal", ok ? "" : "  INVALID");
    }
    std::printf("input peak %.1f dBFS%s; stream status flags 0x%lx\n", 20 * std::log10(std::max(in_peak, 1e-9F)),
                in_peak >= 0.99F ? " (CLIPPING)" : "", s.status_flags.load());
    if (lags.empty()) {
        std::printf("no valid trial: check cable, input channel, input gain (phantom power off)\n");
        return 3;
    }
    std::sort(lags.begin(), lags.end());
    std::printf("valid %zu/%d  round trip ms: min %.3f  median %.3f  max %.3f\n", lags.size(), opt.trials,
                lags.front(), lags[lags.size() / 2], lags.back());
    return invalid ? 4 : 0;
}
