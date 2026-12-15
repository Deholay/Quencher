// Offline run of a P3 release on the real rt-audio Project 3 engine, used by
// Quencher's offline A/B. Audio I/O is raw float32 files; the result is one JSON line.
//
//   kcs_offline <passthrough|kcs-latest|kcs-<release>> <in.f32> <out_prefix> <hop>
//
// hop = worker block = callback (1..128); delay = kcs::minimum_delay_frames(hop, hop).
// The worker runs synchronously after each callback, so results are deterministic.
#include "../release/kcs/kcs-f01-b3af86817/pipeline.hpp"

#include <rt_audio/kcs.hpp>
#include <rt_audio/project3.hpp>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

namespace p3 = rt_audio::project3;
using rt_audio::kcs::f01_b3af86817::Pipeline48k;
using clk = std::chrono::steady_clock;

std::vector<float> load(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) throw std::runtime_error("cannot open " + path);
    const auto bytes = f.tellg();
    std::vector<float> v(static_cast<std::size_t>(bytes) / sizeof(float));
    f.seekg(0);
    f.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(v.size() * sizeof(float)));
    return v;
}

void save(const std::string& path, const std::vector<float>& v) {
    std::ofstream f(path, std::ios::binary);
    f.write(reinterpret_cast<const char*>(v.data()), static_cast<std::streamsize>(v.size() * sizeof(float)));
    if (!f) throw std::runtime_error("cannot write " + path);
}

double us(clk::time_point a, clk::time_point b) { return std::chrono::duration<double, std::micro>(b - a).count(); }

std::string stats_json(const p3::Statistics& s) {
    char buf[600];
    std::snprintf(buf, sizeof buf,
                  "{\"callbacks\":%llu,\"startup_frames\":%llu,\"processed_blocks\":%llu,\"fallback_blocks\":%llu,"
                  "\"processed_frames\":%llu,\"fallback_frames\":%llu,\"input_dropped\":%llu,\"output_dropped\":%llu,"
                  "\"output_late\":%llu,\"output_stale\":%llu,\"output_rejected\":%llu}",
                  (unsigned long long)s.callbacks, (unsigned long long)s.startup_frames,
                  (unsigned long long)s.processed_blocks, (unsigned long long)s.fallback_blocks,
                  (unsigned long long)s.processed_frames, (unsigned long long)s.fallback_frames,
                  (unsigned long long)s.input_dropped, (unsigned long long)s.output_dropped,
                  (unsigned long long)s.output_late, (unsigned long long)s.output_stale,
                  (unsigned long long)s.output_rejected);
    return buf;
}

std::unique_ptr<p3::AudioProcessor> make(const std::string& name) {
    if (name == "passthrough") return std::make_unique<p3::PassthroughProcessor>();
    if (name.rfind("kcs-", 0) == 0) return rt_audio::kcs::make_processor(name.substr(4));
    throw std::invalid_argument("unknown processor " + name);
}

// Engine output for the whole input plus delay_frames of zeros (so every input
// sample is played); output[t] plays source t - delay_frames.
int run(char** a) {
    const std::string name = a[1];
    auto x = load(a[2]);
    const std::string prefix = a[3];
    const auto frames = static_cast<std::uint32_t>(std::stoul(a[4]));
    if (frames < 1 || frames > 128) throw std::invalid_argument("hop must be 1..128");
    // Passthrough has no algorithm delay: lookahead 0, delay = one hop. With the KCS
    // delay it would hold delay/hop blocks in the output queue (848/16 = 53 > the
    // 32-block queue) and report dropped blocks as fallback. Each track is trimmed by
    // its own delay_frames, so A/B alignment does not depend on sharing one config.
    auto config = rt_audio::kcs::recommended_config(name.rfind("kcs-", 0) == 0 ? name.substr(4) : "latest", frames);
    if (name == "passthrough") config.lookahead_frames = 0, config.delay_frames = frames;
    auto engine = std::make_unique<p3::Engine>(config);
    auto processor = make(name);
    const std::size_t total = (x.size() + config.delay_frames + frames - 1) / frames * frames;
    x.resize(total, 0.0F);
    std::vector<float> out(total, 0.0F);
    std::vector<float> cb_us;
    p3::AudioBlock block{};
    processor->prepare(config);
    for (std::size_t s = 0; s < total; s += frames) {
        const auto t0 = clk::now();
        if (!engine->process_callback(x.data() + s, out.data() + s, frames)) throw std::runtime_error("callback rejected");
        cb_us.push_back(static_cast<float>(us(t0, clk::now())));
        while (engine->try_read_input(block)) processor->on_audio(block, *engine);
    }
    save(prefix + "_out.f32", out);
    save(prefix + "_cb_us.f32", cb_us);
    // Trigger count from the bare pipeline on the same input (processor state is private).
    Pipeline48k ref;
    for (std::size_t n = 0; n + config.delay_frames < total; ++n) (void)ref.tick(x[n]);
    const auto& c = ref.core().counters();
    std::printf("{\"processor\":\"%s\",\"frames\":%u,\"delay_frames\":%u,\"algorithm_delay_frames\":%u,"
                "\"triggers\":%llu,\"active_frames\":%llu,\"max_hold_releases\":%llu,\"stats\":%s}\n",
                name.c_str(), frames, config.delay_frames, Pipeline48k::delay_frames,
                name == "passthrough" ? 0ULL : (unsigned long long)c.triggers,
                name == "passthrough" ? 0ULL : (unsigned long long)c.active_frames,
                name == "passthrough" ? 0ULL : (unsigned long long)c.max_hold_releases,
                stats_json(engine->statistics()).c_str());
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 5) return run(argv);
        std::fprintf(stderr, "usage: kcs_offline <passthrough|kcs-latest|kcs-<release>> <in.f32> <out_prefix> <hop>\n");
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "kcs_offline: %s\n", e.what());
        return 1;
    }
}
