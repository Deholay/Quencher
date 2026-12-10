#pragma once

#include <rt_audio/project2/analysis.hpp>
#include <rt_audio/project2/realtime.hpp>

#include <atomic>
#include <exception>
#include <thread>

namespace rt_audio {

template <class Protocol>
class Engine;

template <class Protocol>
class Worker final {
public:
    using Handler = typename Protocol::Handler;
    Worker(Engine<Protocol>& engine, Handler& handler) noexcept;
    ~Worker();
    Worker(const Worker&) = delete;
    Worker& operator=(const Worker&) = delete;
    // Control-thread lifecycle only. One start per worker instance.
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
    // Call after stop(); propagates detector errors outside the audio callback.
    void rethrow_if_failed() const;

private:
    void run() noexcept;
    Engine<Protocol>& engine_;
    Handler& handler_;
    std::atomic<bool> running_{false};
    std::atomic<bool> failed_{false};
    std::atomic<RealtimeLevel> realtime_level_{RealtimeLevel::none};
    std::atomic<bool> realtime_settled_{false};
    RealtimeRequest realtime_;
    RealtimeApply realtime_apply_ = &apply_realtime;
    bool started_ = false;
    std::thread thread_;
    std::exception_ptr failure_;
};

struct DefaultProtocol;
// Definitions live in detail/worker_impl.hpp; worker.cpp instantiates this one.
using AnalysisWorker = Worker<DefaultProtocol>;
extern template class Worker<DefaultProtocol>;

} // namespace rt_audio
