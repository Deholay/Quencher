// Equivalence driver for verify_equivalence.py: raw float32 mono 48 kHz in,
// raw float32 out (same length, F01Stream48k.process_block semantics), one line
// per episode on stdout ("start end detector_feature", 16 kHz core clock), final
// counters on stderr. (upstream/cpp/equiv_main.cpp is KCS's 16 kHz core check.)
// Usage: kcs_f01_equiv <in.f32> <out.f32>

#include "pipeline.hpp"

#include <cstdio>
#include <fstream>
#include <iostream>
#include <vector>

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "usage: kcs_f01_equiv <in.f32> <out.f32>\n";
        return 2;
    }
    std::ifstream in(argv[1], std::ios::binary);
    std::vector<float> x;
    for (float v; in.read(reinterpret_cast<char*>(&v), sizeof v);) x.push_back(v);
    using rt_audio::kcs::f01_b3af86817::Pipeline48k;
    Pipeline48k pipeline;
    std::vector<float> y(x.size());
    std::uint64_t triggers = 0;
    for (std::size_t n = 0; n < x.size(); ++n) {
        y[n] = pipeline.tick(x[n]);
        if (!pipeline.ok()) {
            std::cerr << "core failed at 48k sample " << n << '\n';
            return 3;
        }
        const auto& core = pipeline.core();
        if (core.counters().triggers != triggers) {
            triggers = core.counters().triggers;
            const auto& e = core.last_episode();
            std::printf("%lld %lld %.17g\n", static_cast<long long>(e.start), static_cast<long long>(e.end),
                        e.detector_feature);
        }
    }
    std::ofstream out(argv[2], std::ios::binary);
    out.write(reinterpret_cast<const char*>(y.data()), static_cast<std::streamsize>(y.size() * sizeof(float)));
    const auto& c = pipeline.core().counters();
    std::cerr << "frames=" << c.frames << " startup_frames=" << c.startup_frames << " triggers=" << c.triggers
              << " active_frames=" << c.active_frames << " max_hold_releases=" << c.max_hold_releases
              << " nonfinite=" << c.nonfinite << '\n';
    return out ? 0 : 1;
}
