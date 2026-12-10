#pragma once

// Same as rt_audio/project2/realtime.hpp (components are standalone; kept in step).
// Real-time scheduling for the background worker thread (never the audio callback,
// whose priority the host audio API owns). Best effort: when nothing can be applied
// the worker runs exactly as before at normal priority.
//
//   macOS : THREAD_TIME_CONSTRAINT_POLICY (period = hop), then join the audio
//           device's IO workgroup when one is given (keeps the thread scheduled with
//           the device's IO thread). Level: workgroup, or time_constraint alone.
//   Linux : SCHED_FIFO.
//   other : none.

namespace rt_audio::project3 {

enum class RealtimeLevel { none, time_constraint, workgroup, sched_fifo };

[[nodiscard]] const char* to_string(RealtimeLevel level) noexcept;

// What a worker asks for. period_s > 0 enables it. workgroup is an os_workgroup_t
// (from PortAudioDevice::io_workgroup()) or null; the request retains it, so the
// device may be destroyed first.
class RealtimeRequest {
public:
    RealtimeRequest() noexcept = default;
    RealtimeRequest(double period_s, void* workgroup) noexcept;
    RealtimeRequest(const RealtimeRequest& other) noexcept;
    RealtimeRequest& operator=(const RealtimeRequest& other) noexcept;
    ~RealtimeRequest();

    [[nodiscard]] bool enabled() const noexcept { return period_s_ > 0.0; }
    [[nodiscard]] double period_s() const noexcept { return period_s_; }
    [[nodiscard]] void* workgroup() const noexcept { return workgroup_; }

private:
    double period_s_ = 0.0;
    void* workgroup_ = nullptr;
};

// Applies the request to the calling thread and returns the level reached (none on
// failure; never throws). A thread that joined a workgroup must call
// leave_realtime() on the same thread before it exits.
using RealtimeApply = RealtimeLevel (*)(const RealtimeRequest&) noexcept;
[[nodiscard]] RealtimeLevel apply_realtime(const RealtimeRequest& request) noexcept;
void leave_realtime() noexcept;

} // namespace rt_audio::project3
