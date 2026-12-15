// 技術驗證，非合約交付。Test executable only; not an engine interface.
#include "core.hpp"
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <new>
#include <vector>

namespace { std::size_t allocations=0; }
void* operator new(std::size_t n) { ++allocations; if (auto p=std::malloc(n?n:1)) return p; throw std::bad_alloc(); }
void* operator new[](std::size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p,std::size_t) noexcept { std::free(p); }
void operator delete[](void* p,std::size_t) noexcept { std::free(p); }

int main(int argc,char** argv) {
    if (argc!=3) { std::cerr<<"usage: equiv_main input.f64 output.f64\n"; return 2; }
    std::ifstream in(argv[1],std::ios::binary|std::ios::ate);
    if (!in) return 2;
    const auto bytes=in.tellg();
    if (bytes<0 || bytes%8!=0) return 2;
    std::vector<double> input(static_cast<std::size_t>(bytes)/8);
    in.seekg(0); in.read(reinterpret_cast<char*>(input.data()),bytes);
    if (!in && bytes!=0) return 2;
    std::vector<double> output(input.size()+kcs_f01::Core16k::latency_samples);
    kcs_f01::Core16k core;
    std::size_t core_allocations=0;
    std::cout<<std::setprecision(17);
    auto checked_tick=[&](double x) {
        const auto before=allocations;
        const double y=core.tick(x);
        core_allocations+=allocations-before;
        return y;
    };
    auto checked_flush=[&]() {
        const auto before=allocations;
        const bool ok=core.begin_flush();
        core_allocations+=allocations-before;
        return ok;
    };
    auto checked_reset=[&]() {
        const auto before=allocations; core.reset(); core_allocations+=allocations-before;
    };
    kcs_f01::Counters previous{};
    for (std::size_t i=0; i<output.size(); ++i) {
        if (i==input.size() && !checked_flush()) return 3;
        output[i]=checked_tick(i<input.size()?input[i]:0.0);
        if (!core.ok() || !std::isfinite(output[i])) return 3;
        const auto c=core.counters();
        if (c.triggers!=previous.triggers) {
            const auto e=core.last_episode();
            std::cout<<"{\"type\":\"episode\",\"start\":"<<e.start<<",\"end\":"<<e.end
                <<",\"detector_feature\":"<<e.detector_feature<<"}\n";
        }
        if (c.active_frames!=previous.active_frames) {
            const auto a=core.last_action();
            std::cout<<"{\"type\":\"action\",\"start\":"<<a.start<<",\"active_index\":"<<a.active_index
                <<",\"attenuated_bins\":"<<a.attenuated_bins<<"}\n";
        }
        if (c.frames!=previous.frames) {
            const auto f=core.last_frame();
            std::cout<<"{\"type\":\"frame\",\"end\":"<<f.end<<",\"feature\":";
            if (f.feature_valid) std::cout<<f.feature; else std::cout<<"null";
            std::cout<<",\"threshold_margin\":";
            if (f.feature_valid) std::cout<<f.threshold_margin; else std::cout<<"null";
            std::cout<<"}\n";
        }
        previous=c;
    }
    std::ofstream out(argv[2],std::ios::binary);
    out.write(reinterpret_cast<const char*>(output.data()),static_cast<std::streamsize>(output.size()*8));
    out.close(); if (!out) return 2;
    std::cout<<"{\"type\":\"counters\",\"frames\":"<<previous.frames
        <<",\"startup_frames\":"<<previous.startup_frames<<",\"triggers\":"<<previous.triggers
        <<",\"active_frames\":"<<previous.active_frames<<",\"max_hold_releases\":"<<previous.max_hold_releases
        <<",\"nonfinite\":"<<previous.nonfinite<<"}\n";
    // Replay on reset core and fresh core; allocation accounting excludes host I/O.
    checked_reset(); kcs_f01::Core16k fresh;
    bool reset_identical=true;
    for (std::size_t i=0; i<output.size(); ++i) {
        if (i==input.size()) {
            if (!checked_flush() || !fresh.begin_flush()) return 3;
        }
        const double value=i<input.size()?input[i]:0.0;
        const double a=checked_tick(value), b=fresh.tick(value);
        reset_identical=reset_identical && std::memcmp(&a,&b,sizeof(double))==0
            && std::memcmp(&a,&output[i],sizeof(double))==0
            && core.counters()==fresh.counters() && core.last_episode()==fresh.last_episode()
            && core.last_action()==fresh.last_action();
    }
    bool lifecycle=std::isnan(checked_tick(0.0)) && !core.ok();
    checked_reset(); lifecycle=lifecycle && checked_flush() && !checked_flush() && !core.ok();
    checked_reset(); lifecycle=lifecycle && std::isnan(checked_tick(std::numeric_limits<double>::infinity())) && !core.ok();
    checked_reset(); lifecycle=lifecycle && checked_flush() && std::isnan(checked_tick(1.0)) && !core.ok();
    std::cout<<"{\"type\":\"checks\",\"reset_bit_identical\":"<<(reset_identical?"true":"false")
        <<",\"lifecycle\":"<<(lifecycle?"true":"false")<<",\"core_new_calls\":"<<core_allocations
        <<",\"core_size_bytes\":"<<sizeof(core)<<",\"latency_samples\":"<<core.latency_samples<<"}\n";
    return reset_identical && lifecycle && core_allocations==0?0:4;
}
