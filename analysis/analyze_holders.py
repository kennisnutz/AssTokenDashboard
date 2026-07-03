#!/usr/bin/env python3
"""Analyze top-50 holder CSVs for all 14 pools."""
import csv
import json
import os
import re
from collections import Counter, defaultdict

HOLDERS_DIR = "holders"
OUTPUT_DIR = "output/analysis"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Map filename prefixes to correct token symbols
FILE_TO_SYMBOL = {
    "ass": "ASS",
    "bornfire": "BONFIRE",
    "aquagoat": "AQUAGOAT",
    "spe": "SPE",
    "zep": "ZEP",
    "happy": "HAPPY",
    "moon": "MOONTOKEN",
    "dogefather": "Dogefather",
    "moonstar": "MOONSTAR",
    "ecp": "ECP",
    "feclipse": "FECLIPSE",
    "safeIcarus": "SAFEICARUS",
    "safemooncash": "SAFEMOONCASH",
    "safeRune": "SAFERUNE",
}

CEX_LABELS = {"MEXC", "Gate", "Bitrue", "BitMart", "Binance", "KuCoin", "Huobi", "OKX", "Crypto.com"}

KNOWN_CEX_WALLETS = {}  # will be populated from nametags


def parse_holder_csv(filepath: str) -> list[dict]:
    rows = []
    with open(filepath, encoding="utf-8-sig") as f:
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
            rows.append({
                "rank": int(row.get("Rank", 0)),
                "address": addr,
                "nametag": nametag,
                "quantity": qty,
                "percentage": pct,
                "value": row.get("Value", "").strip(),
            })
    return rows


def is_cex_wallet(nametag: str) -> bool:
    return any(label.lower() in nametag.lower() for label in CEX_LABELS)


def main():
    all_data = {}

    # Parse all files
    files = [f for f in os.listdir(HOLDERS_DIR) if f.endswith(".csv")]
    for fname in sorted(files):
        stem = os.path.splitext(fname)[0].strip()
        symbol = FILE_TO_SYMBOL.get(stem, stem.upper())
        rows = parse_holder_csv(os.path.join(HOLDERS_DIR, fname))
        all_data[symbol] = rows
        print(f"  {symbol:15s} ({len(rows)} holders)")

    # ── 1. Per-token concentration ──
    concentration = {}
    for sym, rows in all_data.items():
        top1 = rows[0]["percentage"] if rows else 0
        top5 = sum(r["percentage"] for r in rows[:5])
        top10 = sum(r["percentage"] for r in rows[:10])
        top25 = sum(r["percentage"] for r in rows[:25])
        top50 = sum(r["percentage"] for r in rows[:50])
        cex_held = sum(r["percentage"] for r in rows if is_cex_wallet(r["nametag"]))
        pair_pct = sum(r["percentage"] for r in rows if "pancake" in r["nametag"].lower() or "pair" in r["nametag"].lower())
        dead_pct = sum(r["percentage"] for r in rows if "dead" in r["address"] or "dead" in r["nametag"].lower())
        concentration[sym] = {
            "top1_pct": top1,
            "top5_pct": top5,
            "top10_pct": top10,
            "top25_pct": top25,
            "top50_pct": top50,
            "cex_held_pct": round(cex_held, 2),
            "pair_held_pct": round(pair_pct, 2),
            "dead_held_pct": round(dead_pct, 2),
            "non_dead_non_pair_top10_pct": round(top10 - pair_pct - dead_pct, 2),
        }

    # ── 2. Cross-token wallet analysis ──
    wallet_tokens = defaultdict(list)
    for sym, rows in all_data.items():
        for r in rows:
            wallet_tokens[r["address"]].append((sym, r["percentage"], r["nametag"]))

    multi_token = {addr: tokens for addr, tokens in wallet_tokens.items() if len(tokens) >= 2}
    multi_token_sorted = sorted(multi_token.items(), key=lambda x: -sum(t[1] for t in x[1]))

    # ── 3. CEX wallet catalog ──
    cex_wallets = {}
    for sym, rows in all_data.items():
        for r in rows:
            if is_cex_wallet(r["nametag"]):
                cex_wallets[r["address"]] = r["nametag"]

    # ── 4. Token with their top holders ──
    # Write detailed per-token report
    for sym, rows in all_data.items():
        path = os.path.join(OUTPUT_DIR, f"holders_{sym}.json")
        with open(path, "w") as f:
            json.dump({"token": sym, "holders": rows, "concentration": concentration[sym]}, f, indent=2)

    # ── Print report ──
    print("\n" + "=" * 120)
    print("  TOP-50 HOLDER ANALYSIS REPORT")
    print("=" * 120)

    print(f"\n{'─' * 120}")
    print(f"  {'Token':<15} {'Top1':>7} {'Top5':>7} {'Top10':>7} {'Top25':>7} {'CEX':>7} {'Pair':>7} {'Non-Pair':>8}")
    print(f"  {'─' * 15} {'─' * 7} {'─' * 7} {'─' * 7} {'─' * 7} {'─' * 7} {'─' * 7} {'─' * 8}")
    for sym in sorted(all_data.keys(), key=lambda s: -concentration[s]["top1_pct"]):
        c = concentration[sym]
        print(f"  {sym:<15} {c['top1_pct']:>6.1f}% {c['top5_pct']:>6.1f}% {c['top10_pct']:>6.1f}% {c['top25_pct']:>6.1f}% {c['cex_held_pct']:>5.1f}% {c['pair_held_pct']:>5.1f}% {c['non_dead_non_pair_top10_pct']:>6.1f}%")

    # ── Cross-token wallets ──
    print(f"\n\n{'─' * 120}")
    print(f"  WALLETS HOLDING MULTIPLE TOKENS (top by combined %)")
    print(f"{'─' * 120}")
    if multi_token_sorted:
        print(f"  {'Address':<44} {'#Tokens':>7} {'Combined %':>10} {'Tokens (sym:%)'}")
        print(f"  {'─' * 44} {'─' * 7} {'─' * 10} {'─' * 50}")
        for addr, tokens in multi_token_sorted[:30]:
            total_pct = sum(t[1] for t in tokens)
            details = ", ".join(f"{sym}:{p:.2f}%" for sym, p, _ in tokens)
            print(f"  {addr:<44} {len(tokens):>7} {total_pct:>9.2f}%  {details}")
    else:
        print("  None found")

    # ── CEX wallets ──
    print(f"\n\n{'─' * 120}")
    print(f"  CEX WALLETS IDENTIFIED")
    print(f"{'─' * 120}")
    if cex_wallets:
        print(f"  {'Address':<44} {'Label':<25} {'Tokens Present In'}")
        print(f"  {'─' * 44} {'─' * 25} {'─' * 30}")
        by_cex = defaultdict(list)
        for addr, label in cex_wallets.items():
            tokens = [sym for sym, rows in all_data.items() if any(r["address"] == addr for r in rows)]
            by_cex[label].extend(tokens)
        for label, tokens in sorted(by_cex.items()):
            print(f"  {label:<70} {', '.join(sorted(set(tokens)))}")
    else:
        print("  None found")

    # ── Highest non-pair, non-dead holders (likely whales) ──
    print(f"\n\n{'─' * 120}")
    print(f"  TOP NON-PAIR, NON-DEAD HOLDERS ACROSS ALL TOKENS")
    print(f"{'─' * 120}")
    all_whales = []
    for sym, rows in all_data.items():
        for r in rows:
            addr = r["address"]
            is_pair = "pancake" in r["nametag"].lower() or "pair" in r["nametag"].lower()
            is_dead = "dead" in addr or "dead" in r["nametag"].lower()
            is_cex = is_cex_wallet(r["nametag"])
            if not is_pair and not is_dead and not is_cex:
                all_whales.append((sym, addr, r["percentage"], r["nametag"]))
    all_whales.sort(key=lambda x: -x[2])
    for sym, addr, pct, tag in all_whales[:20]:
        tag_str = f" ({tag})" if tag else ""
        print(f"  {addr:<44} {sym:<15} {pct:>6.2f}%{tag_str}")

    # Save consolidated report
    report = {
        "concentration": concentration,
        "multi_token_wallets": {addr: [(s, p) for s, p, _ in tokens] for addr, tokens in multi_token_sorted},
        "cex_wallets": {addr: label for addr, label in cex_wallets.items()},
        "sorted_by_top1": sorted(all_data.keys(), key=lambda s: -concentration[s]["top1_pct"]),
    }
    with open(os.path.join(OUTPUT_DIR, "holder_analysis.json"), "w") as f:
        json.dump(report, f, indent=2)

    print(f"\n\nSaved detailed per-token holders to {OUTPUT_DIR}/holders_*.json")
    print(f"Saved consolidated report to {OUTPUT_DIR}/holder_analysis.json")
    return 0


if __name__ == "__main__":
    exit(main())
