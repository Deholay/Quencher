# f01 C++ 核心來源對照

技術驗證，非合約交付。KCS／廖廷霖；Codex 實作，待 Claude 獨立審計。
依工作單 D（審計 03e8309b9b24cf9888a7bc1508757f64799fc1ca），基底
4475aa67a47c946d17658d2f3a6d03ab17767f71。本文件單獨先提交，再實作。

Python f01 來源 commit：6c517b5a6d77fa07c8b4e71288b67dfdab7aca3b。
三個凍結來源：
- scripts/item3_v25x5_f01.py：433aa30574b7848275b0255faf3ff85e2926a3c0fafde089ffe4ad35d6508551
- scripts/item3_v25x4_eos.py：c9c88a33b232558d1c7a890fa2aa645f3f7b21027ec9acb56524027581f27235
- scripts/item3_v25x2_mask.py：b15a3cef854720e6da77c38f80c9c7231de328dad0429740f1a906941a19f27d

從已簽收 0998285dd6f490026d935f6f98de9ab09d5a6d8e 的
item3/cpp/kcs-e01-c7e89d818/core.hpp、core.cpp 複製，自寫 radix-2 FFT 沿用，
沒有複製鄒同學程式。差異限：namespace 改 kcs_f01；移除能量提早釋放分支、
release_power_ratio、energy_released 診斷欄及只服務該分支的 reference_power_／計算。
其他介面維持 Core16k、tick、reset、begin_flush、counters、last_episode、
last_action、last_frame、ok；既有 e01 所有檔案不改。

對照固定以 -std=c++20 -O2，不開 fast-math。Python f01 為參考，事件、動作、
全部 counters 要完全相同；double 最大誤差門檻 1e-6，不要求整體逐位元相同。
reset 對新實例逐位元相同，核心 new/new[] 呼叫數 0；沿用原九段合成訊號，
另加有足夠尾段的短促聲，需與 e01 輸出不同且每次事件作用索引皆完整 1..20。
正常即時串流不呼叫 begin_flush；離線 begin_flush 後送 256 個零。
非有限輸入回傳 NaN 並鎖存失敗，須 reset 恢復。核心名義延遲 256 點／16 ms。

本輪只合成對照，不用素材、不評分、不計時、不開裝置；不是引擎整合或實機延遲證明。
