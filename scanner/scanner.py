import csv
import os
import time
from datetime import datetime
from typing import List

from tqdm import tqdm
from web3 import Web3

from .factory import PairManager
from .pair import batch_check_reserves, get_token_metadata


class Scanner:
    def __init__(self, w3: Web3, config):
        self.w3 = w3
        self.config = config
        self.pair_manager = PairManager(w3, config)
        self._ts_cache = {}

    def _block_timestamp(self, block_num: int) -> int:
        if block_num not in self._ts_cache:
            self._ts_cache[block_num] = self.w3.eth.get_block(block_num)["timestamp"]
        return self._ts_cache[block_num]

    def run(self) -> List[dict]:
        print("=" * 62)
        print("  PancakeSwap V1 \u2014 Abandoned Liquidity Pool Scanner")
        print("=" * 62)

        # ── 1. Discover all pairs ─────────────────────────────────
        print("\n[1/5] Discovering all pairs\u2026")
        all_pairs = self.pair_manager.get_all_pairs()
        print(f"  Total pairs discovered: {len(all_pairs):,}")

        # ── 2. Batch check reserves ───────────────────────────────
        print(f"\n[2/5] Checking reserves ({len(all_pairs):,} pairs)\u2026")
        pair_addresses = [p["pair"] for p in all_pairs]
        reserves = batch_check_reserves(
            self.w3, pair_addresses, self.config.wbnb_address,
            batch_size=500, max_workers=self.config.max_workers,
        )

        qualified = []
        for i, r in enumerate(reserves):
            if r is None:
                continue
            bnb_raw, last_ts, other_token = r
            bnb_val = bnb_raw / 10 ** 18
            if bnb_val >= self.config.min_bnb:
                qualified.append({
                    "pair_address": all_pairs[i]["pair"],
                    "token_address": other_token,
                    "bnb_reserve": bnb_val,
                    "last_activity_ts": last_ts,
                    "creation_block": all_pairs[i].get("creation_block", 0),
                })

        print(f"  Pools with \u2265{self.config.min_bnb} BNB: {len(qualified)}")

        # ── 3. Filter by inactivity ───────────────────────────────
        print(f"\n[3/5] Filtering (\u2265{self.config.inactivity_days}d inactive)\u2026")
        cutoff = time.time() - self.config.inactivity_days * 86400
        abandoned = [q for q in qualified if q["last_activity_ts"] < cutoff]
        print(f"  Qualified (\u2265{self.config.min_bnb} BNB): {len(qualified)}")
        print(f"  Abandoned (also \u2265{self.config.inactivity_days}d): {len(abandoned)}")

        # ── 4. Token metadata ─────────────────────────────────────
        target_pools = abandoned if abandoned else qualified
        print(f"\n[4/5] Fetching token metadata for {len(target_pools)} pools\u2026")
        tokens = [a["token_address"] for a in target_pools]
        meta_list = get_token_metadata(self.w3, tokens, self.config.max_workers)
        for a, (name, symbol, decimals) in zip(target_pools, meta_list):
            a["token_name"] = name
            a["token_symbol"] = symbol
            a["token_decimals"] = decimals

        # ── 5. Resolve creation timestamps ────────────────────────
        print(f"\n[5/5] Resolving creation dates\u2026")
        self._resolve_launch_dates(target_pools)

        # ── Output ────────────────────────────────────────────────
        if not qualified:
            print("\n  No pools found.")
            return abandoned
        self._write_csv(abandoned or qualified, "abandoned_pools.csv")
        self._write_csv(qualified, "all_qualified_pools.csv")
        if abandoned:
            self._print_summary(abandoned)
        self._print_summary(qualified, "All Qualified Pools")
        return abandoned

    def _resolve_launch_dates(self, pools: List[dict]):
        seen = {}
        for p in pools:
            b = p.get("creation_block", 0)
            if b and b not in seen:
                seen[b] = None
        for b in tqdm(seen, desc="Block timestamps", unit="block"):
            seen[b] = self._block_timestamp(b)
        for p in pools:
            b = p.get("creation_block", 0)
            p["creation_ts"] = seen.get(b, 0)

    def _write_csv(self, pools: List[dict], filename: str = "abandoned_pools.csv"):
        os.makedirs(self.config.output_dir, exist_ok=True)
        path = os.path.join(self.config.output_dir, filename)
        pools = sorted(pools, key=lambda p: p["bnb_reserve"], reverse=True)

        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow([
                "Token Name", "Token Symbol", "Token Address", "Pair Address",
                "Launch Date (UTC)", "Last Activity (UTC)", "Days Inactive",
                "BNB Reserve",
            ])
            for p in pools:
                w.writerow([
                    p["token_name"],
                    p["token_symbol"],
                    p["token_address"],
                    p["pair_address"],
                    self._ts_str(p.get("creation_ts", 0)),
                    self._ts_str(p["last_activity_ts"]),
                    f"{(time.time() - p['last_activity_ts']) / 86400:.1f}",
                    f"{p['bnb_reserve']:.4f}",
                ])
        print(f"\n  Report  \u2192 {path}")

    def _print_summary(self, pools: List[dict], title: str = "Abandoned Pools"):
        pools = sorted(pools, key=lambda p: p["bnb_reserve"], reverse=True)
        n = min(20, len(pools))
        print()
        print("=" * 62)
        print(f"  Top {n} {title} (by BNB)")
        print("=" * 62)
        print(f"  {'#':>3}  {'Token':<32} {'BNB':>12} {'Inactive':>9}")
        print("  " + "-" * 58)
        for i, a in enumerate(pools[:n], 1):
            label = a["token_symbol"]
            if a["token_name"] != "Unknown":
                label += f" \u00b7 {a['token_name'][:20]}"
            days = (time.time() - a["last_activity_ts"]) / 86400
            print(f"  {i:>3}  {label:<32} {a['bnb_reserve']:>12.2f} {days:>7.0f}d")

    @staticmethod
    def _ts_str(ts: int) -> str:
        if not ts:
            return "Unknown"
        return datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
