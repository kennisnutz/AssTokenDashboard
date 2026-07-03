#!/usr/bin/env python3
"""Analyze the REAL human community behind each token.

Filters out:
  - Pair contract (PancakeSwap LP)
  - Dead/burn addresses (0x000...dEaD, 0x000...000, 0x000...001)
  - CEX wallets (MEXC, Gate, Bitrue, BitMart, etc.)
Then calculates what's left: real human holdings, value, distribution.
"""
import csv
import json
import os
import statistics
from collections import defaultdict

HOLDERS_DIR = "holders"
OUTPUT_DIR = "output/analysis"
BNB_PRICE_USD = 557  # approximate

FILE_TO_SYMBOL = {
    "ass": "ASS", "bornfire": "BONFIRE", "aquagoat": "AQUAGOAT",
    "spe": "SPE", "zep": "ZEP", "happy": "HAPPY", "moon": "MOONTOKEN",
    "dogefather": "Dogefather", "moonstar": "MOONSTAR", "ecp": "ECP",
    "feclipse": "FECLIPSE", "safeIcarus": "SAFEICARUS",
    "safemooncash": "SAFEMOONCASH", "safeRune": "SAFERUNE",
}

CEX_KEYWORDS = {"mexc", "gate", "bitrue", "bitmart", "binance", "kucoin",
                "huobi", "okx", "crypto.com", "coinbase", "lbank", "cointiger",
                "hot wallet", "cex"}

NON_HUMAN_ADDRESSES = {
    "0x0000000000000000000000000000000000000000",
    "0x000000000000000000000000000000000000dead",
    "0x0000000000000000000000000000000000000001",
    "0x0000000000000000000000000000000000000002",
    "0x0000000000000000000000000000000000000003",
    "0x0000000000000000000000000000000000000004",
    "0x0000000000000000000000000000000000000005",
    "0x0000000000000000000000000000000000000006",
    "0x0000000000000000000000000000000000000007",
    "0x0000000000000000000000000000000000000008",
    "0x0000000000000000000000000000000000000009",
}


def is_non_human(addr: str, nametag: str) -> bool:
    addr_lower = addr.lower()
    if addr_lower in NON_HUMAN_ADDRESSES:
        return True
    nametag_lower = nametag.lower()
    if any(kw in nametag_lower for kw in CEX_KEYWORDS):
        return True
    if "pancake" in nametag_lower or "pair" in nametag_lower:
        return True
    if "null" in nametag_lower:
        return True
    return False


def parse_holders(filepath: str) -> list[dict]:
    rows = []
    with open(filepath, encoding="utf-8-sig", errors="replace") as f:
        for row in csv.DictReader(f):
            addr = row.get("Address", "").strip().lower()
            pct_str = row.get("Percentage", "0%").replace("%", "").strip()
            try:
                pct = float(pct_str)
            except ValueError:
                pct = 0.0
            qty_str = row.get("Quantity", "0").replace(",", "").replace('"', "")
            try:
                qty = float(qty_str)
            except ValueError:
                qty = 0.0
            nametag = row.get("Address_Nametag", "").strip()
            rows.append({"address": addr, "nametag": nametag, "quantity": qty, "percentage": pct})
    return rows


def gini(values: list[float]) -> float:
    """Calculate Gini coefficient (0 = perfect equality, 1 = perfect inequality)."""
    if not values or sum(values) == 0:
        return 0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    cumsum = 0
    for i, v in enumerate(sorted_vals, 1):
        cumsum += i * v
    return (2 * cumsum) / (n * sum(sorted_vals)) - (n + 1) / n


def main():
    # Load pool analysis for BNB prices
    with open(os.path.join(OUTPUT_DIR, "all_pools_analysis.json")) as f:
        pool_data = json.load(f)

    pool_by_sym = {}
    for p in pool_data:
        sym = p["token_symbol"]
        pool_by_sym[sym] = p

    files = sorted(f for f in os.listdir(HOLDERS_DIR) if f.endswith(".csv"))
    all_results = {}

    print("=" * 130)
    print("  COMMUNITY ANALYSIS — REAL HUMAN HOLDINGS (Top 50)")
    print("  (excluding pair contracts, burn addresses, CEX wallets)")
    print("=" * 130)

    for fname in files:
        stem = os.path.splitext(fname)[0].strip()
        sym = FILE_TO_SYMBOL.get(stem, stem.upper())
        rows = parse_holders(os.path.join(HOLDERS_DIR, fname))
        pool = pool_by_sym.get(sym, {})

        # Token price — the stored "token_price_bnb" is actually tokens_per_bnb
        tokens_per_bnb = pool.get("token_price_bnb", 0)
        try:
            tokens_per_bnb = float(tokens_per_bnb)
        except:
            tokens_per_bnb = 0
        bnb_per_token = 1.0 / tokens_per_bnb if tokens_per_bnb > 0 else 0
        usd_per_token = bnb_per_token * BNB_PRICE_USD

        # Filter
        human = []
        for r in rows:
            if not is_non_human(r["address"], r["nametag"]):
                human.append(r)

        # Compute values
        for r in human:
            r["value_bnb"] = r["quantity"] * bnb_per_token
            r["value_usd"] = r["quantity"] * usd_per_token

        total_qty = sum(r["quantity"] for r in human)
        total_pct = sum(r["percentage"] for r in human)
        total_bnb = sum(r["value_bnb"] for r in human)
        total_usd = sum(r["value_usd"] for r in human)

        values_bnb = [r["value_bnb"] for r in human if r["value_bnb"] > 0]
        values_usd = [r["value_usd"] for r in human if r["value_usd"] > 0]
        pcts = [r["percentage"] for r in human]

        n_human = len(human)
        avg_bnb = statistics.mean(values_bnb) if values_bnb else 0
        avg_usd = statistics.mean(values_usd) if values_usd else 0
        median_bnb = statistics.median(values_bnb) if values_bnb else 0
        median_usd = statistics.median(values_usd) if values_usd else 0
        gini_coeff = gini(pcts) if pcts else 0

        # Top holder concentration within human subset
        top1_pct_of_human = (human[0]["percentage"] / total_pct * 100) if total_pct and human else 0
        top5_pct_of_human = (sum(r["percentage"] for r in human[:5]) / total_pct * 100) if total_pct and human else 0

        # Pool value
        pool_bnb = pool.get("bnb_reserve", 0)
        pool_usd = pool.get("bnb_value_usd", 0)

        # Supply held by the pair (liquidity) — this is the REAL value
        pair_pct = sum(r["percentage"] for r in rows if "pancake" in r["nametag"].lower() or "pair" in r["nametag"].lower())
        dead_pct = sum(r["percentage"] for r in rows if r["address"] in NON_HUMAN_ADDRESSES or "dead" in r["nametag"].lower())
        cex_pct = sum(r["percentage"] for r in rows if is_non_human(r["address"], r["nametag"]) and r not in [x for x in rows if "pancake" in x["nametag"].lower() or x["address"] in NON_HUMAN_ADDRESSES])

        results = {
            "token": sym,
            "top50_raw_count": len(rows),
            "human_count_in_top50": n_human,
            "excluded_count": len(rows) - n_human,
            "human_total_tokens": total_qty,
            "human_combined_pct": round(total_pct, 2),
            "human_total_value_bnb": round(total_bnb, 6),
            "human_total_value_usd": round(total_usd, 6),
            "human_avg_bnb_per_wallet": round(avg_bnb, 8),
            "human_avg_usd_per_wallet": round(avg_usd, 8),
            "human_median_bnb": round(median_bnb, 8),
            "human_median_usd": round(median_usd, 8),
            "gini_coefficient": round(gini_coeff, 4),
            "top1_pct_of_human": round(top1_pct_of_human, 1),
            "top5_pct_of_human": round(top5_pct_of_human, 1),
            "pool_bnb": pool_bnb,
            "pool_usd": pool_usd,
            "supply_held_by_pair_pct": round(pair_pct, 2),
            "supply_held_by_burn_pct": round(dead_pct, 2),
            "supply_held_by_cex_pct": round(cex_pct, 2),
            "human_supply_pct": round(total_pct, 2),
            "bnb_per_token": bnb_per_token,
            "usd_per_token": usd_per_token,
        }
        all_results[sym] = results

    # Print report — supply distribution
    print(f"\n  SUPPLY DISTRIBUTION (who holds the tokens)")
    header = f"  {'Token':<14} {'Pair':>7} {'Burn':>7} {'CEX':>7} {'Human':>7} {'Top1H':>6} {'Gini':>6} {'#H':>4}"
    sep = f"  {'─' * 14} {'─' * 7} {'─' * 7} {'─' * 7} {'─' * 7} {'─' * 6} {'─' * 6} {'─' * 4}"
    print(f"\n{header}")
    print(sep)
    for sym in sorted(all_results.keys(), key=lambda s: -all_results[s]["human_supply_pct"]):
        r = all_results[sym]
        print(f"  {sym:<14} {r['supply_held_by_pair_pct']:>5.1f}% {r['supply_held_by_burn_pct']:>5.1f}% {r['supply_held_by_cex_pct']:>5.1f}% {r['human_supply_pct']:>5.1f}% {r['top1_pct_of_human']:>4.0f}% {r['gini_coefficient']:>5.3f} {r['human_count_in_top50']:>4}")

    print(f"\n  REAL MONEY IN THE POOL (BNB at ~$557)")
    header2 = f"  {'Token':<14} {'Pool BNB':>10} {'Pool $':>10} {'Pair Holds':>10} {'% of Pool':>10}"
    sep2 = f"  {'─' * 14} {'─' * 10} {'─' * 10} {'─' * 10} {'─' * 10}"
    print(f"\n{header2}")
    print(sep2)
    for sym in sorted(all_results.keys(), key=lambda s: -all_results[s]["pool_bnb"]):
        r = all_results[sym]
        pair_hold_pct = r['supply_held_by_pair_pct']
        print(f"  {sym:<14} {r['pool_bnb']:>9,.1f} ${r['pool_usd']:>8,.0f} {pair_hold_pct:>8.1f}% {pair_hold_pct:>8.1f}%")

    # Detailed breakdown for each token
    print(f"\n\n{'=' * 130}")
    print("  DETAILED PER-TOKEN COMMUNITY BREAKDOWN")
    print(f"{'=' * 130}")

    for sym in sorted(all_results.keys(), key=lambda s: -all_results[s]["pool_bnb"]):
        r = all_results[sym]
        fname_match = [f for f in files if
                       sym.lower() in f.lower().replace(' ','') or
                       FILE_TO_SYMBOL.get(os.path.splitext(f)[0].strip(),'').upper()==sym.upper()]
        if not fname_match:
            continue
        rows = parse_holders(os.path.join(HOLDERS_DIR, fname_match[0]))
        pool = pool_by_sym.get(sym, {})

        human = []
        excluded = []
        for h in rows:
            if is_non_human(h["address"], h["nametag"]):
                excluded.append(h)
            else:
                human.append(h)

        print(f"\n{'─' * 130}")
        print(f"  {sym}  |  Pool: {pool.get('bnb_reserve',0):,.1f} BNB (${pool.get('bnb_value_usd',0):,.0f})"
              f"  |  1 token = ${r['usd_per_token']:.2e}")
        print(f"  {'─' * 55}")

        print(f"  SUPPLY BREAKDOWN (top 50):")
        print(f"    Pair (LP):     {r['supply_held_by_pair_pct']:>5.1f}%  — locked in PancakeSwap liquidity")
        print(f"    Burned:        {r['supply_held_by_burn_pct']:>5.1f}%  — sent to dead/burn address")
        print(f"    CEX:           {r['supply_held_by_cex_pct']:>5.1f}%  — held on exchanges")
        print(f"    Human wallets: {r['human_supply_pct']:>5.1f}%  — {r['human_count_in_top50']} wallets")
        print(f"    ─────────────────────")
        print(f"    Total tracked: {r['human_supply_pct']+r['supply_held_by_pair_pct']+r['supply_held_by_burn_pct']+r['supply_held_by_cex_pct']:>5.1f}%")

        print(f"\n  CONCENTRATION METRICS:")
        print(f"    Gini coefficient:  {r['gini_coefficient']:.4f}  (0=perfect equality, 1=all in one wallet)")
        if human:
            print(f"    Top 1 human holds  {r['top1_pct_of_human']:.0f}% of all human-held supply")
            print(f"    Top 5 humans hold {r['top5_pct_of_human']:.0f}% of all human-held supply")

        print(f"\n  EXCLUDED ({len(excluded)} non-human wallets):")
        for e in sorted(excluded, key=lambda x: -x["percentage"]):
            tag = f" ({e['nametag']})" if e['nametag'] else ""
            print(f"    {e['address']:<44} {e['percentage']:>6.2f}%{tag}")

        if human:
            print(f"\n  TOP 10 HUMAN WALLETS (tokens are worth ${r['usd_per_token']:.2e} each):")
            print(f"    {'Address':<44} {'% of Supply':>12} {'Quantity':>22}")
            print(f"    {'─' * 44} {'─' * 12} {'─' * 22}")
            for h in human[:10]:
                qty = f"{h['quantity']:,.0f}"
                print(f"    {h['address']:<44} {h['percentage']:>10.2f}% {qty:>22}")
        print()

    # Summary stats
    print(f"\n\n{'=' * 130}")
    print("  KEY INSIGHTS")
    print(f"{'=' * 130}")
    total_pool_usd = sum(r["pool_usd"] for r in all_results.values())
    avg_human_pct = statistics.mean(r["human_supply_pct"] for r in all_results.values())
    avg_gini = statistics.mean(r["gini_coefficient"] for r in all_results.values())
    total_human_wallets = sum(r["human_count_in_top50"] for r in all_results.values())
    print(f"  Total BNB locked across all 14 pools:  {sum(r['pool_bnb'] for r in all_results.values()):,.1f} BNB")
    print(f"  Total pool value (USD):                ${total_pool_usd:,.0f}")
    print(f"  Average human supply % (top 50):       {avg_human_pct:.1f}%")
    print(f"  Average Gini coefficient:              {avg_gini:.4f}")
    print(f"  Total unique human wallet slots:       {total_human_wallets} (across all top-50 lists)")
    most_equal = min(all_results.values(), key=lambda r: r["gini_coefficient"])
    most_unequal = max(all_results.values(), key=lambda r: r["gini_coefficient"])
    print(f"  Most equal distribution:               {most_equal['token']} (Gini={most_equal['gini_coefficient']:.4f})")
    print(f"  Most unequal distribution:             {most_unequal['token']} (Gini={most_unequal['gini_coefficient']:.4f})")
    most_concentrated = max(all_results.values(), key=lambda r: r["supply_held_by_pair_pct"] + r["supply_held_by_burn_pct"])
    print(f"  Most supply concentrated in LP+Burn:   {most_concentrated['token']} ({most_concentrated['supply_held_by_pair_pct']+most_concentrated['supply_held_by_burn_pct']:.1f}%)")
    most_human = max(all_results.values(), key=lambda r: r["human_supply_pct"])
    print(f"  Most supply in human hands:            {most_human['token']} ({most_human['human_supply_pct']:.1f}%)")

    # Save
    with open(os.path.join(OUTPUT_DIR, "community_analysis.json"), "w") as f:
        json.dump(all_results, f, indent=2)
    print(f"\n  Saved to {OUTPUT_DIR}/community_analysis.json")
    return 0


if __name__ == "__main__":
    exit(main())
