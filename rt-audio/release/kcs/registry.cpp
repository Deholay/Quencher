#include <rt_audio/kcs.hpp>

#include <array>
#include <stdexcept>
#include <string>

namespace rt_audio::kcs {

namespace f01_b3af86817 {
std::unique_ptr<project3::AudioProcessor> make();
}

namespace {

using Factory = std::unique_ptr<project3::AudioProcessor> (*)();

// Append new releases at the end; keep both tables in the same order.
constexpr std::array<Release, 1> table{{
    {"f01-b3af86817", "b3af868170340f5869bf5471e35a064654fd50f5", "codex/item3-f01-propagation-20261211",
     "SpectralCap f01 (STFT 256/64, median-ratio detector, fixed 20-frame hold, 256-sample latency, "
     "16 kHz; KCS C++ core) inside the v23 48 kHz transport (61-tap Kaiser FIR, global phase)",
     828},
}};
constexpr std::array<Factory, table.size()> factories{{&f01_b3af86817::make}};

std::size_t find(std::string_view name) {
    if (name == "latest") return table.size() - 1;
    for (std::size_t i = 0; i < table.size(); ++i) {
        if (table[i].name == name) return i;
    }
    throw std::invalid_argument("Unknown KCS release: " + std::string(name));
}

} // namespace

std::span<const Release> releases() noexcept { return table; }

std::unique_ptr<project3::AudioProcessor> make_processor(std::string_view name) {
    return factories[find(name)]();
}

std::uint32_t minimum_delay_frames(std::uint32_t block_frames, std::uint32_t callback_frames,
                                   std::string_view name) {
    if (block_frames == 0 || block_frames > max_device_frames || callback_frames == 0 ||
        callback_frames > max_device_frames) {
        throw std::invalid_argument("KCS spec requires hop and callback in 1..128 frames");
    }
    // The worker sees input in whole hops: the block holding the hop's last needed
    // input (hop + algorithm delay) ends on a hop boundary.
    const std::uint32_t reach = block_frames + table[find(name)].algorithm_delay_frames;
    const std::uint32_t needed = (reach + block_frames - 1) / block_frames * block_frames;
    if (block_frames % callback_frames == 0) return (needed + callback_frames - 1) / callback_frames * callback_frames;
    return needed + callback_frames - 1;
}

project3::StreamConfig recommended_config(std::string_view name, std::uint32_t block_frames) {
    project3::StreamConfig config;
    config.sample_rate = required_sample_rate;
    config.channels = required_channels;
    config.frames_per_buffer = block_frames;
    config.block_frames = block_frames;
    config.lookahead_frames = table[find(name)].algorithm_delay_frames;
    config.delay_frames = minimum_delay_frames(block_frames, block_frames, name);
    return config;
}

} // namespace rt_audio::kcs
