#include <rt_audio/ahs.hpp>
#include <rt_audio/project2/worker.hpp>

#include <array>
#include <cmath>
#include <stdexcept>
#include <string>

namespace rt_audio::ahs {

namespace v7_c0291dd1e {
std::unique_ptr<RealtimeProcessor> make(float output_gain);
}
namespace v7_lowlat_c0291dd1e {
std::unique_ptr<RealtimeProcessor> make(float output_gain);
}
namespace v7_lowlat_fir_c0291dd1e {
std::unique_ptr<RealtimeProcessor> make(float output_gain);
}
namespace v7_minphase_c0291dd1e {
std::unique_ptr<RealtimeProcessor> make(float output_gain);
}
namespace v7_minphase_phpr_c0291dd1e {
std::unique_ptr<RealtimeProcessor> make(float output_gain);
}
namespace v7_minphase_hp100_c0291dd1e {
std::unique_ptr<RealtimeProcessor> make(float output_gain);
}
namespace v7_minphase_phpr_hp100_c0291dd1e {
std::unique_ptr<RealtimeProcessor> make(float output_gain);
}
namespace v7_split_c0291dd1e {
std::unique_ptr<Session> make_session(const StreamConfig& config, float output_gain);
}

namespace {

using ProcessorFactory = std::unique_ptr<RealtimeProcessor> (*)(float);
using SessionFactory = std::unique_ptr<Session> (*)(const StreamConfig&, float);

// A "callback" release inside the default Project2 with an idle analysis worker.
class CallbackSession final : public Session {
public:
    CallbackSession(std::unique_ptr<RealtimeProcessor> processor, const StreamConfig& config)
        : processor_(std::move(processor)), engine_(config, *processor_),
          worker_(engine_, handler_) {}
    AudioCallback& callback() noexcept override { return engine_; }
    void start() override { worker_.start(); }
    void stop() noexcept override { worker_.stop(); }
    void rethrow_if_failed() const override { worker_.rethrow_if_failed(); }
    void set_worker_realtime(RealtimeRequest request, RealtimeApply apply) override {
        worker_.set_realtime(std::move(request), apply);
    }
    RealtimeLevel worker_realtime_level() const noexcept override { return worker_.realtime_level(); }
    bool worker_realtime_settled() const noexcept override { return worker_.realtime_settled(); }

private:
    std::unique_ptr<RealtimeProcessor> processor_;
    Project2 engine_;
    NoopAnalysisHandler handler_;
    AnalysisWorker worker_;
};

struct Factories {
    ProcessorFactory processor; // null for "split" releases
    SessionFactory session;     // null: build a CallbackSession from processor
};

constexpr std::string_view v7_configuration =
    "AFC + notch bank + guard, 16 kHz, block 64, shift off, growth PAPR 15 dB; "
    "Speex Q4 48<->16 kHz (AHS apps/live_pipeline.h)";

// Append new releases at the end; keep both tables in the same order.
constexpr std::string_view v7_lowlat_configuration =
    "AFC + notch bank + guard, 16 kHz, detection every 64 samples, shift off, growth PAPR "
    "15 dB; Speex Q4 48<->16 kHz; no 64-sample pump wait (engine runs on available samples)";

constexpr std::string_view v7_lowlat_fir_configuration =
    "AFC + notch bank + guard, 16 kHz, detection every 64 samples, shift off, growth PAPR "
    "15 dB; linear-phase FIR 48<->16 kHz (111/97 taps, 1.15+1.00 ms, AHS R2 criteria) "
    "instead of Speex Q4; no 64-sample pump wait";

constexpr std::string_view v7_minphase_configuration =
    "AFC + notch bank + guard, 16 kHz, detection every 64 samples, shift off, growth PAPR "
    "15 dB; minimum-phase FIR 48<->16 kHz (111/97 taps, same magnitude as v7-lowlat-fir, "
    "AHS R2 magnitude criteria; passband group delay 0.11-0.51 / 0.11-0.45 ms) instead of "
    "Speex Q4; no 64-sample pump wait";

// Experimental: upstream c0291dd1e + rt-audio lowfreq.patch (AHS#14 preregistration,
// not yet an AHS commit). Never "latest".
constexpr std::string_view lowfreq_branch =
    "codex/item2-round45-20261013 + rt-audio lowfreq.patch (AHS#14, under review)";
constexpr std::string_view v7_minphase_phpr_configuration =
    "v7-minphase + EXPERIMENTAL C-A: PHPR skips checkpoints inside the Hann main lobe "
    "(|k*m-k| < 2 bins); everything else as v7-minphase";
constexpr std::string_view v7_minphase_hp100_configuration =
    "v7-minphase + EXPERIMENTAL C-B: 2nd-order Butterworth high-pass at 100 Hz "
    "(detector min_freq_hz) on the 16 kHz engine output after the guard";
constexpr std::string_view v7_minphase_phpr_hp100_configuration =
    "v7-minphase + EXPERIMENTAL C-A (PHPR main-lobe skip) + C-B (100 Hz output high-pass)";

constexpr std::array<Release, 8> table{{
    {"v7-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4",
     "codex/item2-round45-20261013", v7_configuration, "callback"},
    {"v7-split-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4",
     "codex/item2-round45-20261013", v7_configuration, "split"},
    {"v7-lowlat-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4",
     "codex/item2-round45-20261013", v7_lowlat_configuration, "callback"},
    {"v7-lowlat-fir-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4",
     "codex/item2-round45-20261013", v7_lowlat_fir_configuration, "callback"},
    {"v7-minphase-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4",
     "codex/item2-round45-20261013", v7_minphase_configuration, "callback"},
    {"v7-minphase-phpr-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4", lowfreq_branch,
     v7_minphase_phpr_configuration, "callback", true},
    {"v7-minphase-hp100-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4", lowfreq_branch,
     v7_minphase_hp100_configuration, "callback", true},
    {"v7-minphase-phpr-hp100-c0291dd1e", "c0291dd1e2051d7934563bbc31daa36bbc044fb4", lowfreq_branch,
     v7_minphase_phpr_hp100_configuration, "callback", true},
}};
constexpr std::array<Factories, table.size()> factories{{
    {&v7_c0291dd1e::make, nullptr},
    {nullptr, &v7_split_c0291dd1e::make_session},
    {&v7_lowlat_c0291dd1e::make, nullptr},
    {&v7_lowlat_fir_c0291dd1e::make, nullptr},
    {&v7_minphase_c0291dd1e::make, nullptr},
    {&v7_minphase_phpr_c0291dd1e::make, nullptr},
    {&v7_minphase_hp100_c0291dd1e::make, nullptr},
    {&v7_minphase_phpr_hp100_c0291dd1e::make, nullptr},
}};

// "latest" is the newest non-experimental release, or the newest such callback
// release when callback_only (make_processor cannot return a split release).
std::size_t find(std::string_view name, float output_gain, bool callback_only) {
    if (!std::isfinite(output_gain) || output_gain < 0.0F || output_gain > 1.0F) {
        throw std::invalid_argument("AHS output gain must be in [0, 1]");
    }
    if (name == "latest") {
        for (std::size_t i = table.size(); i-- > 0;) {
            if (!table[i].experimental && (!callback_only || factories[i].processor)) return i;
        }
    }
    for (std::size_t i = 0; i < table.size(); ++i) {
        if (table[i].name == name) return i;
    }
    throw std::invalid_argument("Unknown AHS release: " + std::string(name));
}

} // namespace

std::span<const Release> releases() noexcept { return table; }

std::unique_ptr<Session> make_session(std::string_view name, const StreamConfig& config,
                                      float output_gain) {
    const auto& f = factories[find(name, output_gain, false)];
    if (f.session) return f.session(config, output_gain);
    return std::make_unique<CallbackSession>(f.processor(output_gain), config);
}

std::unique_ptr<RealtimeProcessor> make_processor(std::string_view name, float output_gain) {
    const auto i = find(name, output_gain, true);
    if (!factories[i].processor) {
        throw std::invalid_argument("AHS release " + std::string(table[i].name) +
                                    " is a split release; use make_session()");
    }
    return factories[i].processor(output_gain);
}

} // namespace rt_audio::ahs
