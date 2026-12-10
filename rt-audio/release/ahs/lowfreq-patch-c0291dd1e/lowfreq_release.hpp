// EXPERIMENTAL (rt-audio only, not an AHS commit): v7-minphase with the low-frequency
// detector fixes preregistered in AHS docs/item2_lowfreq_detector_prereg_20261204
// (harryliao0615/AHS#14), awaiting AHS review:
//   C-A  PHPR skips checkpoints inside the Hann main lobe (DetectorConfig::phpr_skip_main_lobe)
//   C-B  2nd-order Butterworth high-pass at min_freq_hz on the output (EngineConfig::output_highpass)
// Built against src/ahs/{detector,engine}.h of this folder (upstream c0291dd1e +
// lowfreq.patch); every other upstream file is the unchanged c0291dd1e copy. Own
// namespaces, so it links next to the unpatched releases without ODR clashes.
#pragma once

#define RT_AHS_FIR_UPSTREAM rt_audio_ahs_v7_lowfreq_c0291dd1e
#define RT_AHS_FIR_LIVE rt_audio_ahs_live_v7_lowfreq_c0291dd1e
#define RT_AHS_FIR_NS v7_lowfreq_fir_pipeline
#include "../ahs-v7-minphase-c0291dd1e/fir_coeffs.hpp"
#include "../ahs-v7-lowlat-fir-c0291dd1e/fir_pipeline.hpp"

namespace rt_audio::ahs::v7_lowfreq_fir_pipeline {

// Upstream LivePipeline::config() plus the selected fixes; nothing else changes.
template <bool phpr_skip_main_lobe, bool output_highpass>
up::EngineConfig lowfreq_config() {
    up::EngineConfig c = live::LivePipeline::config();
    c.detector.phpr_skip_main_lobe = phpr_skip_main_lobe;
    c.output_highpass = output_highpass;
    return c;
}

template <bool phpr_skip_main_lobe, bool output_highpass, const char* name>
std::unique_ptr<RealtimeProcessor> make_lowfreq(float output_gain) {
    using v7_minphase_c0291dd1e::down_taps;
    using v7_minphase_c0291dd1e::up_taps;
    return std::make_unique<Processor<down_taps, up_taps, name,
                                      &lowfreq_config<phpr_skip_main_lobe, output_highpass>>>(output_gain);
}

} // namespace rt_audio::ahs::v7_lowfreq_fir_pipeline
