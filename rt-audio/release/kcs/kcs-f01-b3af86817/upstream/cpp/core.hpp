// 技術驗證，非合約交付。Source mapping: PROVENANCE.md.
#pragma once
#include <array>
#include <complex>
#include <cstdint>

namespace kcs_f01 {
struct Counters {
    std::uint64_t frames{}, startup_frames{}, triggers{}, active_frames{},
        max_hold_releases{}, nonfinite{};
    bool operator==(const Counters&) const = default;
};
struct Episode {
    std::int64_t start{}, end{};
    double detector_feature{};
    bool operator==(const Episode&) const = default;
};
struct Action {
    std::int64_t start{};
    int active_index{}, attenuated_bins{};
    bool operator==(const Action&) const = default;
};
// Diagnostics are observers only; all storage remains bounded.
struct FrameDiagnostic {
    std::int64_t end{};
    double feature{}, threshold_margin{};
    bool feature_valid{};
};
class Core16k {
public:
    static constexpr int fs=16000, frame_length=256, hop=64,
        latency_samples=256, history_frames=17;
    static constexpr double epsilon=1e-12, detector_epsilon=1e-9,
        detector_threshold=2.0, beta=1.5, floor_db=-30.0;
    static constexpr int max_active_frames=20;
    Core16k() noexcept;
    void reset() noexcept;
    double tick(double value) noexcept;
    bool begin_flush() noexcept;
    const Counters& counters() const noexcept { return counters_; }
    const Episode& last_episode() const noexcept { return last_episode_; }
    const Action& last_action() const noexcept { return last_action_; }
    const FrameDiagnostic& last_frame() const noexcept { return last_frame_; }
    bool ok() const noexcept { return !failed_; }
private:
    using Spectrum=std::array<double,129>;
    void fft(std::array<std::complex<double>,256>& data, bool inverse) const noexcept;
    void frame(std::int64_t end) noexcept;
    std::array<double,256> window_{}, input_{};
    std::array<std::complex<double>,128> twiddle_{};
    std::array<Spectrum,17> history_{};
    std::array<double,17> history_power_{};
    std::array<Spectrum,2> detector_history_{};
    std::array<double,512> ola_{}, weight_{};
    Spectrum reference_{};
    double floor_gain_{};
    int input_pos_{}, history_pos_{}, history_size_{}, detector_pos_{},
        detector_size_{}, active_{}, flush_remaining_{};
    std::int64_t clock_{}, eos_n_{};
    std::uint64_t episode_id_{};
    bool flushing_{}, failed_{};
    Counters counters_{};
    Episode last_episode_{};
    Action last_action_{};
    FrameDiagnostic last_frame_{};
};
} // namespace kcs_f01
