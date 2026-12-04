// EXPERIMENTAL AHS release: v7-minphase + C-B (100 Hz output high-pass). See
// ../lowfreq-patch-c0291dd1e/lowfreq_release.hpp and PROVENANCE.md.
#include "../lowfreq-patch-c0291dd1e/lowfreq_release.hpp"

namespace rt_audio::ahs::v7_minphase_hp100_c0291dd1e {
namespace {
constexpr char name[] = "v7-minphase-hp100-c0291dd1e";
} // namespace

std::unique_ptr<RealtimeProcessor> make(float output_gain) {
    return v7_lowfreq_fir_pipeline::make_lowfreq<false, true, name>(output_gain);
}

} // namespace rt_audio::ahs::v7_minphase_hp100_c0291dd1e
