#include <rt_audio/project2.hpp>
#include <rt_audio/ahs.hpp>

#include <rt_audio/project2/portaudio_device.hpp>

#include "level_meter.hpp"

#include <array>
#include <atomic>
#include <charconv>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdint>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>

namespace {

volatile std::sig_atomic_t stop_requested = 0;

void request_stop(int) { stop_requested = 1; }

struct Options {
    rt_audio::StreamConfig config{};
    int input_device = -1;
    int output_device = -1;
    double seconds = 10.0;
    std::string processor = "passthrough";
    float gain = 0.1F;
    double latency_ms = 0.0; // 0 = 1 ms request, clamped by the host
    double stats_interval_ms = 0.0; // 0 = statistics only at exit
    bool realtime_worker = true; // --worker-priority realtime|normal
    bool list_devices = false;
    bool levels = false;
    bool help = false;
    // Howl-sweep test loop (off unless --test-band is given).
    double test_band_hz = 0.0;
    double test_gain = 1.0;
    double test_ramp_s = 0.0;
};

void print_usage() {
    std::cout
        << "Project 2 microphone -> callback processor -> speaker\n"
        << "Default processor is passthrough; --processor selects an AHS release.\n\n"
        << "Usage: project2_live [options]\n"
        << "  --help                 Show this help without opening audio devices\n"
        << "  --list-devices         Enumerate PortAudio devices and exit\n"
        << "  --input N              Input device index (default: system default)\n"
        << "  --output N             Output device index (default: system default)\n"
        << "  --channels 1|2         Interleaved channels on both endpoints (default: 1)\n"
        << "  --sample-rate HZ       Sample rate, 8000..384000 (default: 48000)\n"
        << "  --frames N             Frames per callback, 1..2048 (default: 128)\n"
        << "  --seconds N            Run duration, <=86400; 0 = until Ctrl-C (default: 10)\n"
        << "  --processor NAME       passthrough, latest, or an AHS release name\n"
        << "                         (AHS needs --sample-rate 48000; releases below)\n"
        << "  --gain G               AHS output gain, 0..1 (default: 0.1, as AHS)\n"
        << "  --latency MS           Device buffering request, >0 and <=1000 ms\n"
        << "                         (default: 1 ms, clamped to the device minimum;\n"
        << "                         result is printed)\n"
        << "Howl test loop (measurement only; off by default):\n"
        << "  --test-band HZ         Band-pass (Q 4) on the output, forcing the howl near HZ\n"
        << "  --test-gain G          Extra output gain after the processor, 0..4 (default 1)\n"
        << "  --test-ramp-s S        Ramp the extra gain from G-30 dB to G over S s; on the\n"
        << "                         first 200 ms of input above -15 dBFS, mute and print\n"
        << "                         the onset gain (howl threshold search)\n"
        << "  --stats-interval-ms N  Also print the statistics line every N ms while running\n"
        << "  --levels               Print \"level <input dBFS> <output dBFS>\" per 20 ms window\n"
        << "                         (peaks of microphone input and processed output)\n"
        << "                         (default: 0 = only at exit)\n"
        << "  --worker-priority P    realtime (default) or normal: analysis worker thread\n"
        << "                         priority (macOS: device IO workgroup, else time-constraint;\n"
        << "                         Linux: SCHED_FIFO). Falls back to normal with a warning.\n"
        << "Ctrl-C stops playback and joins the analysis worker.\n"
        << "Use headphones for the passthrough test to avoid acoustic feedback.\n"
        << "AHS releases (oldest first):\n";
    for (const auto& release : rt_audio::ahs::releases()) {
        std::cout << "  " << release.name << "  [" << release.architecture << "]  "
                  << release.source_branch << " " << release.source_commit << "\n    "
                  << release.configuration << '\n';
    }
}

int parse_integer(std::string_view value, std::string_view option) {
    int result = 0;
    const auto [end, error] = std::from_chars(value.data(), value.data() + value.size(), result);
    if (error != std::errc{} || end != value.data() + value.size() || result < 0) {
        throw std::invalid_argument(std::string(option) + " requires a nonnegative integer");
    }
    return result;
}

double parse_number(std::string_view value, std::string_view option) {
    std::size_t consumed = 0;
    double result = 0;
    try {
        result = std::stod(std::string(value), &consumed);
    } catch (const std::exception&) {
        throw std::invalid_argument(std::string(option) + " requires a finite positive number");
    }
    if (consumed != value.size() || !std::isfinite(result) || result <= 0) {
        throw std::invalid_argument(std::string(option) + " requires a finite positive number");
    }
    return result;
}

Options parse_options(int argc, char** argv) {
    Options options;
    for (int index = 1; index < argc; ++index) {
        const std::string_view argument(argv[index]);
        if (argument == "--help") {
            options.help = true;
        } else if (argument == "--list-devices") {
            options.list_devices = true;
        } else if (argument == "--levels") {
            options.levels = true;
        } else {
            if (argument != "--input" && argument != "--output" && argument != "--channels" &&
                argument != "--sample-rate" && argument != "--frames" && argument != "--seconds" &&
                argument != "--processor" && argument != "--gain" && argument != "--latency" &&
                argument != "--stats-interval-ms" && argument != "--worker-priority" &&
                argument != "--test-band" && argument != "--test-gain" && argument != "--test-ramp-s") {
                throw std::invalid_argument("Unknown option: " + std::string(argument));
            }
            if (++index == argc) {
                throw std::invalid_argument("Missing value for " + std::string(argument));
            }
            const std::string_view value(argv[index]);
            if (argument == "--input") options.input_device = parse_integer(value, argument);
            if (argument == "--output") options.output_device = parse_integer(value, argument);
            if (argument == "--channels") {
                options.config.channels = static_cast<std::uint32_t>(parse_integer(value, argument));
            }
            if (argument == "--frames") {
                options.config.frames_per_buffer = static_cast<std::uint32_t>(parse_integer(value, argument));
            }
            if (argument == "--sample-rate") options.config.sample_rate = parse_number(value, argument);
            if (argument == "--seconds") { // 0 (any spelling, e.g. "0.0") = until stopped
                std::size_t used = 0;
                double zero = -1.0;
                try { zero = std::stod(std::string(value), &used); } catch (const std::exception&) {}
                options.seconds = used == value.size() && zero == 0.0 ? 0.0 : parse_number(value, argument);
            }
            if (argument == "--processor") options.processor = std::string(value);
            if (argument == "--latency") options.latency_ms = parse_number(value, argument);
            if (argument == "--stats-interval-ms") options.stats_interval_ms = parse_number(value, argument);
            if (argument == "--test-band") options.test_band_hz = parse_number(value, argument);
            if (argument == "--test-gain") options.test_gain = parse_number(value, argument);
            if (argument == "--test-ramp-s") options.test_ramp_s = parse_number(value, argument);
            if (argument == "--worker-priority") {
                if (value != "realtime" && value != "normal") {
                    throw std::invalid_argument("--worker-priority must be realtime or normal");
                }
                options.realtime_worker = value == "realtime";
            }
            if (argument == "--gain") {
                std::size_t consumed = 0;
                try {
                    options.gain = std::stof(std::string(value), &consumed);
                } catch (const std::exception&) {
                    consumed = 0;
                }
                if (consumed != value.size() || !std::isfinite(options.gain) ||
                    options.gain < 0.0F || options.gain > 1.0F) {
                    throw std::invalid_argument("--gain requires a number in [0, 1]");
                }
            }
        }
    }
    if (options.config.channels < 1 || options.config.channels > rt_audio::max_channels) {
        throw std::invalid_argument("--channels must be 1 or 2");
    }
    if (options.config.frames_per_buffer < 1 || options.config.frames_per_buffer > rt_audio::max_frames) {
        throw std::invalid_argument("--frames must be between 1 and 2048");
    }
    if (options.config.sample_rate < 8000.0 || options.config.sample_rate > 384000.0) {
        throw std::invalid_argument("--sample-rate must be between 8000 and 384000 Hz");
    }
    if (options.seconds > 86400.0) throw std::invalid_argument("--seconds exceeds 86400");
    if (options.latency_ms > 1000.0) throw std::invalid_argument("--latency exceeds 1000 ms");
    if (options.stats_interval_ms > 60000.0) throw std::invalid_argument("--stats-interval-ms exceeds 60000");
    if (options.test_band_hz != 0.0 &&
        !(options.test_band_hz >= 50.0 && options.test_band_hz < options.config.sample_rate * 0.45)) {
        throw std::invalid_argument("--test-band must be within 50 Hz .. 0.45 * sample rate");
    }
    if (!(options.test_gain >= 0.0 && options.test_gain <= 4.0)) throw std::invalid_argument("--test-gain must be 0..4");
    if (!(options.test_ramp_s >= 0.0 && options.test_ramp_s <= 600.0)) throw std::invalid_argument("--test-ramp-s must be 0..600");
    if ((options.test_gain != 1.0 || options.test_ramp_s > 0.0) && options.test_band_hz == 0.0) {
        throw std::invalid_argument("--test-gain and --test-ramp-s need --test-band");
    }
    return options;
}

void list_devices() {
    const auto devices = rt_audio::PortAudioDevice::list_devices();
    for (const auto& device : devices) {
        std::cout << device.index << ": " << device.name << " [" << device.host_api
                  << "] input=" << device.max_input_channels << " output=" << device.max_output_channels
                  << " default_rate=" << device.default_sample_rate;
        if (device.is_default_input) std::cout << " [default input]";
        if (device.is_default_output) std::cout << " [default output]";
        std::cout << '\n';
    }
    if (devices.empty()) std::cout << "No audio devices available.\n";
}

// Measurement-only wrapper: band-pass + extra gain after the processor, so a
// sweep can force the howl frequency and find the threshold with the same
// loop that the processor is later tested in.
class TestLoop final : public rt_audio::AudioCallback {
public:
    TestLoop(rt_audio::AudioCallback& inner, double band_hz, double gain, double ramp_s)
        : inner_(inner), gain_(gain), ramp_frames_(ramp_s * inner.config().sample_rate),
          trip_window_(static_cast<std::uint32_t>(0.05 * inner.config().sample_rate)) {
        constexpr double kPi = 3.14159265358979323846;
        const double w0 = 2.0 * kPi * band_hz / inner.config().sample_rate;
        const double alpha = std::sin(w0) / (2.0 * 4.0);
        const double a0 = 1.0 + alpha;
        b0_ = alpha / a0;
        a1_ = -2.0 * std::cos(w0) / a0;
        a2_ = (1.0 - alpha) / a0;
    }
    bool process_callback(const float* input, float* output, std::uint32_t frames,
                          rt_audio::CallbackInfo info) noexcept override {
        if (!inner_.process_callback(input, output, frames, info)) return false;
        const auto channels = inner_.config().channels;
        for (std::uint32_t f = 0; f < frames; ++f) {
            double g = gain_;
            if (ramp_frames_ > 0.0) {
                g = muted_.load(std::memory_order_relaxed) ? 0.0
                    : gain_ * std::pow(10.0, -1.5 * std::max(0.0, 1.0 - frame_ / ramp_frames_));
                if (input != nullptr) track_trip(input[f * channels], g);
            }
            for (std::uint32_t c = 0; c < channels; ++c) {
                auto& z = state_[c];
                const double x = output[f * channels + c];
                const double y = b0_ * x + z[0];
                z[0] = -a1_ * y + z[1];
                z[1] = -b0_ * x - a2_ * y;
                output[f * channels + c] = static_cast<float>(g * y);
            }
            ++frame_;
        }
        return true;
    }
    const rt_audio::StreamConfig& config() const noexcept override { return inner_.config(); }
    rt_audio::Statistics statistics() const noexcept override { return inner_.statistics(); }
    // Negative until the ramp trips.
    double onset_gain() const noexcept { return onset_gain_.load(std::memory_order_relaxed); }

private:
    void track_trip(float x, double g) noexcept {
        energy_ += double(x) * x;
        if (++window_fill_ < trip_window_) return;
        const bool hot = energy_ / window_fill_ > 0.0316; // -15 dBFS
        energy_ = 0.0;
        window_fill_ = 0;
        hot_windows_ = hot ? hot_windows_ + 1 : 0;
        if (hot_windows_ == 1) candidate_gain_ = g;
        if (hot_windows_ >= 4 && !muted_.load(std::memory_order_relaxed)) {
            onset_gain_.store(candidate_gain_, std::memory_order_relaxed);
            muted_.store(true, std::memory_order_relaxed);
        }
    }
    rt_audio::AudioCallback& inner_;
    double gain_, ramp_frames_;
    double b0_ = 0, a1_ = 0, a2_ = 0;
    std::array<std::array<double, 2>, 2> state_{};
    double frame_ = 0;
    std::uint32_t trip_window_, window_fill_ = 0, hot_windows_ = 0;
    double energy_ = 0, candidate_gain_ = 0;
    std::atomic<bool> muted_{false};
    std::atomic<double> onset_gain_{-1.0};
};

// Outermost callback when --levels: meters what the device receives and plays.
class MeteredCallback final : public rt_audio::AudioCallback {
public:
    MeteredCallback(rt_audio::AudioCallback& inner, rt_audio_apps::LevelMeter& meter)
        : inner_(inner), meter_(meter) {}
    bool process_callback(const float* input, float* output, std::uint32_t frames,
                          rt_audio::CallbackInfo info) noexcept override {
        if (!inner_.process_callback(input, output, frames, info)) return false;
        meter_.observe(input, output, frames, inner_.config().channels);
        return true;
    }
    const rt_audio::StreamConfig& config() const noexcept override { return inner_.config(); }
    rt_audio::Statistics statistics() const noexcept override { return inner_.statistics(); }

private:
    rt_audio::AudioCallback& inner_;
    rt_audio_apps::LevelMeter& meter_;
};

// Passthrough wiring in the same Session shape as the AHS releases.
class PassthroughSession final : public rt_audio::ahs::Session {
public:
    explicit PassthroughSession(const rt_audio::StreamConfig& config)
        : engine_(config, processor_), worker_(engine_, handler_) {}
    rt_audio::AudioCallback& callback() noexcept override { return engine_; }
    void start() override { worker_.start(); }
    void stop() noexcept override { worker_.stop(); }
    void rethrow_if_failed() const override { worker_.rethrow_if_failed(); }
    void set_worker_realtime(rt_audio::RealtimeRequest request, rt_audio::RealtimeApply apply) override {
        worker_.set_realtime(std::move(request), apply);
    }
    rt_audio::RealtimeLevel worker_realtime_level() const noexcept override { return worker_.realtime_level(); }
    bool worker_realtime_settled() const noexcept override { return worker_.realtime_settled(); }

private:
    rt_audio::PassthroughProcessor processor_;
    rt_audio::Project2 engine_;
    rt_audio::NoopAnalysisHandler handler_;
    rt_audio::AnalysisWorker worker_;
};

// Waits briefly for the worker thread to apply its priority, then prints the result.
template <class Settled, class Level>
void report_worker_priority(bool requested, Settled settled, Level level) {
    if (!requested) {
        std::cout << "Worker priority: normal (requested)\n";
        return;
    }
    const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(500);
    while (!settled() && std::chrono::steady_clock::now() < until) {
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    const auto reached = level();
    if (reached == rt_audio::RealtimeLevel::none) {
        std::cerr << "warning: worker real-time priority unavailable; running at normal priority\n";
    }
    std::cout << "Worker priority: " << rt_audio::to_string(reached) << '\n';
}

void print_statistics(const rt_audio::Statistics& stats) {
    std::cout << "callbacks=" << stats.callbacks << " frames=" << stats.processed_frames
              << " analysis_dropped=" << stats.analysis_dropped
              << " commands_dropped=" << stats.commands_dropped
              << " commands_rejected=" << stats.commands_rejected
              << " commands_applied=" << stats.commands_applied
              << " commands_late=" << stats.commands_late
              << " input_missing=" << stats.input_missing
              << " invalid_callbacks=" << stats.invalid_callbacks
              << " input_overflows=" << stats.input_overflows
              << " output_underflows=" << stats.output_underflows << '\n';
}

int run(const Options& options) {
    if (options.list_devices) {
        list_devices();
        return 0;
    }

    const bool passthrough = options.processor == "passthrough";
    // Session creation prepares the processor, which validates the format.
    auto session = passthrough
                       ? std::unique_ptr<rt_audio::ahs::Session>(
                             std::make_unique<PassthroughSession>(options.config))
                       : rt_audio::ahs::make_session(options.processor, options.config,
                                                     options.gain);
    // Declared after the session: exception unwinding stops device callbacks first.
    std::unique_ptr<TestLoop> test_loop;
    if (options.test_band_hz > 0.0) {
        test_loop = std::make_unique<TestLoop>(session->callback(), options.test_band_hz, options.test_gain,
                                               options.test_ramp_s);
        std::cout << "Test loop: band " << options.test_band_hz << " Hz, gain " << options.test_gain
                  << (options.test_ramp_s > 0 ? ", ramp " : "")
                  << (options.test_ramp_s > 0 ? std::to_string(options.test_ramp_s) + " s" : "") << '\n';
    }
    rt_audio::AudioCallback& processed = test_loop ? static_cast<rt_audio::AudioCallback&>(*test_loop)
                                                   : session->callback();
    rt_audio_apps::LevelMeter meter(options.config.sample_rate);
    MeteredCallback metered(processed, meter);
    rt_audio::AudioCallback& callback = options.levels ? static_cast<rt_audio::AudioCallback&>(metered)
                                                       : processed;
    rt_audio::PortAudioDevice device(callback,
                                     {options.input_device, options.output_device,
                                      options.latency_ms / 1000.0});
    const auto& info = device.info();
    std::cout << "Input: " << info.input_name
              << "\nOutput: " << info.output_name
              << "\nRequested: " << info.requested.sample_rate << " Hz, " << info.requested.channels
              << " channel(s), " << info.requested.frames_per_buffer << " frames/callback"
              << "\nSuggested latency: input=" << info.suggested_input_latency * 1000.0
              << " ms output=" << info.suggested_output_latency * 1000.0 << " ms\n";
    if (info.has_reported_latency) {
        std::cout << "PortAudio reported: " << info.sample_rate << " Hz, input=" << info.input_latency * 1000.0
                  << " ms output=" << info.output_latency * 1000.0
                  << " ms (not a measured acoustic round-trip latency)\n";
    }
    if (passthrough) {
        std::cout << "Passthrough only. Use headphones.";
    } else {
        const auto name = options.processor == "latest" ? rt_audio::ahs::releases().back().name
                                                        : std::string_view(options.processor);
        std::cout << "AHS release " << name << ", output gain " << options.gain << '.';
    }
    if (options.seconds == 0.0) std::cout << " Running until stopped; Ctrl-C to stop.\n";
    else std::cout << " Running for " << options.seconds << " seconds; Ctrl-C to stop.\n";

    if (options.realtime_worker) {
        // Worker period = one callback (the worker receives one tap per callback).
        session->set_worker_realtime(
            {options.config.frames_per_buffer / options.config.sample_rate, device.io_workgroup()},
            &rt_audio::apply_realtime);
    }
    std::signal(SIGINT, request_stop);
    session->start();
    report_worker_priority(options.realtime_worker, [&] { return session->worker_realtime_settled(); },
                           [&] { return session->worker_realtime_level(); });
    std::cout.flush(); // header before stats when stdout is a pipe (console, CLI)
    device.start();
    const auto stats_interval = std::chrono::duration_cast<std::chrono::steady_clock::duration>(
        std::chrono::duration<double, std::milli>(options.stats_interval_ms));
    auto next_stats = std::chrono::steady_clock::now() + stats_interval;
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::duration<double>(options.seconds);
    bool stopped_early = false;
    const bool unlimited = options.seconds == 0.0;
    while (!stop_requested && (unlimited || std::chrono::steady_clock::now() < deadline)) {
        if (!device.is_active()) {
            stopped_early = true;
            break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
        if (test_loop && options.test_ramp_s > 0.0 && test_loop->onset_gain() >= 0.0) {
            std::this_thread::sleep_for(std::chrono::milliseconds(300));
            break; // threshold found; the loop is muted
        }
        if (options.levels) {
            meter.print(std::cout);
            std::cout.flush();
        }
        if (options.stats_interval_ms > 0 && std::chrono::steady_clock::now() >= next_stats) {
            print_statistics(session->callback().statistics());
            std::cout.flush();
            next_stats += stats_interval;
        }
    }
    device.stop();
    session->stop();
    if (test_loop && options.test_ramp_s > 0.0) {
        const double g = test_loop->onset_gain();
        if (g >= 0.0) std::cout << "TEST onset_gain=" << g << " (" << 20.0 * std::log10(g) << " dB)\n";
        else std::cout << "TEST no_howl\n";
    }
    print_statistics(session->callback().statistics());
    session->rethrow_if_failed();
    if (device.aborted()) {
        throw std::runtime_error("Audio callback rejected an invalid host buffer");
    }
    if (stopped_early) throw std::runtime_error("Audio device stream stopped before the requested duration");
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        const auto options = parse_options(argc, argv);
        if (options.help) {
            print_usage();
            return 0;
        }
        return run(options);
    } catch (const std::exception& error) {
        std::cerr << "project2_live: " << error.what() << '\n';
        return 1;
    }
}
