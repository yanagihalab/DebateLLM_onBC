#!/usr/bin/env python3
import json
import os
import shlex
import subprocess
import csv
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple

# ==============================
# 設定（ここに直書き）
# ==============================

BASE_DIR = Path(__file__).parent.resolve()

# docker とコンテナ関連
DOCKER = "docker"
INJ_DOCKER_IMAGE = "injective-ubuntu"

# コンテナ内で使う CLI エントリポイント
CLI_ENTRYPOINT_CONTAINER = "/usr/local/bin/entrypoint.cli.sh"

# client.py は LLMBYBC 直下、cli-entrypoint.sh は INJ_APP/ 配下にある想定
CLI_ENTRYPOINT_HOST = str(BASE_DIR / "INJ_APP" / "cli-entrypoint.sh")

# .injective ディレクトリのマウント
INJ_HOME_HOST = str(Path.home() / ".injective")
INJ_HOME_CONT = "/home/inj/.injective"

# ノード設定（env があれば env 優先）
INJ_NODE = os.environ.get("INJ_NODE", "https://k8s.testnet.tm.injective.network:443")
INJ_CHAIN_ID = os.environ.get("INJ_CHAIN_ID", "injective-888")

# 署名・アドレス
KEY_NAME = "mykey"
MY_ADDR = "inj1ac05aljaxdg889cdlsmx60rfmjsykfthn6n53w"

# コントラクト code_id（あなたの環境に合わせて変更）
CODE_ID = 39052  # ← ログに出ていた code_id

# MSG_*.json が入っているディレクトリ
MSG_DATA_DIR = str(BASE_DIR / "MSG_DATA")

# gas 等
GAS_ADJ = "1.3"
FEES = "5000000000000000inj"

# メッセージ送信間隔（秒）
INTERVAL_SECONDS = 15

# デバッグ用: True だと docker を実行せず print だけする
DEBUG_PRINT_ONLY = False  # 実際に流したくなければ True に

# manage_filename.csv（実行時間と txhash CSV ファイル名を管理）
MANAGE_FILENAME_CSV = BASE_DIR / "manage_filename.csv"


# ==============================
# docker ユーティリティ
# ==============================

def build_docker_base_args() -> List[str]:
    base: List[str] = [
        DOCKER,
        "run",
        "--rm",
        "-i",
        "--entrypoint",
        CLI_ENTRYPOINT_CONTAINER,
        "-v",
        f"{CLI_ENTRYPOINT_HOST}:{CLI_ENTRYPOINT_CONTAINER}:ro",
        "-v",
        f"{INJ_HOME_HOST}:{INJ_HOME_CONT}",
    ]
    if INJ_NODE:
        base += ["-e", f"INJ_NODE={INJ_NODE}"]
    if INJ_CHAIN_ID:
        base += ["-e", f"INJ_CHAIN_ID={INJ_CHAIN_ID}"]
    base.append(INJ_DOCKER_IMAGE)
    return base


def print_docker_cmd(args: List[str]) -> None:
    full = build_docker_base_args() + args
    cmd_str = " ".join(shlex.quote(a) for a in full)
    print("[DEBUG docker cmd]")
    print(cmd_str)


def run_inj_cli(args: List[str], label: str = "") -> subprocess.CompletedProcess:
    full = build_docker_base_args() + args
    cmd_str = " ".join(shlex.quote(a) for a in full)
    if label:
        print(f"[run_inj_cli] {label}")
    print(cmd_str)

    res = subprocess.run(
        full,
        text=True,
        capture_output=True,
        check=False,
    )

    if res.stdout:
        print("[stdout]")
        print(res.stdout)
    if res.stderr:
        print("[stderr]")
        print(res.stderr)

    if res.returncode != 0:
        raise RuntimeError(f"injective CLI failed (label={label}, code={res.returncode})")

    return res


# ==============================
# JSON ログからイベント属性を取る
# ==============================

def parse_attr_from_logs(obj: Dict[str, Any], event_type: str, key: str) -> Optional[str]:
    try:
        logs = obj.get("logs")
        if not isinstance(logs, list) or not logs:
            return None
        events = logs[0].get("events", [])
        for ev in events:
            if ev.get("type") == event_type:
                for attr in ev.get("attributes", []):
                    if attr.get("key") == key:
                        return attr.get("value")
    except Exception:
        pass
    return None


def parse_attr_from_events(obj: Dict[str, Any], event_type: str, key: str) -> Optional[str]:
    try:
        events = obj.get("events")
        if not isinstance(events, list):
            return None
        for ev in events:
            if ev.get("type") == event_type:
                for attr in ev.get("attributes", []):
                    if attr.get("key") == key:
                        val = attr.get("value", "")
                        if key == "contract_address":
                            val = val.strip('"')
                        return val
    except Exception:
        pass
    return None


def extract_contract_address(obj: Dict[str, Any]) -> Optional[str]:
    # logs 経由
    for ev_type, k in [
        ("instantiate", "_contract_address"),
        ("wasm", "_contract_address"),
    ]:
        v = parse_attr_from_logs(obj, ev_type, k)
        if v:
            return v

    # top-level events 経由
    for ev_type, k in [
        ("instantiate", "_contract_address"),
        ("wasm", "_contract_address"),
        ("cosmwasm.wasm.v1.EventContractInstantiated", "contract_address"),
    ]:
        v = parse_attr_from_events(obj, ev_type, k)
        if v:
            return v

    return None


# ==============================
# MSG_DATA 読み込み
# ==============================

def load_test_payloads(dir_path: str) -> Dict[str, Any]:
    base = Path(dir_path)
    if not base.exists():
        print(f"[payload] dir not found: {dir_path} (payload なしで続行)")
        return {}

    payloads: Dict[str, Any] = {}
    for p in base.glob("*.json"):
        try:
            with p.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                payloads[p.stem] = data
            else:
                print(f"[payload] {p.name} は JSON object ではないため無視します")
        except Exception as e:
            print(f"[payload] {p.name} の読み込みに失敗: {e} (無視)")
    print(f"[payload] loaded {len(payloads)} files from {dir_path}")
    return payloads


def build_msg_with_payload(
    kind: str,
    base_fields: Dict[str, Any],
    payloads: Dict[str, Any],
) -> Dict[str, Any]:
    body = dict(base_fields)
    pl = payloads.get(kind)
    if pl is not None:
        body["payload"] = pl
    return {kind: body}


# ==============================
# tx: instantiate / execute / query
# ==============================

def query_tx_json(txhash: str) -> Dict[str, Any]:
    args: List[str] = [
        "query",
        "tx",
        txhash,
        "-o",
        "json",
    ]
    if DEBUG_PRINT_ONLY:
        print_docker_cmd(args)
        print("[DEBUG query tx] ダミー {} を返します")
        return {}

    res = run_inj_cli(args, label=f"query tx {txhash}")
    try:
        out = json.loads(res.stdout)
    except Exception as e:
        raise RuntimeError(f"query tx JSON parse error: {e}\nstdout={res.stdout}")
    return out


def tx_instantiate(code_id: int, init_msg: Dict[str, Any], label: str, admin_addr: str, from_key: str) -> str:
    print("========================================")
    print(f"[instantiate] code_id={code_id}, label={label}, admin={admin_addr}, from={from_key}")
    print("[instantiate] init_msg:")
    print(json.dumps(init_msg, indent=2, ensure_ascii=False))
    print("========================================")

    init_str = json.dumps(init_msg, ensure_ascii=False, separators=(",", ":"))

    args: List[str] = [
        "tx",
        "wasm",
        "instantiate",
        str(code_id),
        init_str,
        "--label",
        label,
        "--admin",
        admin_addr,
        "--from",
        from_key,
        "--keyring-backend",
        "test",
        "--gas",
        "auto",
        "--gas-adjustment",
        GAS_ADJ,
        "--fees",
        FEES,
        "-y",
        "-o",
        "json",
    ]

    if DEBUG_PRINT_ONLY:
        print_docker_cmd(args)
        print("[DEBUG instantiate] 実行せず dummy contract addr を返します")
        return "inj1debugcontractaddressxxxxxxxxxxxx"

    res = run_inj_cli(args, label="instantiate")

    try:
        out = json.loads(res.stdout)
    except Exception as e:
        raise RuntimeError(f"instantiate JSON parse error: {e}\nstdout={res.stdout}")

    txhash = out.get("txhash")
    if not txhash:
        raise RuntimeError(f"instantiate で txhash を取得できませんでした: {res.stdout}")

    print(f"[instantiate] txhash={txhash}")

    # instantiate stdout 自体を試す
    contract_addr = extract_contract_address(out)
    if contract_addr:
        print(f"[instantiate result] contract(from instantiate stdout) = {contract_addr}")
        return contract_addr

    # query tx で再試行
    for i in range(10):
        print(f"[instantiate] query tx (trial {i+1}/10)...")
        tx_json = query_tx_json(txhash)
        contract_addr = extract_contract_address(tx_json)
        if contract_addr:
            print(f"[instantiate result] contract(from query tx) = {contract_addr}")
            return contract_addr
        time.sleep(2)

    raise RuntimeError(
        "query tx から contract address を取得できませんでした。\n"
        f"txhash={txhash}"
    )


def tx_execute(contract_addr: str, msg: Dict[str, Any], from_key: str) -> str:
    top_key = list(msg.keys())[0] if msg else ""
    print("========================================")
    print(f"[execute] contract={contract_addr}")
    print(f"[execute] from    ={from_key}")
    print(f"[execute] type    ={top_key}")
    print("[execute] msg body:")
    print(json.dumps(msg, indent=2, ensure_ascii=False))
    print("========================================")

    json_str = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))

    args: List[str] = [
        "tx",
        "wasm",
        "execute",
        contract_addr,
        json_str,
        "--from",
        from_key,
        "--keyring-backend",
        "test",
        "--gas",
        "auto",
        "--gas-adjustment",
        GAS_ADJ,
        "--fees",
        FEES,
        "-y",
    ]

    if DEBUG_PRINT_ONLY:
        print_docker_cmd(args)
        print("[DEBUG execute] 実行せず dummy txhash を返します")
        return "TXHASH_DEBUG"

    res = run_inj_cli(args, label=f"execute {top_key}")

    txhash = ""
    for line in res.stdout.splitlines():
        if line.startswith("txhash:"):
            txhash = line.split(":", 1)[1].strip()
            break

    print(f"[execute result] {top_key} -> txhash={txhash}")
    return txhash


def query_smart(contract_addr: str, query_msg: Dict[str, Any]) -> Dict[str, Any]:
    print("----------------------------------------")
    print(f"[query] contract={contract_addr}")
    print("[query msg]")
    print(json.dumps(query_msg, indent=2, ensure_ascii=False))
    print("----------------------------------------")

    json_str = json.dumps(query_msg, ensure_ascii=False, separators=(",", ":"))

    args: List[str] = [
        "query",
        "wasm",
        "contract-state",
        "smart",
        contract_addr,
        json_str,
        "-o",
        "json",
    ]

    if DEBUG_PRINT_ONLY:
        print_docker_cmd(args)
        print("[DEBUG query] 実行せず {} を返します")
        return {}

    res = run_inj_cli(args, label="query smart")

    try:
        out = json.loads(res.stdout)
        data = out.get("data", {})
    except Exception as e:
        print(f"[query] JSON parse error: {e}")
        data = {}
    return data


def sleep_interval():
    if INTERVAL_SECONDS <= 0:
        return
    if DEBUG_PRINT_ONLY:
        print(f"[sleep] DEBUG_PRINT_ONLY=True のため待機スキップ ({INTERVAL_SECONDS}s)")
        return
    print(f"[sleep] {INTERVAL_SECONDS} 秒待機します...")
    time.sleep(INTERVAL_SECONDS)


# ==============================
# main
# ==============================

def main():
    print("===== SETTINGS =====")
    print(f"DEBUG_PRINT_ONLY   = {DEBUG_PRINT_ONLY}")
    print(f"DOCKER             = {DOCKER}")
    print(f"INJ_DOCKER_IMAGE   = {INJ_DOCKER_IMAGE}")
    print(f"CLI_ENTRYPOINT_HOST= {CLI_ENTRYPOINT_HOST}")
    print(f"INJ_NODE           = {INJ_NODE}")
    print(f"INJ_CHAIN_ID       = {INJ_CHAIN_ID}")
    print(f"KEY_NAME           = {KEY_NAME}")
    print(f"MY_ADDR            = {MY_ADDR}")
    print(f"CODE_ID            = {CODE_ID}")
    print(f"MSG_DATA_DIR       = {MSG_DATA_DIR}")
    print(f"INTERVAL_SECONDS   = {INTERVAL_SECONDS}")
    print("====================")

    if CODE_ID <= 0:
        raise RuntimeError("CODE_ID が 0 以下です。CODE_ID に自分の code_id を設定してください。")

    if not Path(CLI_ENTRYPOINT_HOST).is_file():
        raise RuntimeError(f"cli-entrypoint.sh が見つかりません: {CLI_ENTRYPOINT_HOST}")

    # MSG_DATA 読み込み
    payloads = load_test_payloads(MSG_DATA_DIR)

    # 1) コントラクトを instantiate してアドレス取得
    contract_addr = tx_instantiate(
        CODE_ID,
        init_msg={"admin": MY_ADDR},
        label="debate-sequence-payload",
        admin_addr=MY_ADDR,
        from_key=KEY_NAME,
    )

    print(f"\n[NEW CONTRACT] {contract_addr}\n")

    # 全 txhash を貯める
    tx_records: List[Tuple[str, str]] = []

    # 2) シーケンス送信（Initialize → Debate → Summarizer）

    # Initialize
    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Initialize_Alfa",
            {"alfa_addr": MY_ADDR, "content": "Alfa opening message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Initialize_Alfa", txhash))
    sleep_interval()

    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Initialize_Bravo",
            {"bravo_addr": MY_ADDR, "content": "Bravo opening message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Initialize_Bravo", txhash))
    sleep_interval()

    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Initialize_Charlie",
            {"charlie_addr": MY_ADDR, "content": "Charlie opening message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Initialize_Charlie", txhash))
    sleep_interval()

    # get_config
    cfg = query_smart(contract_addr, {"get_config": {}})
    print("\n[GetConfig result]")
    print(json.dumps(cfg, indent=2, ensure_ascii=False))

    # Turn 1
    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Debater_Alfa_turn1",
            {"content": "Alfa turn1 message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Debater_Alfa_turn1", txhash))
    sleep_interval()

    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Debater_Bravo_turn1",
            {"content": "Bravo turn1 message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Debater_Bravo_turn1", txhash))
    sleep_interval()

    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Debater_Charlie_turn1",
            {"content": "Charlie turn1 message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Debater_Charlie_turn1", txhash))
    sleep_interval()

    # Turn 2
    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Debater_Alfa_turn2",
            {"content": "Alfa turn2 message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Debater_Alfa_turn2", txhash))
    sleep_interval()

    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Debater_Bravo_turn2",
            {"content": "Bravo turn2 message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Debater_Bravo_turn2", txhash))
    sleep_interval()

    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Debater_Charlie_turn2",
            {"content": "Charlie turn2 message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Debater_Charlie_turn2", txhash))
    sleep_interval()

    # Summarizer
    txhash = tx_execute(
        contract_addr,
        build_msg_with_payload(
            "MSG_Summarizer_Delta",
            {"delta_addr": MY_ADDR, "content": "Delta summary message"},
            payloads,
        ),
        KEY_NAME,
    )
    tx_records.append(("MSG_Summarizer_Delta", txhash))

    # Transcript
    transcript = query_smart(
        contract_addr,
        {"get_transcript": {"start": 0, "limit": 100}},
    )
    print("\n[GetTranscript result]")
    print(json.dumps(transcript, indent=2, ensure_ascii=False))

    # ---- txhash を CSV に出力 & manage_filename.csv を更新 ----
    if not DEBUG_PRINT_ONLY:
        # コントラクトアドレス先頭10桁でファイル名を決める
        prefix = contract_addr[:10]
        csv_filename = f"txhash_log_{prefix}.csv"
        csv_path = Path(__file__).parent / csv_filename

        # 1) txhash ログ CSV の更新
        file_exists = csv_path.exists()
        with csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(["seq", "msg_type", "txhash", "contract_addr"])
            for idx, (msg_type, txhash) in enumerate(tx_records, start=1):
                writer.writerow([idx, msg_type, txhash, contract_addr])
        print(f"\n[CSV] txhash を {csv_path} に追記しました")

        # 2) manage_filename.csv に実行時間とファイル名を記録
        now_str = datetime.utcnow().isoformat() + "Z"
        mf_exists = MANAGE_FILENAME_CSV.exists()
        with MANAGE_FILENAME_CSV.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not mf_exists:
                writer.writerow(["timestamp", "contract_addr", "csv_filename"])
            writer.writerow([now_str, contract_addr, csv_filename])
        print(f"[MANAGE] {MANAGE_FILENAME_CSV} に (timestamp, contract_addr, csv_filename) を追記しました")

    else:
        print("\n[CSV] DEBUG_PRINT_ONLY=True のため CSV 出力はスキップしました")

    print("\nAll done.")


if __name__ == "__main__":
    main()
