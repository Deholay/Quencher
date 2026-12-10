// Tests for apps/level_meter.hpp (the --levels meter of project2_live / project3_live).
#include "../level_meter.hpp"

#include <cmath>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
#define CHECK(condition) do { if (!(condition)) throw std::runtime_error( \
    std::string(__func__) + ": " #condition " at " + std::to_string(__LINE__)); } while (false)

std::vector<std::string> lines(rt_audio_apps::LevelMeter& meter) {
    std::ostringstream out;
    meter.print(out);
    std::vector<std::string> result;
    std::istringstream in(out.str());
    for (std::string line; std::getline(in, line);) result.push_back(line);
    return result;
}

// 48 kHz, 20 ms -> 960 frames per window.
void prints_peaks_in_dbfs() {
    rt_audio_apps::LevelMeter meter(48000.0);
    std::vector<float> in(960, 0.5F), out(960, 0.0F);
    meter.observe(in.data(), out.data(), 960, 1);
    meter.observe(nullptr, in.data(), 960, 1);
    const auto l = lines(meter);
    CHECK(l.size() == 2);
    CHECK(l[0] == "level -6.0 -100.0");
    CHECK(l[1] == "level -100.0 -6.0");
    CHECK(lines(meter).empty());
}

// Q-6: a diverging processor (inf/NaN samples) must not print "inf"/"nan": the console
// parses these lines into JSON.
void non_finite_samples_stay_in_range() {
    const float inf = std::numeric_limits<float>::infinity(), nan = std::numeric_limits<float>::quiet_NaN();
    rt_audio_apps::LevelMeter meter(48000.0);
    std::vector<float> a(960, inf), b(960, nan), c(960, -inf);
    meter.observe(a.data(), b.data(), 960, 1);
    meter.observe(b.data(), c.data(), 960, 1);
    const auto l = lines(meter);
    CHECK(l.size() == 2);
    for (const auto& line : l) {
        CHECK(line.find("inf") == std::string::npos);
        CHECK(line.find("nan") == std::string::npos);
    }
    CHECK(l[0] == "level 100.0 -100.0");
    CHECK(l[1] == "level -100.0 100.0");
}

// A reader that fell far behind skips to the newest half ring, never re-reads a slot.
void slow_reader_skips_old_windows() {
    rt_audio_apps::LevelMeter meter(48000.0);
    std::vector<float> x(960, 1.0F);
    for (int i = 0; i < 1000; ++i) meter.observe(x.data(), x.data(), 960, 1);
    const auto l = lines(meter);
    CHECK(l.size() == 128);
    CHECK(l.front() == "level 0.0 0.0");
}
} // namespace

int main() {
    try {
        prints_peaks_in_dbfs();
        non_finite_samples_stay_in_range();
        slow_reader_skips_old_windows();
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << error.what() << '\n';
        return 1;
    }
    std::cout << "level_meter_tests: 3 passed\n";
    return 0;
}
