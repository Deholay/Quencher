// AHS v7 (c0291dd1e), "callback" architecture: v7-lowlat pump + a shorter
// linear-phase FIR resampler pair in place of Speex Q4 (algorithm change).
// Engine (AFC, detector, notches, guard) and its configuration are upstream,
// unchanged; upstream files stay byte-identical. Filters: fir_coeffs.hpp,
// designed and checked against the AHS resampler R2 criteria by design_fir.py.
// Pipeline code: fir_pipeline.hpp (shared with ahs-v7-minphase).
#include "fir_coeffs.hpp"
#include "fir_pipeline.hpp"

namespace rt_audio::ahs::v7_lowlat_fir_c0291dd1e {
namespace {
constexpr char name[] = "v7-lowlat-fir-c0291dd1e";
} // namespace

std::unique_ptr<RealtimeProcessor> make(float output_gain) {
    return std::make_unique<v7_fir_pipeline::Processor<down_taps, up_taps, name>>(output_gain);
}

} // namespace rt_audio::ahs::v7_lowlat_fir_c0291dd1e
