// AHS v7 (c0291dd1e), "callback" architecture: identical to ahs-v7-lowlat-fir except
// the 48<->16 kHz FIR pair is minimum phase (same magnitude response, lower delay;
// algorithm change). Engine (AFC, detector, notches, guard) and its configuration are
// upstream, unchanged; upstream files stay byte-identical. Filters: fir_coeffs.hpp,
// designed and checked against the AHS resampler R2 magnitude criteria by design_fir.py.
#include "fir_coeffs.hpp"
#include "../ahs-v7-lowlat-fir-c0291dd1e/fir_pipeline.hpp"

namespace rt_audio::ahs::v7_minphase_c0291dd1e {
namespace {
constexpr char name[] = "v7-minphase-c0291dd1e";
} // namespace

std::unique_ptr<RealtimeProcessor> make(float output_gain) {
    return std::make_unique<v7_fir_pipeline::Processor<down_taps, up_taps, name>>(output_gain);
}

} // namespace rt_audio::ahs::v7_minphase_c0291dd1e
