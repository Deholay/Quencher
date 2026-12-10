// Offline closed-loop run of a P2 release on the real rt-audio engine, used by
// Quencher's offline A/B. Audio I/O is raw float32 files; the result is one JSON line.
//
//   ahs_offline <release|passthrough> <src.f32> <path.f32> <g1_db> <g2_db> <step_s> <frames> <out_prefix>
//
// mic = src + g(t) * (path * speaker); g = g1 before step_s, g2 after. Writes
// <out_prefix>_mic.f32, _spk.f32 (engine output clipped to +-1) and _cb_us.f32.
#include <rt_audio/ahs.hpp>
#include <rt_audio/project2.hpp>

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

using clk = std::chrono::steady_clock;
constexpr double rate = 48000.0;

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

double us(clk::time_point a, clk::time_point b) {
    return std::chrono::duration<double, std::micro>(b - a).count();
}

// {"mean":..,"p50":..,"p99":..,"max":..,"n":..}
std::string summary(std::vector<double> v) {
    if (v.empty()) return "null";
    double sum = 0;
    for (double x : v) sum += x;
    std::sort(v.begin(), v.end());
    char buf[200];
    std::snprintf(buf, sizeof buf, "{\"mean\":%.4f,\"p50\":%.4f,\"p99\":%.4f,\"max\":%.3f,\"n\":%zu}",
                  sum / static_cast<double>(v.size()), v[v.size() / 2], v[v.size() * 99 / 100],
                  v.back(), v.size());
    return buf;
}

// Passthrough wired like a release session.
class PassthroughSession final : public rt_audio::ahs::Session {
public:
    explicit PassthroughSession(const rt_audio::StreamConfig& c)
        : engine_(c, processor_), worker_(engine_, handler_) {}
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

std::unique_ptr<rt_audio::ahs::Session> open(const std::string& name, const rt_audio::StreamConfig& c) {
    if (name == "passthrough") return std::make_unique<PassthroughSession>(c);
    return rt_audio::ahs::make_session(name, c, 1.0F); // unity gain: loop gain set by path
}

// Closed loop at 48 kHz, callbacks back to back. The speaker history seen by the
// path is one callback old (device buffering), so the loop is causal for any path.
int loop(char** a) {
    const std::string name = a[1];
    const auto src = load(a[2]);
    const auto path = load(a[3]);
    const double g1 = std::pow(10.0, std::stod(a[4]) / 20.0), g2 = std::pow(10.0, std::stod(a[5]) / 20.0);
    const auto step = static_cast<long>(std::stod(a[6]) * rate);
    const auto frames = static_cast<std::uint32_t>(std::stoi(a[7]));
    const std::string out = a[8];
    if (frames < 1 || frames > 4096) throw std::invalid_argument("frames must be 1..4096");
    auto session = open(name, rt_audio::StreamConfig{rate, 1, frames});
    const long n = static_cast<long>(src.size()) / frames * frames;
    std::vector<float> mic(n), spk(n), cb_us;
    cb_us.reserve(static_cast<std::size_t>(n / frames));
    session->start();
    for (long s = 0; s < n; s += frames) {
        const double g = s < step ? g1 : g2;
        for (long i = s; i < s + frames; ++i) {
            double fb = 0;
            for (std::size_t k = 0; k < path.size(); ++k) {
                const long j = i - static_cast<long>(frames) - static_cast<long>(k);
                if (j < 0) break;
                if (j < s) fb += path[k] * spk[static_cast<std::size_t>(j)];
            }
            mic[static_cast<std::size_t>(i)] = src[static_cast<std::size_t>(i)] + static_cast<float>(g * fb);
        }
        const auto t0 = clk::now();
        if (!session->callback().process_callback(&mic[static_cast<std::size_t>(s)], &spk[static_cast<std::size_t>(s)], frames)) {
            throw std::runtime_error("callback rejected");
        }
        cb_us.push_back(static_cast<float>(us(t0, clk::now())));
        for (long i = s; i < s + frames; ++i) {
            auto& y = spk[static_cast<std::size_t>(i)];
            y = std::isfinite(y) ? std::clamp(y, -1.0F, 1.0F) : 0.0F;
        }
    }
    session->stop();
    session->rethrow_if_failed();
    save(out + "_mic.f32", mic);
    save(out + "_spk.f32", spk);
    save(out + "_cb_us.f32", cb_us);
    const auto st = session->callback().statistics();
    std::vector<double> d(cb_us.begin(), cb_us.end());
    std::printf("{\"release\":\"%s\",\"commands_late\":%llu,\"callbacks\":%llu,\"analysis_dropped\":%llu,"
                "\"commands_dropped\":%llu,\"commands_applied\":%llu,\"callback_us\":%s}\n",
                name.c_str(), static_cast<unsigned long long>(st.commands_late),
                static_cast<unsigned long long>(st.callbacks), static_cast<unsigned long long>(st.analysis_dropped),
                static_cast<unsigned long long>(st.commands_dropped), static_cast<unsigned long long>(st.commands_applied),
                summary(d).c_str());
    return 0;
}

} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 9) return loop(argv);
        std::fprintf(stderr, "usage: ahs_offline <release|passthrough> <src.f32> <path.f32> <g1_db> <g2_db> "
                             "<step_s> <frames> <out_prefix>\n");
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "ahs_offline: %s\n", e.what());
        return 1;
    }
}
