#!/usr/bin/env python3
import csv
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import List, Dict, Any

BASE_DIR = Path(__file__).parent.resolve()

DOCKER = "docker"
INJ_DOCKER_IMAGE = "injective-ubuntu"

CLI_ENTRYPOINT_CONTAINER = "/usr/local/bin/entrypoint.cli.sh"
CLI_ENTRYPOINT_HOST = str((BASE_DIR / "INJ_APP" / "cli-entrypoint.sh").resolve())

INJ_HOME_HOST = str(Path.home() / ".injective")
INJ_HOME_CONT = "/home/inj/.injective"

INJ_NODE = os.environ.get("INJ_NODE", "https://k8s.testnet.tm.injective.network:443")
INJ_CHAIN_ID = os.environ.get("INJ_CHAIN_ID", "injective-888")

DEBUG_PRINT_ONLY = False  # True にすると query せずコマンドだけ表示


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


def query_tx_json(txhash: str) -> Dict[str, Any]:
    args: List[str] = ["query", "tx", txhash, "-o", "json"]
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


def main():
    if len(sys.argv) < 2:
        print("使い方: python3 dump_txs_from_csv.py txhash_log_xxx.csv")
        sys.exit(1)

    csv_file = Path(sys.argv[1]).resolve()
    if not csv_file.exists():
        print(f"CSV ファイルが見つかりません: {csv_file}")
        sys.exit(1)

    entry = Path(CLI_ENTRYPOINT_HOST)
    if not entry.exists() or not entry.is_file():
        print(f"cli-entrypoint.sh が見つかりません: {CLI_ENTRYPOINT_HOST}")
        sys.exit(1)

    print(f"[INFO] 読み込み CSV: {csv_file}")

    # prefix はファイル名から推測（txhash_log_<prefix>.csv 前提）
    stem = csv_file.stem  # 例: txhash_log_inj1p6p4crr
    if stem.startswith("txhash_log_"):
        prefix = stem[len("txhash_log_"):]
    else:
        prefix = "unknown"

    out_path = csv_file.with_name(f"txdetails_{prefix}.jsonl")
    print(f"[INFO] 出力 JSONL: {out_path}")

    # CSV を読み込んで、各 txhash について query tx を行う
    with csv_file.open("r", encoding="utf-8") as f_in, \
            out_path.open("w", encoding="utf-8") as f_out:

        reader = csv.DictReader(f_in)
        if "txhash" not in reader.fieldnames:
            print("[ERROR] CSV に 'txhash' カラムがありません")
            sys.exit(1)

        count = 0
        for row in reader:
            txhash = row.get("txhash", "").strip()
            if not txhash:
                continue

            seq = row.get("seq", "")
            msg_type = row.get("msg_type", "")

            print(f"[INFO] query txhash={txhash} (seq={seq}, msg_type={msg_type})")
            tx_json = query_tx_json(txhash)

            record = {
                "seq": seq,
                "msg_type": msg_type,
                "txhash": txhash,
                "tx": tx_json,
            }
            f_out.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1

    print(f"[DONE] 合計 {count} 件の TX を {out_path} に書き出しました")


if __name__ == "__main__":
    main()
