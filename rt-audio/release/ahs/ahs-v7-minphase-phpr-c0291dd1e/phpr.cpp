// EXPERIMENTAL AHS release: v7-minphase + C-A (PHPR main-lobe skip). See
// ../lowfreq-patch-c0291dd1e/lowfreq_release.hpp and PROVENANCE.md.
#include "../lowfreq-patch-c0291dd1e/lowfreq_release.hpp"

namespace rt_audio::ahs::v7_minphase_phpr_c0291dd1e {
namespace {
constexpr char name[] = "v7-minphase-phpr-c0291dd1e";
} // namespace

std::unique_ptr<RealtimeProcessor> make(float output_gain) {
    return v7_lowfreq_fir_pipeline::make_lowfreq<true, false, name>(output_gain);
}

} // namespace rt_audio::ahs::v7_minphase_phpr_c0291dd1e
