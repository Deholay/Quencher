// Live level meter for the console waveform: peak of the microphone input and of the
// processed output per 20 ms window. The audio thread fills windows; the main thread
// prints the finished ones as "level <input dBFS> <output dBFS>" lines.
#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <ostream>

namespace rt_audio_apps {

class LevelMeter {
public:
    explicit LevelMeter(double sample_rate, double window_ms = 20.0)
        : window_frames_(static_cast<std::uint32_t>(std::max(1.0, sample_rate * window_ms / 1000.0))) {}

    // Audio thread. Null input counts as silence.
    void observe(const float* input, const float* output, std::uint32_t frames,
                 std::uint32_t channels) noexcept {
        for (std::uint32_t f = 0; f < frames; ++f) {
            for (std::uint32_t c = 0; c < channels; ++c) {
                const std::size_t i = static_cast<std::size_t>(f) * channels + c;
                if (input != nullptr) in_peak_ = std::max(in_peak_, std::fabs(input[i]));
                out_peak_ = std::max(out_peak_, std::fabs(output[i]));
            }
            if (++fill_ < window_frames_) continue;
            const auto n = written_.load(std::memory_order_relaxed);
            ring_[n % ring_.size()] = {in_peak_, out_peak_};
            written_.store(n + 1, std::memory_order_release);
            in_peak_ = out_peak_ = 0.0F;
            fill_ = 0;
        }
    }

    // Main thread. Windows the reader fell more than a ring behind on are skipped.
    void print(std::ostream& out) {
        const auto n = written_.load(std::memory_order_acquire);
        if (n - read_ > ring_.size() / 2) read_ = n - ring_.size() / 2;
        char line[48];
        for (; read_ < n; ++read_) {
            const auto [in, o] = ring_[read_ % ring_.size()];
            std::snprintf(line, sizeof line, "level %.1f %.1f\n", db(in), db(o));
            out << line;
        }
    }

private:
    struct Window {
        float input, output;
    };
    static double db(float peak) noexcept { return std::max(-100.0, 20.0 * std::log10(std::max(peak, 1e-6F))); }

    std::uint32_t window_frames_;
    std::uint32_t fill_ = 0;
    float in_peak_ = 0.0F, out_peak_ = 0.0F;
    std::array<Window, 256> ring_{};
    std::atomic<std::uint64_t> written_{0};
    std::uint64_t read_ = 0;
};

} // namespace rt_audio_apps
