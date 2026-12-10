<center> <a href="SECURITY_SCAN.md">ENG</a> / <a href="SECURITY_SCAN_TW.md">zhTW</a> </center>

# 安全掃描報告

**結論：專案程式碼中已無未處理的中、高風險項目。**本次為重新掃描，涵蓋改為以波形為主的控制台、即時 `--levels` 音量表、`loopback_latency` 工具，以及將 AHS 版本精簡為 passthrough＋v7-minphase 等變更。人工審查這些變更後找到 1 個中風險與 2 個低風險問題，自動化工具都沒有偵測到，三者皆已修正。其中中風險與 1 個低風險各自加上了回歸測試。工具在專案程式碼中的發現均為低風險或資訊性，皆於下方逐項說明接受理由。唯一對應為中風險的工具發現位於必須維持逐位元組一致的第三方程式碼（SpeexDSP `resample.c`），經確認無害，列為第三方。上次掃描（commit `12b7b53`）的 Q-1 至 Q-5 仍維持已修正或接受的狀態，其回歸測試仍全部通過。

| | |
|---|---|
| 日期 | 2026-12-10（修正前與修正後掃描同日進行） |
| 掃描版本 | `feat/loopback-latency` a5ef58b（修正前），以及加入本報告的 commit（修正後） |
| 審查的變更 | `git diff 12b7b53..a5ef58b`：74 個檔案，+1200／−2398 行 |
| 環境 | Ubuntu 24.04.5 LTS（Linux 6.18，x86_64）、Python 3.13.18、GCC 13.3、Docker 29.9、PortAudio 19.6.0（Ubuntu `portaudio19-dev`） |
| 原始輸出 | [`security/raw/before/`](security/raw/before/) 與 [`security/raw/after/`](security/raw/after/)。上次掃描的原始輸出保留在 git 歷史的 `12b7b53`。 |

## 工具

| 工具 | 版本 | 類型 | 範圍 |
|---|---|---|---|
| Bandit | 1.9.4 | Python 靜態分析 | `quencher/ tests/ scripts/`（本專案）；`rt-audio/` 下所有 Python 另行掃描 |
| Semgrep CE | 1.189.0 | 多語言靜態分析，規則集 `p/python p/javascript p/owasp-top-ten p/secrets`（rt-audio 另加 `p/c`） | `quencher/ web/ tests/ scripts/`（20 個檔案）；`rt-audio/` 全部原始碼含 `upstream/`，不含 `build/`（修正前 113 個、修正後 114 個檔案） |
| pip-audit | 2.10.1 | 相依套件 CVE（PyPI advisory DB／OSV） | `requirements.txt` |
| Gitleaks | 8.30.1（Docker `zricethezav/gitleaks`） | 機密資訊掃描 | 修正前：至 a5ef58b 為止的 git 歷史（25 個 commit）及其工作目錄；修正後：所有 ref 的歷史（26 個 commit）與目前工作目錄 |
| Cppcheck | 2.13.0 | C/C++ 靜態分析，`--enable=warning,style,performance,portability` | `rt-audio/components`、`rt-audio/apps`、`rt-audio/notebook/*.cpp`；`rt-audio/release/` 中本專案撰寫的包裝程式（不含 `upstream/`）；`upstream/` 另以第三方身分掃描 |
| OWASP ZAP | 2.17.1（Docker `zaproxy/zap-stable`，`--network host`） | 動態掃描（DAST） | 對 `http://127.0.0.1:8765/` 執行 `zap-baseline.py` 與 `zap-full-scan.py`（爬蟲＋主動掃描）；依 [`tests/security/openapi.json`](../../tests/security/openapi.json) 對所有 `/api/v1` 端點執行 `zap-api-scan.py`（主動）；另對 `/files/p3_input.wav` 進行針對性主動掃描（路徑穿越） |
| 人工審查 | – | 依 OWASP Top 10 審查 `12b7b53` 之後的變更 | `web/index.html`、`app.js`、`app.css`（DOM XSS、`localStorage`、CSP 相容性）；`quencher/service.py`、`systems/base.py`（`parse_level`）、`systems/rtaudio.py`（引擎 stdout 解析、即時狀態中的 `levels`、引擎 argv）；C++ `apps/level_meter.hpp`、`project2_live.cpp`／`project3_live.cpp` 的 `--levels`、`components/project3/.../portaudio_device.{hpp,cpp}` 的 `CallbackObserver`、`apps/loopback_latency.cpp`；AHS `upstream/` 的搬移 |

風險等級：採用各工具自身分級。Cppcheck 沒有風險等級，對應方式為 `error` → 高、`warning` → 中、`style/performance/portability` → 低（`information` → 資訊）。人工發現依其對「僅限本機」控制台的影響評定。

## 修正前／後數量

| 工具（範圍） | 修正前 高／中／低／資訊 | 修正後 高／中／低／資訊 |
|---|---|---|
| 人工審查（`12b7b53` 之後的變更） | 0／1／2／0 | **0／0／0 未處理**（1 中＋2 低已修正） |
| Bandit（本專案） | 0／0／7／0 | 0／0／7／0（接受） |
| Semgrep（本專案，20 檔） | 0 | 0 |
| Semgrep（rt-audio 含 upstream，113／114 檔） | 0 | 0 |
| pip-audit | 0 個漏洞 | 0 個漏洞 |
| Gitleaks（歷史＋工作目錄） | 0 筆外洩 | 0 筆外洩 |
| Cppcheck（本專案：components、apps、bridges） | 0／0／9／0 | 0／0／9／0（接受） |
| Cppcheck（本專案：release 包裝程式） | 0／0／9／0 | 0／0／9／0（接受） |
| ZAP baseline | 0／0／0／2 | 0／0／0／2 |
| ZAP full scan | 0／0／0／2 | 0／0／0／2 |
| ZAP API scan | 0／0／1／1 | 0／0／1／1 |
| ZAP `/files/` 針對性掃描 | 0／0／0／2（Path Traversal：PASS） | 0／0／0／2（Path Traversal：PASS） |
| *第三方：*Cppcheck 掃描 `upstream/` | 0／2／9／1 | 0／2／9／1（第三方） |
| *第三方＋膠水程式：*Bandit 掃描 rt-audio Python | 0／0／34／0 | 0／0／34／0 |

與上次掃描相比：release 包裝程式的 Cppcheck 發現由 10 降為 9，因為 `ahs-v7-split`（C-4 `tap_capacity`）已移除。本專案 components 與 apps 的 Cppcheck 多了新檔 `loopback_latency.cpp` 的兩項 `useStlAlgorithm`。rt-audio Python 的 Bandit 由 26 增為 34，因為範圍改為整個 `rt-audio/`：`components/project2/notebook/project2_demo.py` 與 `release/kcs/.../verify_equivalence.py` 早已存在，但上次未掃描。本專案的 Semgrep 由 27 檔變為 20 檔，只是因為這次沒有 `__pycache__`。`upstream/` 的 `toomanyconfigs` 現改計為資訊，不再計為低風險。

## 發現項目

狀態：**已修正**（程式已修改並加入回歸測試）、**接受**（附理由接受風險）、**第三方**（原樣保留、必須逐位元組一致的外部程式碼）。

### 人工審查（本專案程式碼，`12b7b53` 之後的變更）

| 編號 | 風險 | 位置 | 問題 | 狀態 | 修正／理由 |
|---|---|---|---|---|---|
| Q-6 | 中 | `quencher/systems/base.py` `parse_level`、`parse_stats`；`rt-audio/apps/level_meter.hpp` `db()` | 引擎的 stdout 會被解析進 `/api/v1/live` 的 JSON。處理器發散（或任何 `inf` 樣本）時，音量表會印出 `level … inf`。`float("inf")`／`float("nan")` 原本會被接受，`json.dumps` 隨即輸出非標準的 `Infinity`／`NaN`。瀏覽器的 `JSON.parse` 會拒絕這些值，控制台的狀態輪詢因而失敗：引擎仍在執行，畫面卻顯示已停止，此時 ▶／■ 按鈕會嘗試*啟動*（409），而不是停止可能正在嘯叫的迴路。超出浮點數範圍的統計值有相同效果；超過 4300 位數的整數則會在讀取執行緒中拋出 `ValueError`，該執行緒結束並關閉管線，引擎也隨之結束（CWE-20/CWE-754）。 | 已修正 | `parse_level` 捨棄非有限值，並限制在 [−100, 100] dB；`parse_stats` 遇到非有限或無法解析的值時捨棄整行；`LevelMeter::db()` 限制在 [−100, 100] dBFS，引擎不再印出 `inf`／`nan`。測試：`EngineOutputTest.test_parse_level_and_stats_reject_non_finite`、`test_live_status_stays_strict_json`（以假引擎輸出 `inf`／`nan`／超大數值，並以嚴格 JSON 解析 `GET /api/v1/live`），以及 C++ `level_meter_tests` 的 `non_finite_samples_stay_in_range`（納入 `make test`）。 |
| Q-7 | 低 | `rt-audio/apps/level_meter.hpp` `print` | 環形緩衝區的槽位原為一般 float，由音訊執行緒寫入、主執行緒讀取。若主執行緒停頓超過一整圈（256 個視窗，約 5 秒，例如卡在已滿的 stdout 管線），可能讀到正在改寫的槽位。這是形式上的資料競爭（未定義行為），但最多只影響印出的兩個數字。 | 已修正 | 槽位改為無鎖的 `std::atomic<float>`。讀取槽位後再次檢查寫入計數，若寫入端可能已重用該槽位就捨棄。測試：`level_meter_tests`（`prints_peaks_in_dbfs`、`slow_reader_skips_old_windows`）。 |
| Q-8 | 低 | `rt-audio/apps/loopback_latency.cpp` `main` | 這個新的量測工具只供操作者使用。它原本將未檢查的 `double` 參數直接轉型為 `int`／`unsigned long`（`--device 1e30` 為未定義行為），並依未檢查的 `--sample-rate`（負值 → 巨大的 `resize`）與 `--trials × --interval-ms` 配置錄音緩衝區。伺服器不會執行此工具，影響僅限本機使用者自己的命令列（CWE-190/CWE-789）。 | 已修正 | 整數選項須為範圍內的整數才轉型；`--sample-rate` 限 8000–384000；錄音長度上限 1 小時；皆在開啟 PortAudio 前檢查。已手動驗證上述輸入皆以結束碼 2 結束並顯示用法說明。此工具需要全雙工音訊裝置，因此沒有自動化測試。 |

Q-6 已先確認問題存在：新測試在 a5ef58b 上失敗（Python 1 項失敗＋1 項錯誤；C++ `non_finite_samples_stay_in_range` 失敗），見 [`raw/before/unittest_security_regressions.txt`](security/raw/before/unittest_security_regressions.txt)。修正後全部通過（[`raw/after/unittest.txt`](security/raw/after/unittest.txt)、[`raw/after/make_test.txt`](security/raw/after/make_test.txt)）。

審查後未發現問題的部分：

- **前端**（`web/index.html`、`app.js`、`app.css`）。所有 DOM 寫入都經由 `textContent`、`replaceChildren` 或 `h()` 建構函式（`createElement`＋以字串進行 `setAttribute`／`append`）。沒有使用 `innerHTML`、`insertAdjacentHTML`、`document.write`、`eval`，也沒有以字串傳入的計時器。屬性名稱與事件處理函式只來自程式碼本身。裝置名稱（測試中為 `<b>Mic</b>`）與版本名稱皆以純文字呈現。`localStorage` 只存放主題（`light`／`dark`，作為 `data-theme` 的值）與記住的裝置*名稱*，後者只拿來與裝置清單比對；不存放任何憑證或 token。頁面符合 CSP（`default-src 'none'; script-src 'self'; style-src 'self'; media-src 'self'; connect-src 'self'; form-action 'none'; …`）：沒有內嵌 `<script>`、`style=` 屬性、`<style>` 區塊、`javascript:` URL 或內嵌事件處理器。JS 設定的樣式經由 CSSOM，不受 CSP 限制；A/B 表單送出由 JS 處理（`preventDefault`），因此 `form-action 'none'` 不影響功能。ZAP 的 CSP 與 XSS 規則皆通過。
- **引擎 argv**（`rtaudio.py`）。即時表單現在只開放兩個裝置索引（0–255 的整數，經 `Param.coerce` 驗證），其餘參數皆固定（`--seconds 0 --frames 32 --levels`、`--gain 1`、`--block-frames 32`）。參數仍以 argv 串列傳入，不經 shell。
- **`--seconds 0`／`--levels` 的解析**（`project2_live.cpp`、`project3_live.cpp`）。只有完整解析為零的值（`0`、`0.0`）代表「執行到停止為止」；其他值仍經 `parse_number` 檢查（有限、正數、≤ 86400）。即時執行會在收到 SIGINT（`/api/v1/live/stop`）或裝置停止時結束。
- **`CallbackObserver`**（`components/project3/.../portaudio_device.{hpp,cpp}`）。此介面為選用（預設為 null），只在被接受的 callback 中呼叫，並傳入裝置自己的 `frames × channels` 緩衝區。介面要求實作必須即時安全，且生命週期長於裝置。唯一的實作（`MeterObserver`）只在無鎖音量表上做運算。P2 的 `MeteredCallback` 與 `TestLoop` 包裝同樣不配置記憶體、不使用鎖；新的 `--test-*` 選項皆有範圍檢查。
- **移除的 AHS 版本與 `upstream/` 搬移**。17 個 `upstream/` 檔案皆以純改名方式移至 `release/ahs/ahs-v7-minphase-c0291dd1e/upstream/`（0 行變更）。`resample.c`、`speex_resampler.h`、`arch.h`、`COPYING` 的 SHA-256 與 `provenance.json` 一致（SpeexDSP `7a15878`）。版本白名單（`releases()`）與 C++ registry 現在只列出 passthrough 與 v7-minphase。

### 自動化工具：本專案程式碼

| 編號 | 工具 | 風險 | 位置 | 問題 | 狀態 | 理由 |
|---|---|---|---|---|---|---|
| B-1 | Bandit B404 | 低 | `quencher/service.py:10`、`quencher/systems/rtaudio.py:18` | `import subprocess` | 接受 | 以子程序執行 C++ 引擎是既定設計。 |
| B-2 | Bandit B603 | 低 | `service.py:135`、`rtaudio.py:39,65,101` | 未使用 shell 的子程序呼叫 | 接受 | 所有呼叫皆以 argv 串列且 `shell=False`。執行檔為 `rt-audio/build` 下的固定路徑。使用者輸入只有白名單中的版本名稱，以及經 `Param.coerce` 驗證的數值（僅接受有限值，見 Q-3）。 |
| B-3 | Bandit B607 | 低 | `rtaudio.py:39` | 經由 `PATH` 啟動 `make` | 接受 | 在操作者自己機器上的開發建置步驟，argv 中沒有使用者輸入。 |
| C-2 | Cppcheck useStlAlgorithm | 低 | `components/project2/notebook/bridge.cpp:79`、`notebook/ahs_bridge.cpp:72,109`、`notebook/kcs_bridge.cpp:56`、`apps/loopback_latency.cpp:191,193` | 原始迴圈可改用 STL 演算法 | 接受 | 僅為可讀性建議。 |
| C-3 | Cppcheck knownConditionTrueFalse | 低 | `components/project2/include/.../engine_impl.hpp:96`、`components/project2/tests/project2_tests.cpp:302` | 條件恆真／恆假 | 接受 | 只在 `valid()` 恆為 true 的測試用 probe protocol 成立；其他 protocol 皆會驗證。測試中的斷言為刻意設計。 |
| C-4 | Cppcheck unusedStructMember | 低 | `notebook/ahs_bridge.cpp:291`（`ProbeTap::pad`） | 成員未使用 | 接受 | `pad` 刻意用來設定 probe 封包大小。 |
| C-5 | Cppcheck unreadVariable／shadowFunction／useStlAlgorithm | 低 | `release/kcs/kcs-v23-ce6237c12/pipeline.cpp:92,218,464`（9 項） | 初始化為零的暫存變數、名稱遮蔽、原始迴圈 | 接受 | 數值程序逐行移植自 KCS 參考實作，並以 `kcs_v23_equiv`（`make test`）驗證逐樣本一致，因此不做更動。 |
| Z-1 | ZAP 10027 | 資訊 | `/app.js` | 「可疑註解」（`… built from GET /api/v1/systems`） | 接受 | 註解提到的是公開且已文件化的端點。 |
| Z-2 | ZAP 10109 | 資訊 | `/` | 偵測到現代網頁應用程式 | 接受 | 純資訊。 |
| Z-3 | ZAP 100001 | 低 | `/`（API 掃描中） | 非預期的 Content-Type `text/html` | 接受 | API 掃描也請求了 `/`，即 HTML 介面；API 路由皆回傳 JSON。 |
| Z-4 | ZAP 100000 | 資訊 | `/api/v1/*` | 回傳用戶端錯誤碼（143 次：400 × 120、404 × 16、421 × 7） | 接受 | 預期中對攻擊酬載的拒絕：400（驗證失敗）、404、421（雲端 metadata 探測使用外部 Host）。 |

Semgrep、pip-audit、Gitleaks 皆無發現。修正前後，ZAP 對新前端與 API 的被動與主動規則全部通過，包括：XSS（反射型、儲存型、DOM）、SQL 注入、CRLF 注入、作業系統命令注入、路徑穿越、anti-CSRF、標頭檢查（CSP、防點擊劫持、nosniff、伺服器／X-Powered-By 資訊外洩）、cookie 規則（本系統不使用 cookie）與雲端 metadata 探測。

### 第三方（原樣保留的 `rt-audio/release/*/upstream/`，未修改）

| 編號 | 工具 | 風險 | 位置 | 問題 | 狀態 | 說明 |
|---|---|---|---|---|---|---|
| T-1 | Cppcheck selfAssignment | 中（由 `warning` 對應） | `release/ahs/ahs-v7-minphase-c0291dd1e/upstream/third_party/speexdsp/resample.c:366,477` | `sum = SATURATE32PSHR(sum, 15, 32767)` 等同 `sum = sum` | 第三方 | 在本專案使用的 `FLOATING_POINT` 模式下，SpeexDSP 將 `SATURATE32PSHR(x,…)` 定義為 `(x)`。此行依設計為無作用，對記憶體與安全無影響。檔案必須與 SpeexDSP commit `7a15878` 完全一致（SHA-256 記於 `provenance.json`，本次已重新驗證）。 |
| T-2 | Cppcheck style／information | 低／資訊 | `upstream/`（9 項：constParameterPointer、variableScope、redundantInitialization；1 項資訊：toomanyconfigs） | 風格 | 第三方 | 僅風格問題，原樣保留。 |
| T-3 | Bandit B101 | 低 | `release/kcs/.../upstream/scripts/item3_transient_v17.py`、`_v23.py`（4 項） | `assert` | 第三方 | 離線分析腳本，Quencher 不會執行。 |
| T-4 | Bandit B404／B603／B607／B101 | 低 | `rt-audio/notebook/ahs_rt.py`、`kcs_rt.py`、`cpu_floor.py`（22 項）；`components/project2/notebook/project2_demo.py`（3 項）；`release/kcs/kcs-v23-ce6237c12/verify_equivalence.py`（5 項） | 子程序（編譯器、bridge、測試執行檔）、`assert` | 接受 | rt-audio 的建置、bridge 與驗證膠水程式：argv 串列、不經 shell，無網路或使用者可控路徑；版本名稱在進入 bridge 前已由 service 以白名單檢查。 |

## 本次工作的其他修改

- [`tests/security/openapi.json`](../../tests/security/openapi.json)：`/live/start` 的範例參數改為目前的即時參數（`input`、`output`）。已移除的 `seconds` 參數會被當作未知參數拒絕，API 掃描因此只會測到拒絕路徑。
- `rt-audio/Makefile`：`make test` 另外建置並執行 `build/level_meter_tests`（僅標頭檔，不需 PortAudio）。
- PortAudio：掃描機器一開始無法連到 `files.portaudio.com`（`scripts/bootstrap_portaudio.sh` 使用），因此 `make live` 改經由 `pkg-config` 連結 Ubuntu 的 `portaudio19-dev` 19.6.0。引擎程式碼相同，只有裝置函式庫版本與 bootstrap 腳本指定的 19.7.0 不同。

## 重現方式

```bash
python3 -m pip install -r requirements.txt bandit semgrep pip-audit
(cd rt-audio && bash scripts/bootstrap_portaudio.sh && make component live && make test)
python3 scripts/make_synthetic_data.py
python3 -m quencher serve --port 8765 &
python3 -m unittest discover -s tests
bandit -r quencher tests scripts
bandit -r rt-audio -x rt-audio/build
semgrep scan --metrics=off --no-git-ignore --config p/python --config p/javascript --config p/owasp-top-ten --config p/secrets quencher web tests scripts
semgrep scan --metrics=off --no-git-ignore --config p/c --config p/owasp-top-ten --config p/secrets --config p/python --exclude rt-audio/build rt-audio
pip-audit -r requirements.txt
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo --log-opts="--all" -v
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo --no-git -v
CPPCHECK="cppcheck --enable=warning,style,performance,portability --std=c++20 --suppress=missingIncludeSystem \
  -I rt-audio/components/project2/include -I rt-audio/components/project3/include \
  -I rt-audio/release/ahs/include -I rt-audio/release/kcs/include -i rt-audio/build"
$CPPCHECK rt-audio/components rt-audio/apps rt-audio/notebook/ahs_bridge.cpp rt-audio/notebook/kcs_bridge.cpp
$CPPCHECK -i rt-audio/release/ahs/ahs-v7-minphase-c0291dd1e/upstream rt-audio/release
$CPPCHECK rt-audio/release/ahs/ahs-v7-minphase-c0291dd1e/upstream
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-baseline.py -t http://127.0.0.1:8765/ -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-full-scan.py -t http://127.0.0.1:8765/ -m 3 -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-api-scan.py -t /zap/wrk/openapi.json -f openapi -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-full-scan.py -t "http://127.0.0.1:8765/files/p3_input.wav" -m 1 -I
```

ZAP 必須以 `--network host` 執行，才能連到 `127.0.0.1:8765` 並送出允許的 `Host` 標頭。針對 `/files/` 的掃描須先執行一次離線處理（`POST /api/v1/offline`，內容為 `{"system": "p3", "source": "synthetic_sparse_clicks", "releases": ["passthrough"]}`），讓 `p3_input.wav` 存在。Cppcheck 的文字輸出使用 `--template='{file}:{line}:{column}: {severity}: {message} [{id}]'`。「修正前」掃描是在 a5ef58b 的乾淨 worktree 上以相同指令執行。

## 限制

- pip-audit 檢查的是符合 `requirements.txt` 的最新 NumPy／SciPy（掃描當日為 2.5.3／1.18.1）；若安裝時解析到較舊版本，應重新檢查。
- ZAP 未能在真實音訊裝置下測試即時引擎（雲端機器沒有音訊裝置）：`/api/v1/live/start` 經攻擊測試皆正確拒絕錯誤輸入；給予正確輸入時引擎會啟動並以結束碼 1 結束（無音訊裝置），並由 `GET /api/v1/live` 回報。`--levels` 路徑（Q-6）由假引擎與 C++ 單元測試涵蓋，未經真實裝置測試。
- 倉庫中沒有真正的 `testdata/`；離線處理使用 `scripts/make_synthetic_data.py` 產生的合成資料。
- 靜態工具無法證明不存在缺陷；本次掃描涵蓋上述日期的程式碼。
