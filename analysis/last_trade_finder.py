import json
import subprocess
import time

RPC = "https://bsc-dataseed1.binance.org"
BALANCEOF_SIG = "0x70a08231"

def rpc_call(method, params, rpc=RPC):
    payload = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1})
    result = subprocess.run(
        ["curl", "-s", "--max-time", "10", rpc, "-H", "Content-Type: application/json", "-d", payload],
        capture_output=True, text=True
    )
    try:
        return json.loads(result.stdout)
    except:
        return None

def get_block_number():
    d = rpc_call("eth_blockNumber", [])
    return int(d["result"], 16) if d and "result" in d else 0

def get_balance(wallet, token, block_num):
    data = BALANCEOF_SIG + "000000000000000000000000" + wallet[2:].lower()
    block_hex = hex(block_num)
    d = rpc_call("eth_call", [{"to": token, "data": data}, block_hex])
    if d and "result" in d:
        return int(d["result"], 16)
    return None

def get_block_txns(block_num):
    block_hex = hex(block_num)
    d = rpc_call("eth_getBlockByNumber", [block_hex, True])
    if d and "result" in d and d["result"]:
        return d["result"].get("transactions", [])
    return None

def find_last_trade_block(wallet, token, lo, hi, cur_balance):
    """Binary search to find the most recent block where balance != cur_balance"""
    if lo >= hi:
        # Check this block and the one after
        bal_lo = get_balance(wallet, token, lo)
        if bal_lo == cur_balance:
            return lo  # balance matches current, no change since lo
        else:
            return lo + 1

    mid = (lo + hi) // 2
    bal_mid = get_balance(wallet, token, mid)

    if bal_mid is None:
        time.sleep(0.5)
        return find_last_trade_block(wallet, token, lo, hi, cur_balance)

    if bal_mid == cur_balance:
        # Balance matches current → last trade happened after this block
        return find_last_trade_block(wallet, token, mid + 1, hi, cur_balance)
    else:
        # Balance different → last trade happened at or before this block
        return find_last_trade_block(wallet, token, lo, mid - 1, cur_balance)

def decode_trade(txns, wallet):
    """Determine if the trade was a Buy or Sell from transaction inputs"""
    wallet_lower = wallet.lower()
    for tx in txns:
        tx_from = tx.get("from", "").lower()
        tx_to = tx.get("to", "").lower()
        tx_input = tx.get("input", "0x")

        # Skip BNB transfers (empty input) - these are internal
        # Look for swap contract interactions
        if len(tx_input) > 2 and len(tx_input) >= 10:
            method_id = tx_input[:10]
            # Common PancakeSwap Router methods:
            # swapExactTokensForTokens, swapExactTokensForBNB, etc.
            if method_id in ["0x38ed1739", "0x18cbafe5", "0x7ff36ab5", "0x4a25d94a",
                             "0x5c11d795", "0x6d5dc62b", "0x2e1a7d4d", "0x791ac947",
                             "0x414bf389", "0xfb3bdb41", "0xc7f1644f", "0x8803dbee",
                             "0x5d175ed5", "0x869584cd"]:
                # Wallet is the sender → Sell
                if tx_from == wallet_lower:
                    return "SELL"
                # Wallet is the recipient of BNB → Buy (but to is usually router, not wallet)
                # Actually, for buys, the wallet receives tokens in the Transfer event
                # The tx 'from' would be the user if they called the router
                return "SWAP"

    # No matching swap method - check if wallet received or sent BNB
    for tx in txns:
        tx_from = tx.get("from", "").lower()
        tx_to = tx.get("to", "").lower()
        tx_value = int(tx.get("value", "0x0"), 16)

        if tx_to == wallet_lower and tx_value > 0:
            return "BUY (BNB received)"
        if tx_from == wallet_lower and tx_value > 0:
            return "SELL (BNB sent)"

    return "UNKNOWN"

top5 = {
    "ASS": {
        "token": "0x7c63f96feafacd84e75a594c00fac3693386fbf0",
        "pair": "0x2407a09d25f8b72c8838a56b4100ce600fbfa4ed",
        "holders": [
            "0xc516af40872de9f265ac39a8a87ce404852a427f",
            "0x888c87c4e3913d2141dcd370cc64df9319b0e0e5",
            "0x2e0cc339d4553f13794dd524afb2786548e8418c",
            "0xde9fe35d11ec5697e63895e41bb6af17bf6f2a9b",
            "0x1919da34402ee3722b8d23ea2e6c313c2db1d185",
        ]
    },
    "BONFIRE": {
        "token": "0x5e90253fbae4dab78aa351f4e6fed08a64ab5590",
        "pair": "0xd3f478f0d5e98b01f757bc6cb54db4c00b9838f2",
        "holders": [
            "0xeff2fc4e3145f58f534d68a36bcd3085be6a4096",
            "0x977d32bdea4895453e19d59ca20dd89e73df843b",
            "0xa440d424f6a68f00211aeae996c945e0c539e1ae",
            "0xcd9e31cd7c0bb71cbd02b644a546ebfc2cf047af",
            "0x499875b33e55c36a80d544e7ba3ca96cb52b1361",
        ]
    },
    "SPE": {
        "token": "0xdbaaa36b347d56b77ce0e36f050fceebbf9fbc38",
        "pair": "0xd659c4d774b63c58ee8e86348f2188f53bba9d27",
        "holders": [
            "0x2eb6434b5d173ba3ed5e03c07854ec1dcfd9a61b",
            "0x2d045410f002a95efcee67759a92518fa3fce677",
            "0x6fff22e4a85231dbd04ac16a17ff33140075c135",
            "0xe7b94f1a8b21356d4751df0f9849dbf67d830261",
            "0x66eca453f4bca6010abe1f456789c21123b25cd1",
        ]
    },
    "HAPPY": {
        "token": "0xb0b924c4a31b7d4581a7f78f57cee1e65736be1d",
        "pair": "0xedf4cc0a7a7133fd0caf3568a197b0f04b938c0f",
        "holders": [
            "0x3b8b631f77d5e6947d796773411998911d4c8999",
            "0x22d6c51ffa4915ccd2c6d2583e6bb2c4be937390",
            "0x81e6cd83723243ea2976541c6a00c2065174110d",
            "0xddd226f556511ec3c7cc6e874283c2c0c534d0f8",
            "0xc132f2a6f70c5ba688d2cfb18e431f4672e2fcd4",
        ]
    },
    "MOONTOKEN": {
        "token": "0x81e4d494b85a24a58a6ba45c9b418b32a4e039de",
        "pair": "0xc87678ed091b52e03146d7e75a99222c9319f9e5",
        "holders": [
            "0x1b0d24d5f6534be391cf46dd95828b6097848918",
            "0xa36d4e73b8cf0d54367b7a33368cd005229c68c6",
            "0xcdd910e9f5aca1e2c37377ad003517b5af19404a",
            "0xe1526cf30633a46aba1a828e856f515d26b8c7f8",
            "0x545f4ab74b813dbb633a5b369f29d9dce62d9431",
        ]
    }
}

results = {}
current_block = get_block_number()
print(f"Current block: {current_block}")

for sym, data in top5.items():
    results[sym] = {"token": data["token"], "holders": []}
    for addr in data["holders"]:
        print(f"\n--- {sym}: {addr} ---")

        # Step 1: Get current balance
        cur_balance = get_balance(addr, data["token"], current_block)
        if cur_balance is None or cur_balance == 0:
            print(f"  Balance: 0 at current block")
            results[sym]["holders"].append({
                "address": addr,
                "last_trade_block": "N/A",
                "last_trade_direction": "N/A",
                "balance_current": 0,
                "days_ago": "N/A"
            })
            continue

        print(f"  Current balance: {cur_balance}")

        # Step 2: Check if balance was 0 at some point (recent upload)
        # Go back 50000 blocks (~2 days) in one shot
        lookback_block = current_block - 50000
        old_balance = get_balance(addr, data["token"], lookback_block)

        if old_balance == cur_balance:
            # Balance same all the way back → try further
            print(f"  Balance unchanged at block {lookback_block}, trying further back...")
            lookback_block = current_block - 500000
            old_balance = get_balance(addr, data["token"], lookback_block)

        if old_balance is not None and old_balance != cur_balance:
            lo = lookback_block
            hi = current_block
        else:
            # Balance was always 0, find when they first got tokens
            lo = 5000000  # ~April 2021
            hi = current_block

        # Binary search
        change_block = find_last_trade_block(addr, data["token"], lo, hi, cur_balance)
        print(f"  Last trade around block: {change_block}")

        # Get the transactions in that block
        txns = get_block_txns(change_block)
        direction = "UNKNOWN"
        if txns:
            direction = decode_trade(txns, addr)
            # Also get the tx hash
            for tx in txns:
                tx_from = tx.get("from", "").lower()
                tx_to = tx.get("to", "").lower()
                if tx_from == addr.lower() or tx_to == addr.lower():
                    print(f"  Tx: {tx.get('hash')} from={tx.get('from')[:10]}... to={tx.get('to')[:10]}...")
                    break
            else:
                # Wallet might have received tokens via internal transfer
                print(f"  Block {change_block} has {len(txns)} txns, none directly from wallet")

        # Get block timestamp
        block_data = rpc_call("eth_getBlockByNumber", [hex(change_block), False])
        timestamp = int(block_data["result"]["timestamp"], 16) if block_data and "result" in block_data and block_data["result"] else 0

        days_ago = (current_block - change_block) * 3 / 86400  # approximate days

        from datetime import datetime
        date_str = datetime.utcfromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M UTC") if timestamp else "unknown"

        print(f"  Timestamp: {date_str} (~{days_ago:.1f} days ago)")
        print(f"  Direction: {direction}")

        results[sym]["holders"].append({
            "address": addr,
            "last_trade_block": change_block,
            "last_trade_date": date_str,
            "last_trade_direction": direction,
            "balance_current": cur_balance,
            "days_ago_approx": round(days_ago, 1)
        })

        # Rate limiting
        time.sleep(0.3)

print("\n\n=== RESULTS ===")
print(json.dumps(results, indent=2))

with open("output/analysis/last_trade_results.json", "w") as f:
    json.dump(results, f, indent=2)
print("\nSaved to output/analysis/last_trade_results.json")
