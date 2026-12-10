<center> <a href="SECURITY_SCAN.md">ENG</a> / <a href="SECURITY_SCAN_TW.md">zhTW</a> </center>

# 安全掃描報告

**結論：專案程式碼中已無未處理的中、高風險項目。**人工審查找到 3 個中風險與 2 個低風險問題，自動化工具都沒有偵測到。其中 3 個中風險與 1 個低風險已修正並各自加上回歸測試，另 1 個低風險經評估接受。工具在專案程式碼中的發現均為低風險或資訊性，皆於下方逐項說明接受理由。唯一對應為中風險的工具發現位於必須維持逐位元組一致的第三方程式碼（SpeexDSP `resample.c`），經確認無害，列為第三方。

| | |
|---|---|
| 日期 | 2026-12-10（修正前與修正後掃描同日進行） |
| 掃描版本 | `main` 7312562（修正前），以及加入本報告的 commit（修正後） |
| 環境 | Ubuntu 24.04.5 LTS（Linux 6.18，x86_64）、Python 3.13.18、GCC 13.3、Docker 29.9 |
| 原始輸出 | [`security/raw/before/`](security/raw/before/) 與 [`security/raw/after/`](security/raw/after/) |

## 工具

| 工具 | 版本 | 類型 | 範圍 |
|---|---|---|---|
| Bandit | 1.9.4 | Python 靜態分析 | `quencher/ tests/ scripts/`（本專案）；rt-audio 的 Python 膠水程式與原樣保留的腳本另行掃描 |
| Semgrep CE | 1.189.0 | 多語言靜態分析，規則集 `p/python p/javascript p/owasp-top-ten p/secrets`（rt-audio 另加 `p/c`） | `quencher/ web/ tests/ scripts/`（27 個檔案）；`rt-audio/` 全部原始碼含 `upstream/`（126 個檔案） |
| pip-audit | 2.10.1 | 相依套件 CVE（PyPI advisory DB／OSV） | `requirements.txt` |
| Gitleaks | 8.30.1（Docker `zricethezav/gitleaks`） | 機密資訊掃描 | 所有 ref 的完整 git 歷史（21 個 commit）與目前工作目錄 |
| Cppcheck | 2.13.0 | C/C++ 靜態分析，`--enable=warning,style,performance,portability` | `rt-audio/components`、`rt-audio/apps`、`rt-audio/notebook/*.cpp`；`rt-audio/release/` 中本專案撰寫的包裝程式（不含 `upstream/`）；`upstream/` 另以第三方身分掃描 |
| OWASP ZAP | 2.17.1（Docker `zaproxy/zap-stable`，`--network host`） | 動態掃描（DAST） | 對 `http://127.0.0.1:8765/` 執行 `zap-baseline.py` 與 `zap-full-scan.py`（爬蟲＋主動掃描）；依 [`tests/security/openapi.json`](../../tests/security/openapi.json) 對所有 `/api/v1` 端點執行 `zap-api-scan.py`（主動）；另對 `/files/p3_input.wav` 進行針對性主動掃描（路徑穿越） |
| 人工審查 | – | 依 OWASP Top 10 審查 `quencher/api.py`、`service.py`、`systems/`、`web/app.js` | 請求解析、輸入驗證、子程序呼叫、DOM 寫入 |

風險等級：採用各工具自身分級。Cppcheck 沒有風險等級，對應方式為 `error` → 高、`warning` → 中、`style/performance/portability` → 低。人工發現依其對「僅限本機」控制台的影響評定。

## 修正前／後數量

| 工具（範圍） | 修正前 高／中／低／資訊 | 修正後 高／中／低／資訊 |
|---|---|---|
| 人工審查（本專案） | 0／3／2／0 | **0／0／0 未處理**（3 中＋1 低已修正，1 低接受） |
| Bandit（本專案） | 0／0／7／0 | 0／0／7／0（接受） |
| Semgrep（本專案，27 檔） | 0 | 0 |
| Semgrep（rt-audio 含 upstream，126 檔） | 0 | 0 |
| pip-audit | 0 個漏洞 | 0 個漏洞 |
| Gitleaks（歷史＋工作目錄） | 0 筆外洩 | 0 筆外洩 |
| Cppcheck（本專案：components、apps、bridges） | 0／0／9／0 | 0／0／7／0（2 修正，7 接受） |
| Cppcheck（本專案：release 包裝程式） | 0／0／10／0 | 0／0／10／0（接受） |
| ZAP baseline | 0／0／0／2 | 0／0／0／2 |
| ZAP full scan | 0／0／0／2 | 0／0／0／2 |
| ZAP API scan | 0／0／1／1 | 0／0／1／1 |
| ZAP `/files/` 針對性掃描 | – | 0／0／0／2（Path Traversal：PASS） |
| *第三方：*Cppcheck 掃描 `upstream/` | 0／2／10／0 | 0／2／10／0（第三方） |
| *第三方＋膠水程式：*Bandit 掃描 rt-audio Python | 0／0／26／0 | 0／0／26／0 |

## 發現項目

狀態：**已修正**（程式已修改並加入回歸測試）、**接受**（附理由接受風險）、**第三方**（原樣保留、必須逐位元組一致的外部程式碼）。

### 人工審查（本專案程式碼）

| 編號 | 風險 | 位置 | 問題 | 狀態 | 修正／理由 |
|---|---|---|---|---|---|
| Q-1 | 中 | `quencher/api.py` `_json_body` | 負數 `Content-Length`（如 `-1`）可通過 `> MAX_BODY` 檢查，之後 `rfile.read(-1)` 會一直讀到 EOF：請求主體大小限制失效，且執行緒被佔住（CWE-770/400）。 | 已修正 | `Content-Length` 必須全為數字，否則回 400。測試 `test_negative_content_length_refused`。 |
| Q-2 | 中 | `quencher/api.py` `_dispatch` | `Transfer-Encoding: chunked` 的主體，以及送到不讀主體之路由的主體（如帶 `Content-Length` 的 GET），會留在連線中，被當成同一 keep-alive 連線上的下一個請求解析（request desync，CWE-444）。 | 已修正 | 任何 `Transfer-Encoding` 一律回 400；路由未讀取的主體會使連線關閉。測試 `test_chunked_body_refused`、`test_unread_body_closes_connection`。 |
| Q-3 | 中 | `quencher/systems/base.py` `Param.coerce`、`quencher/api.py` | Python `json` 接受 `NaN`／`Infinity`。`NaN` 與任何值比較皆為假，因此能通過 `[lo, hi]` 範圍檢查並進入引擎命令列（如 `--seconds nan`）。整數參數給 `Infinity` 會拋出 `OverflowError`（500），過深的巢狀 JSON 會拋出 `RecursionError`（500）（CWE-20/1284）。 | 已修正 | 拒絕 JSON 常數（`parse_constant`）；`coerce` 拒絕布林值、非有限值與溢位值；`RecursionError` 回 400。測試 `test_non_finite_numbers_refused`、`test_param_coerce_rejects_non_finite_and_bool`、`test_deep_json_is_400`。 |
| Q-4 | 低 | `quencher/api.py` handler | 沒有 socket 逾時：不送完請求的用戶端可永久佔住伺服器執行緒（slowloris，CWE-400）。僅限本機，攻擊者只能是本機程式。 | 已修正 | socket 逾時 30 秒（`serve(..., timeout=)`）。測試 `IdleTimeoutTest`。 |
| Q-5 | 低 | `quencher/api.py` `_dispatch`（500） | 引擎／建置失敗時回傳錯誤文字，可能含本機路徑或編譯器輸出（CWE-209）。 | 接受 | API 僅限本機，使用者就是同一台機器上的操作者，需要此訊息診斷引擎；程序中不存在任何機密。 |

Q-1 至 Q-4 皆先確認問題存在：新測試在修正前的程式上失敗（7 項失敗／錯誤，見 [`raw/before/unittest_security_regressions.txt`](security/raw/before/unittest_security_regressions.txt)），修正後全部通過。

### 自動化工具：本專案程式碼

| 編號 | 工具 | 風險 | 位置 | 問題 | 狀態 | 理由 |
|---|---|---|---|---|---|---|
| B-1 | Bandit B404 | 低 | `quencher/service.py:10`、`quencher/systems/rtaudio.py:18` | `import subprocess` | 接受 | 以子程序執行 C++ 引擎是既定設計。 |
| B-2 | Bandit B603 | 低 | `service.py:131`、`rtaudio.py:39,65,97` | 未使用 shell 的子程序呼叫 | 接受 | 所有呼叫皆以 argv 串列且 `shell=False`。執行檔為 `rt-audio/build` 下的固定路徑。使用者輸入只有白名單中的版本名稱，以及經 `Param.coerce` 驗證的數值（現僅接受有限值，見 Q-3）。 |
| B-3 | Bandit B607 | 低 | `rtaudio.py:39` | 經由 `PATH` 啟動 `make` | 接受 | 在操作者自己機器上的開發建置步驟，argv 中沒有使用者輸入。 |
| C-1 | Cppcheck unusedVariable | 低 | `rt-audio/notebook/ahs_bridge.cpp:224`（`mid`）、`kcs_bridge.cpp:270`（`over`） | 未使用的區域變數 | 已修正 | 已移除。 |
| C-2 | Cppcheck style | 低 | `components/project2/notebook/bridge.cpp:79`、`notebook/ahs_bridge.cpp:72,109`、`notebook/kcs_bridge.cpp:56` | `useStlAlgorithm` | 接受 | 僅為可讀性建議。 |
| C-3 | Cppcheck knownConditionTrueFalse | 低 | `components/project2/include/.../engine_impl.hpp:96`、`components/project2/tests/project2_tests.cpp:302` | 條件恆真／恆假 | 接受 | 只在 `valid()` 恆為 true 的測試用 probe protocol 成立；其他 protocol 皆會驗證。測試中的斷言為刻意設計。 |
| C-4 | Cppcheck unusedStructMember | 低 | `notebook/ahs_bridge.cpp:291`（`ProbeTap::pad`）、`release/ahs/ahs-v7-split-c0291dd1e/split.cpp:56`（`tap_capacity`） | 成員未使用 | 接受 | `pad` 刻意用來設定 probe 封包大小；`tap_capacity` 由 `Engine<Protocol>` 樣板讀取（cppcheck 無法追蹤）。 |
| C-5 | Cppcheck unreadVariable／shadowFunction／useStlAlgorithm | 低 | `release/kcs/kcs-v23-ce6237c12/pipeline.cpp:92,218,464` | 初始化為零的暫存變數、名稱遮蔽、原始迴圈 | 接受 | 數值程序逐行移植自 KCS 參考實作，並以 `kcs_v23_equiv`（`make test`）驗證逐樣本一致，因此不做更動。 |
| Z-1 | ZAP 10027 | 資訊 | `/app.js` | 「可疑註解」（`… GET /api/v1/systems`） | 接受 | 註解提到的是公開且已文件化的端點。 |
| Z-2 | ZAP 10109 | 資訊 | `/` | 偵測到現代網頁應用程式 | 接受 | 純資訊。 |
| Z-3 | ZAP 100001 | 低 | `/`（API 掃描中） | 非預期的 Content-Type `text/html` | 接受 | API 掃描也請求了 `/`，即 HTML 介面；API 路由皆回傳 JSON。 |
| Z-4 | ZAP 100000 | 資訊 | `/api/v1/*` | 回傳用戶端錯誤碼 | 接受 | 預期中對攻擊酬載的拒絕：400（驗證失敗）、404、421（雲端 metadata 探測使用外部 Host）。 |

Semgrep、pip-audit、Gitleaks 皆無發現。ZAP 被動與主動規則全部通過，包括：XSS（反射型、儲存型、DOM）、SQL 注入、CRLF 注入、作業系統命令注入、路徑穿越、anti-CSRF、標頭檢查（CSP、防點擊劫持、nosniff、伺服器／X-Powered-By 資訊外洩）、cookie 規則（本系統不使用 cookie）與雲端 metadata 探測。

### 第三方（原樣保留的 `rt-audio/release/*/upstream/`，未修改）

| 編號 | 工具 | 風險 | 位置 | 問題 | 狀態 | 說明 |
|---|---|---|---|---|---|---|
| T-1 | Cppcheck selfAssignment | 中（由 `warning` 對應） | `release/ahs/ahs-v7-c0291dd1e/upstream/third_party/speexdsp/resample.c:366,477` | `sum = SATURATE32PSHR(sum, 15, 32767)` 等同 `sum = sum` | 第三方 | 在本專案使用的 `FLOATING_POINT` 模式下，SpeexDSP 將 `SATURATE32PSHR(x,…)` 定義為 `(x)`。此行依設計為無作用，對記憶體與安全無影響。檔案必須與 SpeexDSP commit `7a15878` 完全一致（SHA-256 記於 `provenance.json`）。 |
| T-2 | Cppcheck style | 低 | `upstream/`（10 項：constParameterPointer、variableScope、redundantInitialization） | 風格 | 第三方 | 僅風格問題，原樣保留。 |
| T-3 | Bandit B101 | 低 | `upstream/scripts/item3_transient_v17.py`、`_v23.py`（4 項） | `assert` | 第三方 | 離線分析腳本，Quencher 不會執行。 |
| T-4 | Bandit B404／B603／B607／B101 | 低 | `rt-audio/notebook/ahs_rt.py`、`kcs_rt.py`、`cpu_floor.py`（22 項） | 子程序（編譯器、bridge）、一個 `assert` | 接受 | rt-audio 的建置／bridge 膠水程式：argv 串列、不經 shell，無網路或使用者可控路徑；版本名稱在進入 bridge 前已由 service 以白名單檢查。 |

## 本次工作的其他修改

- `rt-audio/components/project2/include/rt_audio/project2/detail/spsc_ring.hpp`：GCC 13 會在 `try_push` 誤報 `-Wstringop-overflow`（索引永遠經遮罩落在 `slots_` 內），導致 Linux 上的 `-Werror` 建置失敗。已僅針對該函式、僅在 GCC 下停用此警告並加上註解；Clang／macOS 不受影響。
- `web/app.js`：列出裝置失敗時，即時表單不再卡在「載入中…」，詳見 [BROWSER_TEST_TW.md](BROWSER_TEST_TW.md)。

## 重現方式

```bash
python3 -m pip install -r requirements.txt bandit semgrep pip-audit
python3 scripts/make_synthetic_data.py
python3 -m quencher serve --port 8765 &
python3 -m unittest discover -s tests
bandit -r quencher tests scripts
semgrep scan --metrics=off --no-git-ignore --config p/python --config p/javascript --config p/owasp-top-ten --config p/secrets quencher web tests scripts
pip-audit -r requirements.txt
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo --log-opts="--all" -v
cppcheck --enable=warning,style,performance,portability --std=c++20 --suppress=missingIncludeSystem \
  -I rt-audio/components/project2/include -I rt-audio/components/project3/include \
  -I rt-audio/release/ahs/include -I rt-audio/release/kcs/include -i rt-audio/build \
  rt-audio/components rt-audio/apps rt-audio/notebook/ahs_bridge.cpp rt-audio/notebook/kcs_bridge.cpp
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-baseline.py -t http://127.0.0.1:8765/ -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-full-scan.py -t http://127.0.0.1:8765/ -m 3 -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-api-scan.py -t /zap/wrk/openapi.json -f openapi -I
```

ZAP 必須以 `--network host` 執行，才能連到 `127.0.0.1:8765` 並送出允許的 `Host` 標頭。各原始檔使用的確切參數記錄在該檔開頭或日誌中。

## 限制

- pip-audit 檢查的是符合 `requirements.txt` 的最新 NumPy／SciPy（掃描當日為 2.5.3／1.18.1）；若安裝時解析到較舊版本，應重新檢查。
- ZAP 未能在真實音訊裝置下測試即時引擎（雲端機器沒有音訊裝置）：`/api/v1/live/start` 經攻擊測試皆正確拒絕錯誤輸入；給予正確輸入時引擎會啟動並以結束碼 1 結束（無音訊裝置），並由 `GET /api/v1/live` 回報。
- 靜態工具無法證明不存在缺陷；本次掃描涵蓋上述日期的程式碼。
