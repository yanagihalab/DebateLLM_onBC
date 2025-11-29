````markdown
# Debate Contract TX Sender (Injective Testnet)  
ディベートコントラクト TX 送信ツール（Injective Testnet）

---

## Overview / 概要

**EN**

This repository contains scripts to:

- Instantiate a CosmWasm debate contract on the Injective testnet
- Send a fixed sequence of 10 `tx wasm execute` messages (Initialize → Debater turn1 → Debater turn2 → Summarizer)
- Log all txhashes into a per-contract CSV file
- Log which CSV file was generated for which contract address and at what time into `manage_filename.csv`
- Optionally fetch full TX details from those txhashes via `dump_txs_from_csv.py`

**JP**

このリポジトリには、以下の処理を行うスクリプトが含まれています：

- Injective Testnet 上でディベート用 CosmWasm コントラクトを `instantiate`
- 固定シーケンスの 10 個の `tx wasm execute`（Initialize → Debater turn1 → Debater turn2 → Summarizer）を送信
- すべての txhash を、コントラクトごとの CSV ファイルに保存
- どのコントラクトに対して、どの CSV をいつ生成したかを `manage_filename.csv` に記録
- `dump_txs_from_csv.py` を使って、保存された txhash から TX の詳細 JSON を取得（任意）

---

## Repository Layout / リポジトリ構成

（スクリーンショットと対応）

```text
.
├─ debate_contract/          # コントラクトソース等（任意）
├─ MSG_DATA/                 # 各 MSG_* に対応した payload JSON
├─ MSG_DATA.zip              # MSG_DATA の zip（バックアップ・参照用）
├─ client.py                 # メインスクリプト（instantiate + execute + CSV 出力）
├─ cli-entrypoint.sh         # Injective CLI を起動するための entrypoint（ホスト側）
├─ Dockerfile                # injective-ubuntu イメージを構築する Dockerfile
├─ dump_txs_from_csv.py      # txhash CSV から TX 詳細を取得するスクリプト
├─ entrypoint.sh             # コンテナ内部で利用される汎用 entrypoint
├─ manage_filename.csv       # 実行時間と txhash_log_* ファイル名を管理する CSV（実行後に生成）
├─ txdetails_unknown.jsonl   # TX 詳細出力の一例（サンプル）
├─ txhash_log.csv            # 旧版の出力例（現行版では txhash_log_<prefix>.csv を使用）
└─ txhash_log_inj13jr09a.csv # txhash ログ CSV の一例（実行後に生成）
````

> ⚠️ `manage_filename.csv`、`txhash_log_*.csv`、`txdetails_*.jsonl` は実行後に生成されるファイルです。
> Git に含めなくても構いません（`.gitignore` 推奨）。

---

## Requirements / 前提環境

### OS

* **EN:** Linux / WSL2 / macOS where Docker is available
* **JP:** Docker が利用できる Linux / WSL2 / macOS 環境

### Tools / ツール

* Python 3.8+
* Docker
* Injective CLI configs and keystore **on host** (under `~/.injective`)

  * We use Injective CLI inside Docker, but the config and keys are mounted from the host.

**Example / 例：Injective CLI 設定**

```bash
# Node / chain-id for Injective testnet
export INJ_NODE=https://k8s.testnet.tm.injective.network:443
export INJ_CHAIN_ID=injective-888

# (Optional) injectived config example
injectived config chain-id "$INJ_CHAIN_ID"
injectived config node "$INJ_NODE"

# Ensure key "mykey" exists and has balance
injectived keys list
injectived q bank balances <MY_ADDR>
```

---

## Docker Image Build / Docker イメージのビルド

**EN**

Build the `injective-ubuntu` image used by the scripts:

```bash
cd /path/to/LLMBYBC   # e.g., ~/tmp/hello-python/LLMBYBC

docker build -t injective-ubuntu .
```

**JP**

スクリプトが利用する `injective-ubuntu` イメージをビルドします：

```bash
cd ~/tmp/hello-python/LLMBYBC

docker build -t injective-ubuntu .
```

* コンテナ内には Injective CLI と entrypoint スクリプトがセットアップされます。
* `client.py` / `dump_txs_from_csv.py` は、この `injective-ubuntu` を前提にしています。

---

## walletの作成とアドレスの確認

```bash
# 3-1) 鍵作成（対話あり → -it）
docker run --rm -it \
  --entrypoint /usr/local/bin/entrypoint.cli.sh \
  -v "$PWD/cli-entrypoint.sh:/usr/local/bin/entrypoint.cli.sh:ro" \
  -v ~/.injective:/home/inj/.injective \
  -e INJ_NODE=https://k8s.testnet.tm.injective.network:443 \
  -e INJ_CHAIN_ID=injective-888 \
  injective-ubuntu \
  keys add mykey --keyring-backend test

# 3-2) アドレス取得（変数代入 → -i、末尾の \r 除去）
MY_ADDR=$(
  docker run --rm -i \
    --entrypoint /usr/local/bin/entrypoint.cli.sh \
    -v "$PWD/cli-entrypoint.sh:/usr/local/bin/entrypoint.cli.sh:ro" \
    -v ~/.injective:/home/inj/.injective \
    -e INJ_NODE=https://k8s.testnet.tm.injective.network:443 \
    -e INJ_CHAIN_ID=injective-888 \
    injective-ubuntu \
    keys show mykey -a --keyring-backend test | tr -d '\r'
)
echo "MY_ADDR=${MY_ADDR}"
```

## Configure client.py / client.py の設定

`client.py` の先頭付近には、設定ブロックがあります：

```python
BASE_DIR = Path(__file__).parent.resolve()

INJ_NODE = os.environ.get("INJ_NODE", "https://k8s.testnet.tm.injective.network:443")
INJ_CHAIN_ID = os.environ.get("INJ_CHAIN_ID", "injective-888")

KEY_NAME = "mykey"
MY_ADDR = "inj1ac05aljaxdg889cdlsmx60rfmjsykfthn6n53w"

CODE_ID = 39052  # ★ change this to your actual code_id

MSG_DATA_DIR = str(BASE_DIR / "MSG_DATA")

GAS_ADJ = "1.3"
FEES = "5000000000000000inj"

INTERVAL_SECONDS = 15
DEBUG_PRINT_ONLY = False
```

### What to customize / 変更すべき項目

**EN**

* `KEY_NAME`

  * Name of the key in `~/.injective` (e.g., `mykey`)
* `MY_ADDR`

  * Address corresponding to `KEY_NAME`
* `CODE_ID`

  * The `code_id` you obtained when you ran `tx wasm store` for your contract
* `MSG_DATA_DIR`

  * Folder containing `MSG_*.json` payloads (default `MSG_DATA/`)
* `INTERVAL_SECONDS`

  * Interval between executes (default 15 seconds)
* `DEBUG_PRINT_ONLY`

  * If `True`, prints commands and messages only (no actual transactions)

**JP**

* `KEY_NAME`

  * `~/.injective` に登録されているキー名（例：`mykey`）
* `MY_ADDR`

  * 上記キー名に対応するアドレス
* `CODE_ID`

  * 事前に `tx wasm store` を実行した際に得た `code_id`
* `MSG_DATA_DIR`

  * `MSG_*.json` を格納するディレクトリ（デフォルト `MSG_DATA/`）
* `INTERVAL_SECONDS`

  * 各メッセージ送信の間隔（秒）。デフォルト 15 秒
* `DEBUG_PRINT_ONLY`

  * `True` にすると TX は送信せず、コマンドと内容だけを表示する（ドライラン）

---

## MSG_DATA Payloads / MSG_DATA のペイロード

**EN**

`MSG_DATA/` contains per-message JSON payloads:

```text
MSG_DATA/
  MSG_Initialize_Alfa.json
  MSG_Initialize_Bravo.json
  MSG_Initialize_Charlie.json
  MSG_Debater_Alfa_turn1.json
  MSG_Debater_Bravo_turn1.json
  MSG_Debater_Charlie_turn1.json
  MSG_Debater_Alfa_turn2.json
  MSG_Debater_Bravo_turn2.json
  MSG_Debater_Charlie_turn2.json
  MSG_Summarizer_Delta.json
```

Each file is any JSON object. `client.py` attaches it as `payload` in the message:

```jsonc
{
  "MSG_Initialize_Alfa": {
    "alfa_addr": "...",
    "content": "Alfa opening message",
    "payload": { /* contents of MSG_Initialize_Alfa.json */ }
  }
}
```

**JP**

`MSG_DATA/` には、各メッセージごとのペイロードを JSON で保存します：

```text
MSG_DATA/
  MSG_Initialize_Alfa.json
  ...
  MSG_Summarizer_Delta.json
```

中身は任意の JSON オブジェクトで構いません。
`client.py` 内では、メッセージの `payload` フィールドとしてそのまま付加されます。

---

## Running client.py / client.py の実行

### Step 1: Confirm prerequisites / 前提の確認

```bash
cd ~/tmp/hello-python/LLMBYBC

# Injective config directory exists?
ls ~/.injective

# cli-entrypoint.sh exists?
ls INJ_APP/cli-entrypoint.sh
```

### Step 2: Run / 実行

```bash
python3 client.py
```

**What happens / 何が起こるか**

1. `tx wasm instantiate CODE_ID '{"admin":"MY_ADDR"}' ...`

   * Instantiate a new contract
   * `query tx <txhash> -o json` from inside Docker to get `contract_addr`

2. Execute 10 messages with 15s interval:

   1. `MSG_Initialize_Alfa`
   2. `MSG_Initialize_Bravo`
   3. `MSG_Initialize_Charlie`
   4. `MSG_Debater_Alfa_turn1`
   5. `MSG_Debater_Bravo_turn1`
   6. `MSG_Debater_Charlie_turn1`
   7. `MSG_Debater_Alfa_turn2`
   8. `MSG_Debater_Bravo_turn2`
   9. `MSG_Debater_Charlie_turn2`
   10. `MSG_Summarizer_Delta`

3. Query transcript:

   ```bash
   query wasm contract-state smart <contract_addr> '{"get_transcript":{"start":0,"limit":100}}'
   ```

4. Generate / 更新されるファイル:

   * `txhash_log_<contract_prefix>.csv`
   * `manage_filename.csv`

---

## Output CSVs / 出力される CSV

### 1. Per-contract txhash CSV

**ファイル名例:** `txhash_log_inj13jr09a.csv`

**EN**

* One file per instantiated contract
* `<contract_prefix>` = first 10 chars of `contract_addr`

**Format:**

```csv
seq,msg_type,txhash,contract_addr
1,MSG_Initialize_Alfa,7F17B1...,inj1p6p4crrnp6666de56pc07madyyvze45txjk7fu
2,MSG_Initialize_Bravo,594755...,inj1p6p4crrnp6666de56pc07madyyvze45txjk7fu
...
10,MSG_Summarizer_Delta,ABCD12...,inj1p6p4crrnp6666de56pc07madyyvze45txjk7fu
```

**JP**

* インスタンス化されたコントラクトごとに 1 ファイル
* `<contract_prefix>` は `contract_addr` の先頭 10 文字

**カラム:**

* `seq` : 実行順（1〜10）
* `msg_type` : 実行したメッセージ種別 (`MSG_...`)
* `txhash` : 実際にチェーンに送られたトランザクションハッシュ
* `contract_addr` : 対象コントラクトのアドレス

---

### 2. manage_filename.csv

**実行時間と txhash_log ファイル名を管理**

**Format / 書式:**

```csv
timestamp,contract_addr,csv_filename
2025-11-28T05:12:34Z,inj1p6p4crrnp6666de56pc07madyyvze45txjk7fu,txhash_log_inj1p6p4crr.csv
2025-11-28T06:01:02Z,inj1xyz...,txhash_log_inj1xyz....csv
```

* `timestamp` : UTC 時刻 (`ISO8601 + "Z"`)
* `contract_addr` : その実行で instantiate されたコントラクトのアドレス
* `csv_filename` : そのコントラクトに関する txhash ログ CSV のファイル名

---

## dump_txs_from_csv.py：TX 内容取得 / Fetch TX Details

**EN**

`dump_txs_from_csv.py` reads a `txhash_log_*.csv` and for each `txhash` runs `query tx <txhash> -o json` inside Docker, writing results to a JSON Lines file.

**Usage:**

```bash
python3 dump_txs_from_csv.py txhash_log_inj13jr09a.csv
```

**Output:**

* `txdetails_inj13jr09a.jsonl`

Each line:

```json
{"seq": "1", "msg_type": "MSG_Initialize_Alfa", "txhash": "7F17B1...", "tx": { ... full tx json ... }}
```

**JP**

`dump_txs_from_csv.py` は `txhash_log_*.csv` を読み込み、各 `txhash` に対して
`query tx <txhash> -o json` をコンテナ内で実行し、その結果を JSONL 形式で出力します。

**使い方:**

```bash
python3 dump_txs_from_csv.py txhash_log_inj13jr09a.csv
```

**出力:**

* `txdetails_inj13jr09a.jsonl`

各行は、

```json
{"seq": "1", "msg_type": "MSG_Initialize_Alfa", "txhash": "7F17B1...", "tx": { ... }}
```

のように、該当 TX の情報がそのまま入っています。

---

## Git Ignore Suggestions / .gitignore の例

**EN**

Generated files should usually not be committed:

```gitignore
txhash_log_*.csv
manage_filename.csv
txdetails_*.jsonl
*.Identifier
```

**JP**

実行のたびに変わるファイルは Git 管理から外すことをおすすめします：

```gitignore
txhash_log_*.csv
manage_filename.csv
txdetails_*.jsonl
*.Identifier
```

---

## Troubleshooting / トラブルシュート

### `exec: "/usr/local/bin/entrypoint.cli.sh": is a directory`

* `CLI_ENTRYPOINT_HOST` が **ディレクトリ** を指している場合に発生します。
* `INJ_APP/cli-entrypoint.sh` がファイルとして存在し、実行権限があることを確認してください。

```bash
ls -l INJ_APP/cli-entrypoint.sh
chmod +x INJ_APP/cli-entrypoint.sh
```

### `contract address not found ...`

* `instantiate` 直後のレスポンスに `logs` が載っていないケースがあるため、
  `client.py` は `query tx` をリトライして `events` から address を取得します。
* それでもダメな場合は、ログの `txhash` を使って手動で

```bash
docker run ... injective-ubuntu query tx <txhash> -o json
```

を実行し、`events` に `instantiate` / `wasm` / `EventContractInstantiated` が出ているか確認してください。

---

## Contact / 連絡先

* If you have questions or want to extend this tool (e.g., adding new message types, aggregating TX stats, etc.), feel free to open an issue or comment in the repository.
* さらなる拡張（メッセージ追加／TX統計集計／別ネットワーク対応など）をしたい場合は、この README をベースにコードと設定の箇所をコメントで整理していくと便利です。

```
```
