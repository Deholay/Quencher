// 技術驗證，非合約交付。Frozen f01 translated; no Quencher source copied.
#include "core.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <numbers>

namespace kcs_f01 {
namespace {
template<std::size_t N> double median(std::array<double,N> values) noexcept {
    // Fixed-size insertion sort: no implementation-dependent heap use.
    for (std::size_t i=1; i<N; ++i) {
        const double value=values[i];
        std::size_t j=i;
        while (j>0 && values[j-1]>value) { values[j]=values[j-1]; --j; }
        values[j]=value;
    }
    if constexpr (N%2) return values[N/2];
    else return (values[N/2-1]+values[N/2])/2.0;
}
double power(const std::array<double,129>& values) noexcept {
    double sum=0.0;
    for (double v: values) sum+=v*v;
    return sum;
}
}
Core16k::Core16k() noexcept {
    for (int i=0; i<frame_length; ++i)
        window_[i]=0.5-0.5*std::cos(2*std::numbers::pi_v<double>*i/frame_length);
    for (int i=0; i<frame_length/2; ++i) {
        const double angle=-2*std::numbers::pi_v<double>*i/frame_length;
        twiddle_[i]={std::cos(angle),std::sin(angle)};
    }
    floor_gain_=std::pow(10.0,floor_db/20.0);
    reset();
}
void Core16k::reset() noexcept {
    input_.fill(0); history_={}; history_power_.fill(0); detector_history_={};
    ola_.fill(0); weight_.fill(0); reference_.fill(0);
    input_pos_=history_pos_=history_size_=detector_pos_=detector_size_=active_=0;
    flush_remaining_=0; clock_=eos_n_=0; episode_id_=0;
    flushing_=failed_=false; counters_={}; last_episode_={}; last_action_={}; last_frame_={};
}
void Core16k::fft(std::array<std::complex<double>,256>& data, bool inverse) const noexcept {
    for (unsigned i=0; i<256; ++i) {
        unsigned rev=0, bits=i;
        for (int b=0; b<8; ++b) { rev=(rev<<1)|(bits&1); bits>>=1; }
        if (i<rev) std::swap(data[i],data[rev]);
    }
    for (int size=2; size<=256; size*=2) {
        const int half=size/2, step=256/size;
        for (int start=0; start<256; start+=size) {
            for (int k=0; k<half; ++k) {
                const auto w=inverse? std::conj(twiddle_[k*step]):twiddle_[k*step];
                const auto t=w*data[start+k+half], u=data[start+k];
                data[start+k]=u+t; data[start+k+half]=u-t;
            }
        }
    }
    if (inverse) for (auto& v: data) v/=256.0;
}
void Core16k::frame(std::int64_t end) noexcept {
    const auto start=end-frame_length;
    std::array<std::complex<double>,256> spectrum{};
    for (int i=0; i<256; ++i) spectrum[i]=input_[(input_pos_+i)%256]*window_[i];
    fft(spectrum,false);
    Spectrum amplitude{}, gain{}; gain.fill(1.0);
    for (int i=0; i<129; ++i) amplitude[i]=std::hypot(spectrum[i].real(),spectrum[i].imag());
    const double spectral_power=power(amplitude);
    bool active_this_frame=false, forced_release=false;
    last_frame_={}; last_frame_.end=end;
    if (detector_size_==2) {
        std::array<double,128> ratios{};
        for (int i=1; i<129; ++i) ratios[i-1]=amplitude[i]/(detector_history_[detector_pos_][i]+detector_epsilon);
        last_frame_.feature=median(ratios);
        last_frame_.threshold_margin=last_frame_.feature-detector_threshold;
        last_frame_.feature_valid=true;
    }
    if (start<0 || history_size_<history_frames) ++counters_.startup_frames;
    else {
        if (active_) {
            if (active_>=max_active_frames) {
                ++counters_.max_hold_releases; forced_release=true; active_=0;
            }
        }
        if (!active_ && !forced_release) {
            Spectrum reference{};
            for (int i=0; i<129; ++i) {
                std::array<double,17> column{};
                for (int j=0; j<17; ++j) column[j]=history_[j][i];
                reference[i]=median(column);
            }
            bool nonzero=true;
            for (double p: history_power_) nonzero=nonzero && p>epsilon;
            const bool triggered=last_frame_.feature_valid && last_frame_.feature>detector_threshold;
            if (nonzero && triggered && (!flushing_ || end<=eos_n_)) {
                reference_=reference;
                ++counters_.triggers; ++episode_id_;
                last_episode_={start,end,last_frame_.feature}; active_this_frame=true;
            }
        } else if (active_) active_this_frame=true;
        if (active_this_frame) {
            ++active_;
            int attenuated=0;
            for (int i=0; i<129; ++i) {
                gain[i]=std::max(floor_gain_,std::min(1.0,beta*reference_[i]/(amplitude[i]+epsilon)));
                if (i==0) gain[i]=1.0;
                if (gain[i]<1.0) ++attenuated;
            }
            ++counters_.active_frames; last_action_={start,active_,attenuated};
        }
    }
    if (start>=0) {
        detector_history_[detector_pos_]=amplitude;
        detector_pos_=(detector_pos_+1)%2; detector_size_=std::min(2,detector_size_+1);
    }
    if (start>=0 && !active_this_frame) {
        history_[history_pos_]=amplitude; history_power_[history_pos_]=spectral_power;
        history_pos_=(history_pos_+1)%17; history_size_=std::min(17,history_size_+1);
    }
    for (int i=0; i<129; ++i) spectrum[i]*=gain[i];
    spectrum[0]={spectrum[0].real(),0}; spectrum[128]={spectrum[128].real(),0};
    for (int i=129; i<256; ++i) spectrum[i]=std::conj(spectrum[256-i]);
    fft(spectrum,true);
    const int first=static_cast<int>(std::max<std::int64_t>(0,-start));
    for (int i=first; i<256; ++i) {
        const auto index=static_cast<std::size_t>((start+i)%512);
        ola_[index]+=spectrum[i].real()*window_[i]; weight_[index]+=window_[i]*window_[i];
    }
    ++counters_.frames;
}
bool Core16k::begin_flush() noexcept {
    if (failed_ || flushing_) { failed_=true; return false; }
    eos_n_=clock_; flushing_=true; flush_remaining_=latency_samples; return true;
}
double Core16k::tick(double value) noexcept {
    const double invalid=std::numeric_limits<double>::quiet_NaN();
    if (failed_ || !std::isfinite(value) || (flushing_ && (flush_remaining_==0 || value!=0.0))) {
        failed_=true; return invalid;
    }
    input_[input_pos_]=value; input_pos_=(input_pos_+1)%256;
    const auto received=clock_+1;
    if (received%hop==0) frame(received);
    const auto source=clock_-latency_samples;
    double result=0;
    if (source>=0) {
        const auto index=static_cast<std::size_t>(source%512);
        if (weight_[index]<=0) { failed_=true; return invalid; }
        result=ola_[index]/weight_[index]; ola_[index]=weight_[index]=0;
    }
    ++clock_; if (flushing_) --flush_remaining_;
    if (!std::isfinite(result)) { ++counters_.nonfinite; failed_=true; return invalid; }
    return result;
}
} // namespace kcs_f01
