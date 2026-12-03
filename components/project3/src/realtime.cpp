#include <rt_audio/project3/realtime.hpp>

#include <algorithm>
#include <cstdint>

#if defined(__APPLE__)
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <mach/thread_policy.h>
#include <os/workgroup.h>
#elif defined(__linux__)
#include <pthread.h>
#include <sched.h>
#endif

namespace rt_audio::project3 {

const char* to_string(RealtimeLevel level) noexcept {
    switch (level) {
    case RealtimeLevel::time_constraint: return "time_constraint";
    case RealtimeLevel::workgroup: return "workgroup";
    case RealtimeLevel::sched_fifo: return "sched_fifo";
    case RealtimeLevel::none: break;
    }
    return "none";
}

namespace {
void retain(void* workgroup) noexcept {
#if defined(__APPLE__)
    if (workgroup) os_retain(static_cast<os_workgroup_t>(workgroup));
#else
    (void)workgroup;
#endif
}
void release(void* workgroup) noexcept {
#if defined(__APPLE__)
    if (workgroup) os_release(static_cast<os_workgroup_t>(workgroup));
#else
    (void)workgroup;
#endif
}
} // namespace

RealtimeRequest::RealtimeRequest(double period_s, void* workgroup) noexcept
    : period_s_(period_s > 0.0 ? period_s : 0.0), workgroup_(workgroup) {
    retain(workgroup_);
}

RealtimeRequest::RealtimeRequest(const RealtimeRequest& other) noexcept
    : period_s_(other.period_s_), workgroup_(other.workgroup_) {
    retain(workgroup_);
}

RealtimeRequest& RealtimeRequest::operator=(const RealtimeRequest& other) noexcept {
    if (this != &other) {
        retain(other.workgroup_);
        release(workgroup_);
        period_s_ = other.period_s_;
        workgroup_ = other.workgroup_;
    }
    return *this;
}

RealtimeRequest::~RealtimeRequest() { release(workgroup_); }

#if defined(__APPLE__)
namespace {
// Membership of the calling thread (join and leave must happen on one thread).
thread_local os_workgroup_t joined = nullptr;
thread_local os_workgroup_join_token_s join_token{};

bool set_time_constraint(double period_s) noexcept {
    mach_timebase_info_data_t timebase{};
    if (mach_timebase_info(&timebase) != KERN_SUCCESS || timebase.numer == 0) return false;
    const auto ticks = [&](double seconds) {
        const double t = seconds * 1e9 * timebase.denom / timebase.numer;
        return static_cast<std::uint32_t>(std::clamp(t, 1.0, 4.0e9));
    };
    // period = hop; the worker may use up to half of it and must finish within one hop.
    // The kernel rejects computation < 50 us (measured on macOS 26.6 / Apple M5) and
    // constraint < computation, so tiny hops get those floors instead of failing.
    const double computation = std::max(period_s * 0.5, 50e-6);
    const double constraint = std::max(period_s, computation);
    thread_time_constraint_policy_data_t policy{ticks(period_s), ticks(computation), ticks(constraint), 1};
    return thread_policy_set(mach_thread_self(), THREAD_TIME_CONSTRAINT_POLICY,
                             reinterpret_cast<thread_policy_t>(&policy),
                             THREAD_TIME_CONSTRAINT_POLICY_COUNT) == KERN_SUCCESS;
}
} // namespace

RealtimeLevel apply_realtime(const RealtimeRequest& request) noexcept {
    if (!request.enabled()) return RealtimeLevel::none;
    const bool timed = set_time_constraint(request.period_s());
    if (auto* workgroup = static_cast<os_workgroup_t>(request.workgroup()); workgroup && !joined) {
        if (os_workgroup_join(workgroup, &join_token) == 0) {
            os_retain(workgroup);
            joined = workgroup;
            return RealtimeLevel::workgroup;
        }
    }
    return timed ? RealtimeLevel::time_constraint : RealtimeLevel::none;
}

void leave_realtime() noexcept {
    if (!joined) return;
    os_workgroup_leave(joined, &join_token);
    os_release(joined);
    joined = nullptr;
}

#elif defined(__linux__)

RealtimeLevel apply_realtime(const RealtimeRequest& request) noexcept {
    if (!request.enabled()) return RealtimeLevel::none;
    const int lo = sched_get_priority_min(SCHED_FIFO), hi = sched_get_priority_max(SCHED_FIFO);
    if (lo < 0 || hi < 0) return RealtimeLevel::none;
    sched_param param{};
    param.sched_priority = std::clamp(70, lo, hi);
    return pthread_setschedparam(pthread_self(), SCHED_FIFO, &param) == 0 ? RealtimeLevel::sched_fifo
                                                                           : RealtimeLevel::none;
}

void leave_realtime() noexcept {}

#else

RealtimeLevel apply_realtime(const RealtimeRequest&) noexcept { return RealtimeLevel::none; }
void leave_realtime() noexcept {}

#endif

} // namespace rt_audio::project3
