#pragma once

// KCS f01 (b3af868170) on the 48 kHz transport KCS uses for it:
//   upstream/cpp/core.{hpp,cpp}             Core16k, compiled as is (KCS C++ port)
//   upstream/scripts/item3_v23_stream.py    V23Stream48k._through/_expand (F01Stream48k MRO)
//   upstream/scripts/item3_rt_host.py       CausalFIR, rate_taps
// Same FIR and global phase as the v23 release; only the 16 kHz core differs.
// No allocation after construction; reset() restores a fresh instance.

#include "upstream/cpp/core.hpp"

#include <array>
#include <cstdint>

namespace rt_audio::kcs::f01_b3af86817 {

using Core16k = ::kcs_f01::Core16k;

// One 48 kHz sample at a time on a global phase: y[n] corresponds to x[n - delay_frames].
class Pipeline48k {
public:
    static constexpr std::uint32_t fir_taps = 61;
    static constexpr std::uint32_t delay_frames = 30 + 3 * Core16k::latency_samples + 30; // 828

    Pipeline48k() noexcept;
    void reset() noexcept;
    float tick(float x) noexcept;
    // False once the core latched a failure (non-finite value); reset() to recover.
    [[nodiscard]] bool ok() const noexcept { return core_.ok(); }
    [[nodiscard]] const Core16k& core() const noexcept { return core_; }

private:
    static double filter(const std::array<double, fir_taps>& taps,
                         std::array<double, fir_taps>& history, int& head, double x) noexcept;
    std::array<double, fir_taps> down_taps_{}, up_taps_{}; // up = 3 * down, as in KCS
    std::array<double, fir_taps> down_{}, up_{}; // rings, head = oldest
    int down_head_ = 0, up_head_ = 0;
    std::uint64_t position_ = 0;
    Core16k core_;
};

} // namespace rt_audio::kcs::f01_b3af86817
