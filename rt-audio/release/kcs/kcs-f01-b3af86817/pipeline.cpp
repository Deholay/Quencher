#include "pipeline.hpp"

#include <cmath>
#include <numbers>

namespace rt_audio::kcs::f01_b3af86817 {

namespace {

// np.sinc: sin(pi*y)/(pi*y), y = 1e-20 at 0.
double sinc(double x) noexcept {
    const double y = std::numbers::pi * (x == 0.0 ? 1.0e-20 : x);
    return std::sin(y) / y;
}

// Modified Bessel I0 by power series (np.i0 uses Cephes Chebyshev; differs in last bits).
double bessel_i0(double x) noexcept {
    double sum = 1.0, term = 1.0;
    for (int k = 1; k < 200; ++k) {
        term *= (x / (2.0 * k)) * (x / (2.0 * k));
        sum += term;
        if (term < 1.0e-18 * sum) break;
    }
    return sum;
}

} // namespace

Pipeline48k::Pipeline48k() noexcept {
    // item3_rt_host.rate_taps(): 61 taps, 7 kHz at 48 kHz, Kaiser beta 5, DC-normalised.
    const double cutoff = 7000.0 / 48000.0;
    const double alpha = (fir_taps - 1) / 2.0;
    double sum = 0.0;
    for (std::uint32_t k = 0; k < fir_taps; ++k) {
        const double n = static_cast<double>(k) - 30.0;
        const double ratio = (k - alpha) / alpha;
        const double window = bessel_i0(5.0 * std::sqrt(1.0 - ratio * ratio)) / bessel_i0(5.0);
        down_taps_[k] = 2.0 * cutoff * sinc(2.0 * cutoff * n) * window;
        sum += down_taps_[k];
    }
    for (std::uint32_t k = 0; k < fir_taps; ++k) {
        down_taps_[k] /= sum;
        up_taps_[k] = 3.0 * down_taps_[k];
    }
    reset();
}

void Pipeline48k::reset() noexcept {
    down_.fill(0.0);
    up_.fill(0.0);
    down_head_ = up_head_ = 0;
    position_ = 0;
    core_.reset();
}

double Pipeline48k::filter(const std::array<double, fir_taps>& taps, std::array<double, fir_taps>& history,
                           int& head, double x) noexcept {
    history[static_cast<std::size_t>(head)] = x;
    head = (head + 1) % static_cast<int>(fir_taps);
    double y = 0.0;
    for (std::uint32_t k = 0; k < fir_taps; ++k) {
        y += taps[k] * history[(static_cast<std::uint32_t>(head) + fir_taps - 1 - k) % fir_taps];
    }
    return y;
}

float Pipeline48k::tick(float x) noexcept {
    // V23Stream48k._through/_expand: global phase, core sees every third filtered sample.
    const double down = filter(down_taps_, down_, down_head_, static_cast<double>(x));
    const double core = position_ % 3 == 0 ? core_.tick(down) : 0.0;
    ++position_;
    return static_cast<float>(filter(up_taps_, up_, up_head_, core));
}

} // namespace rt_audio::kcs::f01_b3af86817
