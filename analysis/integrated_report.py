import json

import csv
pool_csv = open("output/all_qualified_pools.csv")
pools = {}
for row in csv.DictReader(pool_csv):
    sym = row["Token Symbol"]
    pools[sym] = {
        "symbol": sym,
        "name": row["Token Name"],
        "address": row["Token Address"],
        "pair": row["Pair Address"],
        "bnb_reserve": float(row["BNB Reserve"]),
    }

community = json.load(open("output/analysis/community_analysis.json"))
extraction_raw = json.load(open("output/analysis/liquidity_extraction.json"))
extraction = {r["token"]: r for r in extraction_raw.get("results", extraction_raw if isinstance(extraction_raw, list) else [])}

# DexScreener data from earlier collection
dexscreener_data = {
    "ASS": {"priceUsd": 7.302e-10, "liquidityUsd": 9903430.89, "volume24h": 82.04, "fdv": 7298954, "txns_24h": 14, "buys_24h": 0, "sells_24h": 14},
    "BONFIRE": {"priceUsd": 8.046e-09, "liquidityUsd": 6576248.49, "volume24h": 3.10, "fdv": 4650342, "txns_24h": 4, "buys_24h": 0, "sells_24h": 4},
    "MOONTOKEN": {"priceUsd": 4.416e-09, "liquidityUsd": 2835253.27, "volume24h": 18.32, "fdv": 1950707, "txns_24h": 4, "buys_24h": 0, "sells_24h": 4},
    "ZEP": {"priceUsd": 2.782e-09, "liquidityUsd": 2424450.38, "volume24h": 0.01, "fdv": 1693288, "txns_24h": 1, "buys_24h": 0, "sells_24h": 1},
    "HAPPY": {"priceUsd": 2.090e-09, "liquidityUsd": 1660833.97, "volume24h": 0.15, "fdv": 1264099, "txns_24h": 1, "buys_24h": 0, "sells_24h": 1},
    "MOONSTAR": {"priceUsd": 1.095e-09, "liquidityUsd": 1407640.84, "volume24h": 2.56, "fdv": 1075459, "txns_24h": 3, "buys_24h": 0, "sells_24h": 3},
    "SPE": {"priceUsd": 1.504e-09, "liquidityUsd": 1299990.09, "volume24h": 0.19, "fdv": 891810, "txns_24h": 1, "buys_24h": 0, "sells_24h": 1},
    "Dogefather": {"priceUsd": None, "liquidityUsd": None, "volume24h": None, "fdv": None, "txns_24h": 0, "buys_24h": 0, "sells_24h": 0},
    "ECP": {"priceUsd": 1.453e-09, "liquidityUsd": 1199711.61, "volume24h": 1.27, "fdv": 941669, "txns_24h": 3, "buys_24h": 0, "sells_24h": 3},
    "AQUAGOAT": {"priceUsd": 1.208e-11, "liquidityUsd": 887057.77, "volume24h": 1.58, "fdv": 619654, "txns_24h": 1, "buys_24h": 0, "sells_24h": 1},
    "FECLIPSE": {"priceUsd": 1.116e-09, "liquidityUsd": 750517.45, "volume24h": 160.67, "fdv": 514588, "txns_24h": 4, "buys_24h": 0, "sells_24h": 4},
    "SAFEICARUS": {"priceUsd": None, "liquidityUsd": None, "volume24h": None, "fdv": None, "txns_24h": 0, "buys_24h": 0, "sells_24h": 0},
    "SAFEMOONCASH": {"priceUsd": 5.869e-12, "liquidityUsd": 613083.70, "volume24h": 31.21, "fdv": 586900, "txns_24h": 12, "buys_24h": 0, "sells_24h": 12},
    "SAFERUNE": {"priceUsd": None, "liquidityUsd": None, "volume24h": None, "fdv": None, "txns_24h": 0, "buys_24h": 0, "sells_24h": 0},
}

print("=" * 130)
print(f"{'TOKEN':<14} {'PRICE':<16} {'LIQUIDITY':<14} {'VOL/24H':<12} {'FDV':<14} {'BNB POOL':<10} {'HUMAN%':<9} {'GINI':<8} {'TOP1%H':<8} {'2%SELL':<10} {'WHALE':<10} {'24hTXNS':<8}")
print("=" * 130)

for sym, p in sorted(pools.items(), key=lambda x: x[1]["bnb_reserve"], reverse=True):
    c = community.get(sym, {})
    e = extraction.get(sym, {})
    d = dexscreener_data.get(sym, {})
    price = d.get("priceUsd")
    liq = d.get("liquidityUsd")
    vol = d.get("volume24h")
    fdv = d.get("fdv")
    txns = d.get("txns_24h", 0)
    buys = d.get("buys_24h", 0)
    sells = d.get("sells_24h", 0)

    price_s = f"${price:.4e}" if price else "---"
    liq_s = f"${liq:>.0f}" if liq else "---"
    vol_s = f"${vol:.2f}" if vol else "---"
    fdv_s = f"${fdv:>.0f}" if fdv else "---"

    human_pct = c.get("human_supply_pct", 0)
    gini = c.get("gini_coefficient", 0)
    top1h = c.get("top1_pct_of_human", 0)
    sell2 = e.get("bnb_extracted", 0)
    whale = e.get("whale_dump_bnb", 0)

    txns_s = f"{txns}({sells}b)" if txns else "0"

    print(f"{sym:<14} {price_s:<16} {liq_s:<14} {vol_s:<12} {fdv_s:<14} {p['bnb_reserve']:<10.1f} {human_pct:<9.2f} {gini:<8.4f} {top1h:<8.1f} {sell2:<10.2f} {whale:<10.2f} {txns_s:<8}")

print("=" * 130)
print()

# Summary section
total_bnb = sum(p["bnb_reserve"] for p in pools.values())
total_liq = sum(d.get("liquidityUsd") or 0 for d in dexscreener_data.values())
total_vol = sum(d.get("volume24h") or 0 for d in dexscreener_data.values())
total_2sell = sum(extraction.get(sym, {}).get("bnb_extracted", 0) for sym in pools)
total_whale = sum(extraction.get(sym, {}).get("whale_dump_bnb", 0) for sym in pools)

print(f"Total BNB in pools: {total_bnb:.1f} BNB (${total_bnb * 557:.2f} @ $557)")
print(f"Total DexScreener reported liquidity: ${total_liq:,.0f}")
print(f"Total 24h volume across all: ${total_vol:.2f}")
print()
print(f"Total extractable (2% sell): {total_2sell:.2f} BNB (${total_2sell * 557:.2f})")
print(f"Total extractable (whale dump): {total_whale:.2f} BNB (${total_whale * 557:.2f})")
print()

# CEX presence
cex_summary = {}
for sym, c in community.items():
    cex_pct = c.get("supply_held_by_cex_pct", 0)
    if cex_pct > 0:
        cex_summary[sym] = cex_pct
if cex_summary:
    print("CEX PRESENCE:")
    for sym, pct in sorted(cex_summary.items(), key=lambda x: -x[1]):
        print(f"  {sym}: {pct:.2f}% of supply on centralized exchanges")

print()

# V1 pair age estimate from creation timestamp block range (2021 Q2-Q3 for these tokens)
print("V1 POOL STATUS:")
print("  All 14 pools from PancakeSwap V1 (launched ~April 2021)")
print("  Ownership: ALL RENOUNCED (0x000...000)")
print("  LP tokens burned: 93-99%+ for 10/14 pools")
print("  Recent activity (0-6 days): remaining sell pressure/arb")
print()

# Highest value opportunities
print("TOP EXTRACTION OPPORTUNITIES:")
for sym in sorted(pools.keys(), key=lambda s: extraction.get(s, {}).get("bnb_extracted", 0), reverse=True):
    e = extraction.get(sym, {})
    sell2 = e.get("bnb_extracted", 0)
    whale = e.get("whale_dump_bnb", 0)
    if sell2 > 1:
        c = community.get(sym, {})
        print(f"  {sym:<14} 2% sell: {sell2:>6.2f} BNB  |  whale: {whale:>6.2f} BNB  |  {c.get('human_count_in_top50',0):>2} human wallets  |  Gini: {c.get('gini_coefficient',0):.4f}")
