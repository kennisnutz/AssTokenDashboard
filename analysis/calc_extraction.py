#!/usr/bin/env python3
"""Calculate BNB extraction from each pool if 2% of top-50 human-held tokens were sold."""
import csv
import json
import os
import statistics
from collections import defaultdict

HOLDERS_DIR = "holders"
OUTPUT_DIR = "output/analysis"
BNB_PRICE_USD = 557
FEE = 0.0025  # PancakeSwap V1 = 0.25%

FILE_TO_SYMBOL = {
    "ass": "ASS", "bornfire": "BONFIRE", "aquagoat": "AQUAGOAT",
    "spe": "SPE", "zep": "ZEP", "happy": "HAPPY", "moon": "MOONTOKEN",
    "dogefather": "Dogefather", "moonstar": "MOONSTAR", "ecp": "ECP",
    "feclipse": "FECLIPSE", "safeIcarus": "SAFEICARUS",
    "safemooncash": "SAFEMOONCASH", "safeRune": "SAFERUNE",
}

CEX_KW = {"mexc", "gate", "bitrue", "bitmart", "binance", "kucoin",
          "huobi", "okx", "crypto.com", "coinbase", "lbank", "cointiger",
          "hot wallet", "cex"}

NON_HUMAN = {
    "0x0000000000000000000000000000000000000000",
    "0x000000000000000000000000000000000000dead",
    "0x0000000000000000000000000000000000000001",
}

def is_non_human(addr: str, nametag: str) -> bool:
    if addr.lower() in NON_HUMAN:
        return True
    nl = nametag.lower()
    if any(kw in nl for kw in CEX_KW): return True
    if "pancake" in nl or "pair" in nl: return True
    if "null" in nl: return True
    return False

def parse_holders(filepath: str) -> list[dict]:
    rows = []
    with open(filepath, encoding="utf-8-sig", errors="replace") as f:
        for row in csv.DictReader(f):
            addr = row.get("Address", "").strip().lower()
            pct = float(row.get("Percentage", "0%").replace("%", "").strip() or 0)
            qty = float(row.get("Quantity", "0").replace(",", "").replace('"', "") or 0)
            nametag = row.get("Address_Nametag", "").strip()
            rows.append({"address": addr, "nametag": nametag, "quantity": qty, "percentage": pct})
    return rows

def main():
    with open(os.path.join(OUTPUT_DIR, "all_pools_analysis.json")) as f:
        pool_data = json.load(f)
    pool_by_sym = {}
    for p in pool_data:
        pool_by_sym[p["token_symbol"]] = p

    files = sorted(f for f in os.listdir(HOLDERS_DIR) if f.endswith(".csv"))
    results = []

    for fname in files:
        stem = os.path.splitext(fname)[0].strip()
        sym = FILE_TO_SYMBOL.get(stem, stem.upper())
        rows = parse_holders(os.path.join(HOLDERS_DIR, fname))
        pool = pool_by_sym.get(sym, {})
        if not pool:
            continue

        decimals = pool.get("decimals", 18)
        wbnb_raw = pool.get("wbnb_reserve_raw", 0)
        token_raw = pool.get("token_reserve_raw", 0)
        pool_bnb = pool.get("bnb_reserve", 0)
        pool_usd = pool.get("bnb_value_usd", 0)

        if wbnb_raw <= 0 or token_raw <= 0:
            continue

        # Filter to human wallets only
        human = [r for r in rows if not is_non_human(r["address"], r["nametag"])]
        total_human_tokens_display = sum(r["quantity"] for r in human)

        # 2% of human-held tokens, converted to raw units
        sell_amount_display = total_human_tokens_display * 0.02
        sell_amount_raw = int(sell_amount_display * (10 ** decimals))

        # Constant product: dy = y * dx_eff / (x + dx_eff) where dx_eff = dx * (1-fee)
        dx_eff = sell_amount_raw * (1 - FEE)
        bnb_out_raw = wbnb_raw * dx_eff / (token_raw + dx_eff) if (token_raw + dx_eff) > 0 else 0
        bnb_out = bnb_out_raw / 1e18  # WBNB has 18 decimals
        usd_out = bnb_out * BNB_PRICE_USD

        # Slippage
        bnb_per_token_before = (wbnb_raw / 1e18) / (token_raw / (10 ** decimals)) if token_raw > 0 else 0
        bnb_per_token_after = ((wbnb_raw - bnb_out_raw) / 1e18) / ((token_raw + sell_amount_raw) / (10 ** decimals)) if token_raw > 0 else 0
        slippage_pct = ((bnb_per_token_before - bnb_per_token_after) / bnb_per_token_before * 100) if bnb_per_token_before > 0 else 0

        # What % of pool BNB would this extract?
        pct_of_pool = (bnb_out / pool_bnb * 100) if pool_bnb > 0 else 0

        results.append({
            "token": sym,
            "human_wallets_top50": len(human),
            "total_human_tokens": total_human_tokens_display,
            "pct_of_supply_human": sum(r["percentage"] for r in human),
            "sell_2pct_tokens": sell_amount_display,
            "bnb_extracted": bnb_out,
            "usd_extracted": usd_out,
            "pct_of_pool_bnb": pct_of_pool,
            "pool_bnb": pool_bnb,
            "pool_usd": pool_usd,
            "slippage_pct": slippage_pct,
            "bnb_per_token_before_usd": bnb_per_token_before * BNB_PRICE_USD,
        })

    # Print table
    print("=" * 130)
    print("  BNB EXTRACTION ANALYSIS — If 2% of top-50 human-held tokens were sold at once")
    print("=" * 130)
    header = f"  {'Token':<14} {'Human':>5} {'Human%':>7} {'2% Tokens':>14} {'BNB Out':>10} {'$ Out':>10} {'%Pool':>6} {'Slippage':>9}"
    sep = f"  {'─' * 14} {'─' * 5} {'─' * 7} {'─' * 14} {'─' * 10} {'─' * 10} {'─' * 6} {'─' * 9}"
    print(f"\n{header}")
    print(sep)
    results.sort(key=lambda r: -r["bnb_extracted"])
    for r in results:
        print(f"  {r['token']:<14} {r['human_wallets_top50']:>5} {r['pct_of_supply_human']:>5.1f}% {r['sell_2pct_tokens']:>14,.0f} {r['bnb_extracted']:>9.4f} ${r['usd_extracted']:>8,.2f} {r['pct_of_pool_bnb']:>5.2f}% {r['slippage_pct']:>7.2f}%")

    # Summary
    print(f"\n{'─' * 130}")
    total_bnb = sum(r["bnb_extracted"] for r in results)
    total_usd = sum(r["usd_extracted"] for r in results)
    top5 = results[:5]
    print(f"  Total BNB extractable:   {total_bnb:.4f} BNB")
    print(f"  Total USD value:         ${total_usd:,.2f}")
    print(f"  Top 5 pools by extract:  {', '.join(r['token'] for r in top5)}")

    # Scenario: whale dumps 100% of holdings
    print(f"\n\n{'=' * 130}")
    print("  WORST CASE — Top human whale dumps 100% of their holdings")
    print("=" * 130)
    wh_header = f"  {'Token':<14} {'Top Whale %':>11} {'Whale Tokens':>16} {'BNB Out':>10} {'%Pool':>7} {'Slippage':>9}"
    wh_sep = f"  {'─' * 14} {'─' * 11} {'─' * 16} {'─' * 10} {'─' * 7} {'─' * 9}"
    print(f"\n{wh_header}")
    print(wh_sep)

    for fname in files:
        stem = os.path.splitext(fname)[0].strip()
        sym = FILE_TO_SYMBOL.get(stem, stem.upper())
        rows = parse_holders(os.path.join(HOLDERS_DIR, fname))
        pool = pool_by_sym.get(sym, {})
        if not pool: continue
        decimals = pool.get("decimals", 18)
        wbnb_raw = pool.get("wbnb_reserve_raw", 0)
        token_raw = pool.get("token_reserve_raw", 0)
        pool_bnb = pool.get("bnb_reserve", 0)

        human = [r for r in rows if not is_non_human(r["address"], r["nametag"])]
        if not human: continue
        whale = human[0]
        whale_tokens = whale["quantity"]
        whale_pct = whale["percentage"]

        sell_raw = int(whale_tokens * (10 ** decimals))
        dx_eff = sell_raw * (1 - FEE)
        bnb_out_raw = wbnb_raw * dx_eff / (token_raw + dx_eff) if (token_raw + dx_eff) > 0 else 0
        bnb_out = bnb_out_raw / 1e18
        pct_pool = (bnb_out / pool_bnb * 100) if pool_bnb > 0 else 0

        bnb_before = (wbnb_raw / 1e18) / (token_raw / (10 ** decimals)) if token_raw > 0 else 0
        bnb_after = ((wbnb_raw - bnb_out_raw) / 1e18) / ((token_raw + sell_raw) / (10 ** decimals)) if token_raw > 0 else 0
        slippage = ((bnb_before - bnb_after) / bnb_before * 100) if bnb_before > 0 else 0
        if slippage > 99.99: slippage = 99.99

        print(f"  {sym:<14} {whale_pct:>9.2f}% {whale_tokens:>16,.0f} {bnb_out:>9.4f} {pct_pool:>6.2f}% {slippage:>7.2f}%")

    # Save JSON
    with open(os.path.join(OUTPUT_DIR, "liquidity_extraction.json"), "w") as f:
        json.dump({"results": results}, f, indent=2)
    print(f"\n  Saved to {OUTPUT_DIR}/liquidity_extraction.json")
    return 0

if __name__ == "__main__":
    exit(main())
