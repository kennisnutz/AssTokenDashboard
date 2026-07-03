import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional

from tqdm import tqdm
from web3 import Web3

from .abi import FACTORY_ABI, MULTICALL3_ABI, MULTICALL3_ADDRESS


class PairManager:
    def __init__(self, w3: Web3, config):
        self.w3 = w3
        self.config = config
        self.factory = w3.eth.contract(
            address=Web3.to_checksum_address(config.factory_address),
            abi=FACTORY_ABI,
        )
        self.multicall = w3.eth.contract(
            address=Web3.to_checksum_address(MULTICALL3_ADDRESS),
            abi=MULTICALL3_ABI,
        )

    def get_all_pairs(self) -> List[dict]:
        if self.config.bscscan_api_key:
            return self._from_bscscan()
        return self._from_allpairs()

    # ── BscScan API path (fast, includes creation block) ─────────

    def _from_bscscan(self) -> List[dict]:
        import requests

        topic0 = "0x0d3648bd0f6ba80134a33ba9275ac585d9d315f0ad8355cddefde31afa28d0e9"
        latest = self.w3.eth.block_number
        chunk = self.config.max_block_range
        pairs = []
        seen = set()

        from_block = self.config.start_block or 5875250
        to_block = min(from_block + chunk, latest)

        print(f"  Scanning PairCreated via BscScan…")
        with tqdm(total=latest - from_block, unit="blocks") as pbar:
            retries = 0
            while from_block < latest:
                url = (
                    "https://api.bscscan.com/api"
                    "?module=logs&action=getLogs"
                    f"&fromBlock={from_block}"
                    f"&toBlock={to_block}"
                    f"&address={self.config.factory_address}"
                    f"&topic0={topic0}"
                    f"&apikey={self.config.bscscan_api_key}"
                )
                try:
                    resp = requests.get(url, timeout=30).json()
                except Exception as e:
                    print(f"\n  BscScan error at block {from_block}: {e}")
                    retries += 1
                    if retries > 5:
                        print(f"  Too many retries, giving up.")
                        break
                    time.sleep(5)
                    continue

                retries = 0

                if resp.get("status") != "1":
                    msg = resp.get("message", "").lower()
                    if "rate" in msg:
                        time.sleep(1)
                        continue
                    if not isinstance(resp.get("result"), list):
                        print(f"\n  BscScan error: {resp.get('message')} (block {from_block})")
                        time.sleep(5)
                        continue

                if isinstance(resp.get("result"), list):
                    for log in resp["result"]:
                        pair_hex = "0x" + log["data"][26:66]
                        pair = Web3.to_checksum_address(pair_hex)
                        if pair in seen:
                            continue
                        seen.add(pair)
                        token0 = Web3.to_checksum_address("0x" + log["topics"][1][26:66])
                        token1 = Web3.to_checksum_address("0x" + log["topics"][2][26:66])
                        creation_block = int(log["blockNumber"], 16)
                        pairs.append({
                            "pair": pair,
                            "token0": token0,
                            "token1": token1,
                            "creation_block": creation_block,
                        })

                pbar.update(to_block - from_block + 1)
                from_block = to_block + 1
                to_block = min(from_block + chunk - 1, latest)
                time.sleep(0.25)

        print(f"  Found {len(pairs)} pairs via BscScan")
        return pairs

    # ── allPairs() enumeration path (no API key needed) ─────────

    def _from_allpairs(self) -> List[dict]:
        total = self.factory.functions.allPairsLength().call()
        print(f"  Factory has {total:,} pairs total")
        return self._batch_allpairs(total)

    def _batch_allpairs(self, total: int) -> List[dict]:
        sig = Web3.keccak(text="allPairs(uint256)")[:4]
        calls = []
        for i in range(total):
            encoded = bytes(sig) + i.to_bytes(32, "big")
            calls.append((self.config.factory_address, encoded))

        # Load progress if available
        progress = self._load_progress()
        start_idx = progress.get("pair_discovery", 0)

        results = self._multicall(calls, 500, desc="Pair addresses", start_idx=start_idx)

        # Save progress after finishing
        self._save_progress({"pair_discovery": len(calls)})

        out = []
        for data in results:
            if data and len(data) >= 32:
                addr = Web3.to_checksum_address("0x" + data[-20:].hex())
                out.append({"pair": addr, "creation_block": 0})
        return out

    def _multicall(self, calls: list, batch_size: int, desc: str, start_idx: int = 0) -> List[Optional[bytes]]:
        results = []
        batch_starts = list(range(0, len(calls), batch_size))
        if start_idx > 0:
            batch_starts = [b for b in batch_starts if b >= start_idx]

        for start in tqdm(batch_starts, desc=desc, unit="batch", initial=start_idx // batch_size, total=len(batch_starts)):
            batch = calls[start : start + batch_size]
            retries = 3
            success = False
            for attempt in range(retries):
                try:
                    _, ret = self.multicall.functions.aggregate(
                        [(Web3.to_checksum_address(a), bytes(b)) for a, b in batch]
                    ).call()
                    results.extend(ret)
                    success = True
                    self._save_progress({"pair_discovery": start + len(batch)})
                    break
                except Exception:
                    if attempt < retries - 1:
                        time.sleep(2 ** attempt)
                    else:
                        # Fall back to concurrent individual calls
                        batch_results = [None] * len(batch)
                        with ThreadPoolExecutor(max_workers=20) as pool:
                            fut_map = {
                                pool.submit(self.w3.eth.call, {"to": Web3.to_checksum_address(addr), "data": bytes(calldata)}): i
                                for i, (addr, calldata) in enumerate(batch)
                            }
                            for fut in as_completed(fut_map):
                                i = fut_map[fut]
                                try:
                                    batch_results[i] = fut.result()
                                except Exception:
                                    batch_results[i] = None
                        results.extend(batch_results)
                        self._save_progress({"pair_discovery": start + len(batch)})
        return results

    def _load_progress(self) -> dict:
        path = self.config.progress_file
        try:
            with open(path) as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save_progress(self, data: dict):
        path = self.config.progress_file
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            existing = self._load_progress()
            existing.update(data)
            with open(path, "w") as f:
                json.dump(existing, f)
        except Exception:
            pass
