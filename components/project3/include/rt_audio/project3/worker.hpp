#pragma once

#include <rt_audio/project3/engine.hpp>
#include <rt_audio/project3/realtime.hpp>

#include <exception>
#include <thread>

namespace rt_audio::project3 {

// Single-use worker, control-thread lifecycle. Engine and processor must outlive
// it. Stop/destroy the device BEFORE stopping/destroying the worker or engine.
class ProcessingWorker final {
public:
    ProcessingWorker(Engine& engine, AudioProcessor& processor) noexcept;
    ~ProcessingWorker();
    ProcessingWorker(const ProcessingWorker&) = delete;
    ProcessingWorker& operator=(const ProcessingWorker&) = delete;
    // Optional, before start(): the worker thread applies it to itself when it starts
    // (apply = apply_realtime; tests inject failures). Failure leaves it at normal
    // priority and changes nothing else.
    void set_realtime(RealtimeRequest request, RealtimeApply apply = &apply_realtime);
    // none until the thread has applied the request (or if it was not requested).
    [[nodiscard]] RealtimeLevel realtime_level() const noexcept;
    // True once the worker thread has finished applying (or skipping) the request.
    [[nodiscard]] bool realtime_settled() const noexcept;
    void start();
    void stop() noexcept;
    [[nodiscard]] bool failed() const noexcept;
    void rethrow_if_failed() const; // after stop()

private:
    void run() noexcept;
    Engine& engine_;
    AudioProcessor& processor_;
    std::atomic<bool> running_{false}, failed_{false};
    std::atomic<RealtimeLevel> realtime_level_{RealtimeLevel::none};
    std::atomic<bool> realtime_settled_{false};
    RealtimeRequest realtime_;
    RealtimeApply realtime_apply_ = &apply_realtime;
    bool started_ = false;
    std::thread thread_;
    std::exception_ptr failure_;
};

} // namespace rt_audio::project3
