#!/usr/bin/env python3
"""PancakeSwap V1 Pool Forensics Analyzer.

Uses eth_call for on-chain current state, plus BscScan web pages
for holder counts and contract verification info.
"""
import csv
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from web3 import Web3

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from config import Config

OUTPUT_DIR = "output/analysis"
os.makedirs(OUTPUT_DIR, exist_ok=True)

WBNB = Web3.to_checksum_address("0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c")
ZERO_ADDR = "0x0000000000000000000000000000000000000000"
DEAD_ADDR = "0x000000000000000000000000000000000000dEaD"

ERC20_ABI = [
    {"constant": True, "inputs": [], "name": "name", "outputs": [{"type": "string"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "symbol", "outputs": [{"type": "string"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"type": "uint8"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "totalSupply", "outputs": [{"type": "uint256"}], "type": "function"},
    {"constant": True, "inputs": [{"name": "_owner", "type": "address"}], "name": "balanceOf", "outputs": [{"type": "uint256"}], "type": "function"},
]

OWNER_ABI = [{"constant": True, "inputs": [], "name": "owner", "outputs": [{"type": "address"}], "type": "function"}]

PAIR_ABI = [
    {"constant": True, "inputs": [], "name": "token0", "outputs": [{"type": "address"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "token1", "outputs": [{"type": "address"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "getReserves", "outputs": [{"type": "uint112"}, {"type": "uint112"}, {"type": "uint32"}], "type": "function"},
]


def _ts_str(ts: int) -> str:
    if not ts:
        return "Unknown"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def fetch_bscscan_token_data(token_addr: str) -> dict:
    url = f"https://bscscan.com/token/{token_addr}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return {"error": str(e)}

    data = {"holders": None, "verified": False, "compiler": None, "contract_name": None}

    m = re.search(r'<div[^>]*>Holders<.*?>\s*([\d,]+)\s*<', html, re.DOTALL)
    if m:
        data["holders"] = int(m.group(1).replace(",", ""))

    m = re.search(r'Source Code Verified', html)
    if m:
        data["verified"] = True
        mc = re.search(r'Contract Name[^<]*<[^>]*>\s*([^<\s]+)', html)
        if mc:
            data["contract_name"] = mc.group(1).strip()
        mv = re.search(r'Compiler Version[^<]*<[^>]*>\s*([^<\s]+)', html)
        if mv:
            data["compiler"] = mv.group(1).strip()

    m = re.search(r'Max Total Supply[^<]*<[^>]*>\s*([\d,]+)', html)
    if m:
        data["max_total_supply"] = m.group(1).replace(",", "")

    return data


def get_holder_count_via_bscscan_badge(token_addr: str) -> int:
    """Try the bscscan badge page for holder counts."""
    url = f"https://bscscan.com/token/{token_addr}#tokenHolderBalance"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="replace")
        m = re.search(r'<div[^>]*>\s*Holders\s*<[^>]*>\s*([\d,]+)\s*<', html, re.DOTALL)
        if m:
            return int(m.group(1).replace(",", ""))
    except Exception:
        pass
    return 0


def analyze_pool(w3: Web3, pool: dict) -> dict:
    pair_addr = pool["pair_address"]
    token_addr = pool["token_address"]
    bnb_reserve = float(pool["bnb_reserve"])
    token_name = pool.get("token_name", "?")
    token_symbol = pool.get("token_symbol", "?")

    r = {
        "token_name": token_name,
        "token_symbol": token_symbol,
        "token_address": token_addr,
        "pair_address": pair_addr,
        "bnb_reserve": bnb_reserve,
    }

    pair_checksum = Web3.to_checksum_address(pair_addr)
    token_checksum = Web3.to_checksum_address(token_addr)
    current_block = w3.eth.block_number

    # ── BscScan web data ──
    print(f"  Fetching BscScan data ...", end=" ", flush=True)
    bsc_data = fetch_bscscan_token_data(token_addr)
    if bsc_data.get("holders"):
        r["holders"] = bsc_data["holders"]
        print(f"{r['holders']:,} holders", end="")
    if bsc_data.get("verified"):
        r["contract_verified"] = True
        r["contract_name"] = bsc_data.get("contract_name")
        r["compiler_version"] = bsc_data.get("compiler")
        print(f", verified ({r.get('contract_name', '?')})", end="")
    if bsc_data.get("max_total_supply"):
        r["max_total_supply"] = int(bsc_data["max_total_supply"])
    print()

    # ── Token info ──
    print(f"  Token info ... ", end="", flush=True)
    token = w3.eth.contract(address=token_checksum, abi=ERC20_ABI)
    try:
        r["total_supply"] = token.functions.totalSupply().call()
    except Exception:
        r["total_supply"] = None
    try:
        r["decimals"] = token.functions.decimals().call()
    except Exception:
        r["decimals"] = 18
    try:
        owner_contract = w3.eth.contract(address=token_checksum, abi=OWNER_ABI)
        owner = owner_contract.functions.owner().call()
        r["owner"] = owner
        r["ownership_renounced"] = owner in (ZERO_ADDR, DEAD_ADDR)
    except Exception:
        r["owner"] = None
        r["ownership_renounced"] = None
    print("done")

    # ── Pair info ──
    print(f"  Pair info ... ", end="", flush=True)
    try:
        pair = w3.eth.contract(address=pair_checksum, abi=PAIR_ABI)
        t0 = pair.functions.token0().call()
        t1 = pair.functions.token1().call()
        reserves = pair.functions.getReserves().call()
        r["token0"] = t0
        r["token1"] = t1
        r["reserve0"] = reserves[0]
        r["reserve1"] = reserves[1]
        r["blockTimestampLast"] = reserves[2]
        r["last_activity_ts"] = reserves[2]
        r["last_activity_date"] = _ts_str(reserves[2])

        if Web3.to_checksum_address(t0) == WBNB:
            r["wbnb_reserve_raw"] = reserves[0]
            r["token_reserve_raw"] = reserves[1]
            r["token_price_bnb"] = reserves[1] / (reserves[0] / 1e18) if reserves[0] > 0 else 0
        elif Web3.to_checksum_address(t1) == WBNB:
            r["wbnb_reserve_raw"] = reserves[1]
            r["token_reserve_raw"] = reserves[0]
            r["token_price_bnb"] = reserves[0] / (reserves[1] / 1e18) if reserves[1] > 0 else 0
    except Exception as e:
        print(f"error: {e}")
        pass
    print("done")

    # ── LP token burned % ──
    print(f"  LP token status ... ", end="", flush=True)
    try:
        lp = w3.eth.contract(address=pair_checksum, abi=ERC20_ABI)
        lp_supply = lp.functions.totalSupply().call()
        r["lp_total_supply"] = lp_supply
        burned = 0
        for addr in [ZERO_ADDR, DEAD_ADDR]:
            try:
                burned += lp.functions.balanceOf(Web3.to_checksum_address(addr)).call()
            except Exception:
                pass
        r["lp_burned"] = burned
        r["lp_burned_pct"] = round((burned / lp_supply) * 100, 1) if lp_supply else 0
        print(f"{r['lp_burned_pct']}% burned (total: {lp_supply:,})")
    except Exception as e:
        print(f"error: {e}")

    # ── WBNB balance of pair ──
    try:
        wbnb = w3.eth.contract(address=WBNB, abi=ERC20_ABI)
        wbnb_balance = wbnb.functions.balanceOf(pair_checksum).call()
        r["wbnb_balance"] = wbnb_balance / 1e18
        r["bnb_value_usd"] = (wbnb_balance / 1e18) * 557
    except Exception:
        pass

    # ── Token holder snapshot via balanceOf checks ──
    # (We can't get holder list without events, but we can check key addresses)
    print(f"  Checking key holders ...", flush=True)
    key_addrs = {
        "zero": ZERO_ADDR,
        "dead": DEAD_ADDR,
        "pair": pair_checksum,
    }
    if r.get("owner"):
        key_addrs["owner"] = r["owner"]

    key_balances = {}
    for label, addr in key_addrs.items():
        try:
            bal = token.functions.balanceOf(Web3.to_checksum_address(addr)).call()
            key_balances[label] = bal / (10 ** r.get("decimals", 18))
        except Exception:
            pass
    r["key_holder_balances"] = key_balances

    total = r.get("total_supply", 0) or 1
    for label, bal in key_balances.items():
        r[f"pct_held_by_{label}"] = round((bal / (total / (10 ** r.get("decimals", 18)))) * 100, 2) if total else 0

    print(f"    Owner holds: {key_balances.get('owner', 0):,.2f} tokens ({r.get('pct_held_by_owner', 0)}%)")
    print(f"    Pair holds:  {key_balances.get('pair', 0):,.2f} tokens ({r.get('pct_held_by_pair', 0)}%)")
    print(f"    Burned:      {key_balances.get('dead', 0) + key_balances.get('zero', 0):,.2f} tokens")

    # ── Flags ──
    r["flags"] = []
    if r.get("ownership_renounced"):
        r["flags"].append("OWNERSHIP_RENOUNCED")
    if r.get("lp_burned_pct") is not None:
        if r["lp_burned_pct"] >= 99:
            r["flags"].append("LP_99PCT_BURNED")
        elif r["lp_burned_pct"] < 50:
            r["flags"].append(f"LP_ONLY_{int(r['lp_burned_pct'])}PCT_BURNED")
    if r.get("holders"):
        if r["holders"] > 50000:
            r["flags"].append("MANY_HOLDERS")
        if r["holders"] < 1000:
            r["flags"].append("FEW_HOLDERS")
    if r.get("pct_held_by_owner", 0) > 50:
        r["flags"].append("OWNER_HOLDS_MAJORITY")
    if r.get("contract_verified"):
        r["flags"].append("CONTRACT_VERIFIED")
    if r.get("bnb_reserve", 0) >= 1000:
        r["flags"].append("HIGH_VALUE_POOL")

    print(f"  Flags: {', '.join(r['flags']) if r['flags'] else 'None'}")
    return r


def print_report(results):
    print("\n" + "=" * 110)
    print("  POOL FORENSICS ANALYSIS REPORT (Current State)")
    print("  Note: Full historical analysis requires BscScan API key (free) for event logs")
    print("=" * 110)

    for r in sorted(results, key=lambda x: x["bnb_reserve"], reverse=True):
        print(f"\n{'─' * 110}")
        print(f"  {r['token_name']} ({r['token_symbol']})")
        print(f"  {'─' * 55}")

        print(f"  Token:          {r['token_address']}")
        print(f"  Pair:           {r['pair_address']}")
        print(f"  BNB in Pool:    {r['bnb_reserve']:,.2f} BNB (≈${r.get('bnb_value_usd',0):,.0f})")

        if r.get("token0"):
            wbnb_side = "token0" if Web3.to_checksum_address(r["token0"]) == WBNB else "token1"
            print(f"  WBNB is:       {wbnb_side}")
            print(f"  Token Reserve: {r.get('token_reserve_raw', 0) / (10 ** r.get('decimals',18)):,.0f} tokens")
            print(f"  Price (implied): {r.get('token_price_bnb', 0):.2e} BNB per token")

        if r.get("last_activity_date"):
            print(f"  Last Activity:  {r['last_activity_date']}")

        if r.get("owner"):
            status = "RENOUNCED" if r.get("ownership_renounced") else "ACTIVE"
            print(f"  Contract Owner: [{status}] {r['owner'][:42]}")

        if r.get("holders"):
            print(f"  Holders:        {r['holders']:,}")
        if r.get("contract_verified"):
            print(f"  Contract:       Verified ({r.get('contract_name', '?')}, {r.get('compiler_version', '?')})")

        print(f"\n  ── TOKEN SUPPLY ──")
        dec = r.get("decimals", 18)
        total = r.get("total_supply", 0)
        if total:
            formatted = total / (10 ** dec)
            print(f"  Total Supply:   {formatted:,.2f} tokens")
        if r.get("max_total_supply"):
            print(f"  Max Supply:     {int(r['max_total_supply']):,}")

        print(f"\n  ── LP TOKENS ──")
        print(f"  Total LP:       {r.get('lp_total_supply', 0):,}")
        print(f"  Burned:         {r.get('lp_burned_pct', '?')}%")
        if r.get("key_holder_balances"):
            for label, bal in r["key_holder_balances"].items():
                pct = r.get(f"pct_held_by_{label}", 0)
                print(f"  {label.capitalize():<15} {bal:>20,.2f} ({pct:>5.1f}%)")

        print(f"\n  ── FLAGS ──")
        for flag in r.get("flags", []):
            print(f"    ◆ {flag}")

    # Summary table
    print(f"\n\n{'=' * 110}")
    print("  SUMMARY TABLE")
    print(f"{'=' * 110}")
    print(f"  {'Token':<16} {'BNB':>8} {'Value':>10} {'Holders':>8} {'LP%':>5} {'Owner':<9} {'Verified':<9} {'Trading'}")
    print(f"  {'─' * 16} {'─' * 8} {'─' * 10} {'─' * 8} {'─' * 5} {'─' * 9} {'─' * 9} {'─' * 12}")
    for r in sorted(results, key=lambda x: x["bnb_reserve"], reverse=True):
        sym = r["token_symbol"][:14]
        bnb = f"{r['bnb_reserve']:,.1f}"
        val = f"${r.get('bnb_value_usd', 0):,.0f}"
        holders = f"{r.get('holders', 0):,}" if r.get("holders") else "?"
        lp = f"{r.get('lp_burned_pct', 0):.0f}%"
        own = "None" if r.get("ownership_renounced") else ("Yes" if r.get("owner") else "?")
        verified = "Yes" if r.get("contract_verified") else "No"
        last_active = r.get("last_activity_date", "?")[5:16] if r.get("last_activity_date") else "?"
        print(f"  {sym:<16} {bnb:>8} {val:>10} {holders:>8} {lp:>5} {own:<9} {verified:<9} {last_active:<12}")


def main():
    config = Config()
    w3 = Web3(Web3.HTTPProvider(config.rpc_url, request_kwargs={"timeout": 30}))
    if not w3.is_connected():
        print("Failed to connect to BSC RPC")
        return 1

    csv_path = os.path.join(config.output_dir, "all_qualified_pools.csv")
    if not os.path.exists(csv_path):
        print(f"Error: {csv_path} not found.")
        return 1

    pools = []
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            pools.append(row)

    print(f"Analyzing {len(pools)} pools\n")

    results = []
    for pool in pools:
        print(f"\n{'=' * 60}")
        print(f"  {pool['Token Name']} ({pool['Token Symbol']}) — {pool['BNB Reserve']} BNB")
        print(f"{'=' * 60}")

        pd = {
            "pair_address": pool["Pair Address"],
            "token_address": pool["Token Address"],
            "bnb_reserve": pool["BNB Reserve"],
            "token_name": pool["Token Name"],
            "token_symbol": pool["Token Symbol"],
        }
        result = analyze_pool(w3, pd)
        results.append(result)

        safe_sym = "".join(c for c in result['token_symbol'] if c.isalnum() or c in '_-')[:20]
        with open(os.path.join(OUTPUT_DIR, f"{safe_sym}_{result['token_address'][:8]}.json"), "w") as f:
            json.dump(result, f, indent=2, default=str)

    print_report(results)

    with open(os.path.join(OUTPUT_DIR, "all_pools_analysis.json"), "w") as f:
        json.dump(results, f, indent=2, default=str)

    print(f"\nSaved to {OUTPUT_DIR}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
