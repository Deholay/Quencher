#pragma once

#include <rt_audio/project3/processor.hpp>

#include <cstdint>
#include <memory>
#include <span>
#include <string_view>

namespace rt_audio::kcs {

// Hardware/stream spec (release/kcs/SPEC.md §0). Contract: KCS item3/test_plan_v3 §4.
inline constexpr double required_sample_rate = 48000.0;
inline constexpr std::uint32_t required_channels = 1;
inline constexpr std::uint32_t max_device_frames = 128; // frames_per_buffer and block_frames
// Default hop = callback = 16: software delay 848 frames (17.67 ms), so the H4 end to
// end is 29.63 ms <= 30 ms (hop 32: 30.31 ms; SPEC §0). v23 paced runs: fallback rate
// similar across hops 32..128; not yet measured at 16.
inline constexpr std::uint32_t recommended_block_frames = 16;

// One ported KCS snapshot under release/kcs/kcs-<name>/.
struct Release {
    std::string_view name;          // e.g. "f01-b3af86817"
    std::string_view source_commit; // full KCS commit the reference was copied from
    std::string_view source_branch;
    std::string_view configuration; // what the release runs (for humans)
    std::uint32_t algorithm_delay_frames; // 48 kHz; minimum lookahead_frames
};

// Oldest first; the last entry is the newest release.
[[nodiscard]] std::span<const Release> releases() noexcept;

// "latest" or a releases() name. Unknown name: std::invalid_argument.
// prepare() rejects configs outside the spec above or with
// lookahead_frames < algorithm_delay_frames (std::invalid_argument).
[[nodiscard]] std::unique_ptr<project3::AudioProcessor> make_processor(std::string_view name = "latest");

// Smallest fixed delay at which a hop's result can be ready one callback after
// the input block holding its last needed input (hop + algorithm delay) is
// captured, assuming fixed-size callbacks. With B = ceil((hop + algorithm) / hop)
// * hop: B when callback divides hop, else the bound B + callback - 1. The worker
// gets about one callback period; a late block plays aligned dry. Hop/callback in 1..128.
[[nodiscard]] std::uint32_t minimum_delay_frames(std::uint32_t block_frames, std::uint32_t callback_frames,
                                                 std::string_view name = "latest");

// 48 kHz, mono, callback = hop = block_frames (1..128), lookahead = algorithm
// delay, delay = minimum_delay_frames(block_frames, block_frames).
// f01: 128 -> 1024 (21.33 ms), 64 -> 896 (18.67 ms), 32 -> 864 (18.00 ms), 16 -> 848 (17.67 ms).
[[nodiscard]] project3::StreamConfig recommended_config(std::string_view name = "latest",
                                                        std::uint32_t block_frames = recommended_block_frames);

} // namespace rt_audio::kcs
