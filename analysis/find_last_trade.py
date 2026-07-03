import json, subprocess, time
from datetime import datetime

RPC_LOG = "https://1rpc.io/bnb"
RPC_NODE = "https://bsc-dataseed1.binance.org"
TRANSFER_SIG = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

top5 = {
    "ASS": {"token": "0x7c63f96feafacd84e75a594c00fac3693386fbf0",
        "holders": ["0xc516af40872de9f265ac39a8a87ce404852a427f","0x888c87c4e3913d2141dcd370cc64df9319b0e0e5","0x2e0cc339d4553f13794dd524afb2786548e8418c","0xde9fe35d11ec5697e63895e41bb6af17bf6f2a9b","0x1919da34402ee3722b8d23ea2e6c313c2db1d185"]},
    "BONFIRE": {"token": "0x5e90253fbae4dab78aa351f4e6fed08a64ab5590",
        "holders": ["0xeff2fc4e3145f58f534d68a36bcd3085be6a4096","0x977d32bdea4895453e19d59ca20dd89e73df843b","0xa440d424f6a68f00211aeae996c945e0c539e1ae","0xcd9e31cd7c0bb71cbd02b644a546ebfc2cf047af","0x499875b33e55c36a80d544e7ba3ca96cb52b1361"]},
    "SPE": {"token": "0xdbaaa36b347d56b77ce0e36f050fceebbf9fbc38",
        "holders": ["0x2eb6434b5d173ba3ed5e03c07854ec1dcfd9a61b","0x2d045410f002a95efcee67759a92518fa3fce677","0x6fff22e4a85231dbd04ac16a17ff33140075c135","0xe7b94f1a8b21356d4751df0f9849dbf67d830261","0x66eca453f4bca6010abe1f456789c21123b25cd1"]},
    "HAPPY": {"token": "0xb0b924c4a31b7d4581a7f78f57cee1e65736be1d",
        "holders": ["0x3b8b631f77d5e6947d796773411998911d4c8999","0x22d6c51ffa4915ccd2c6d2583e6bb2c4be937390","0x81e6cd83723243ea2976541c6a00c2065174110d","0xddd226f556511ec3c7cc6e874283c2c0c534d0f8","0xc132f2a6f70c5ba688d2cfb18e431f4672e2fcd4"]},
    "MOONTOKEN": {"token": "0x81e4d494b85a24a58a6ba45c9b418b32a4e039de",
        "holders": ["0x1b0d24d5f6534be391cf46dd95828b6097848918","0xa36d4e73b8cf0d54367b7a33368cd005229c68c6","0xcdd910e9f5aca1e2c37377ad003517b5af19404a","0xe1526cf30633a46aba1a828e856f515d26b8c7f8","0x545f4ab74b813dbb633a5b369f29d9dce62d9431"]}
}

def rpc(method, params, rpc=RPC_NODE, timeout=5):
    try:
        result = subprocess.run(["curl", "-s", "--max-time", str(timeout), rpc, "-H", "Content-Type: application/json",
                                "-d", json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1})],
                               capture_output=True, text=True, timeout=timeout+3)
        return json.loads(result.stdout)
    except Exception as e:
        return {"error": str(e)}

def get_block_num():
    d = rpc("eth_blockNumber", [])
    return int(d.get("result", "0x0"), 16)

def get_block_timestamp(block_num):
    d = rpc("eth_getBlockByNumber", [hex(block_num), False])
    if d and "result" in d and d["result"]:
        return int(d["result"]["timestamp"], 16)
    return 0

def get_logs_for_addr(token, addr, from_block, to_block):
    wallet32 = "0x000000000000000000000000" + addr[2:].lower()
    params = {"address": token, "fromBlock": hex(from_block), "toBlock": hex(to_block), "topics": [TRANSFER_SIG]}
    
    all_logs = []
    # Search wallet as sender
    params["topics"] = [TRANSFER_SIG, wallet32]
    for attempt in range(2):
        d = rpc("eth_getLogs", [dict(params)], RPC_LOG, timeout=6)
        if d and "result" in d:
            all_logs.extend(d["result"])
            break
        time.sleep(0.3)
    
    # Search wallet as receiver
    params["topics"] = [TRANSFER_SIG, None, wallet32]
    for attempt in range(2):
        d = rpc("eth_getLogs", [dict(params)], RPC_LOG, timeout=6)
        if d and "result" in d:
            all_logs.extend(d["result"])
            break
        time.sleep(0.3)
    
    return all_logs

def get_current_balance(token, addr):
    data = "0x70a08231" + "0" * 24 + addr[2:].lower()
    d = rpc("eth_call", [{"to": token, "data": data}, "latest"])
    return int(d.get("result", "0x0"), 16) if "result" in d else None

current_block = get_block_num()
results = {}
print(f"Current block: {current_block}\n")

for sym, data in top5.items():
    results[sym] = {"token": data["token"], "holders": []}
    for addr in data["holders"]:
        print(f"  {sym} {addr[:10]}...", end=" ", flush=True)
        
        # Scan backwards in 1000-block chunks (each chunk = 20 sub-calls of 50 blocks)
        chunk = 1000
        sub_chunk = 50
        scan_end = current_block
        found = False
        
        for mega in range(5000):  # scan up to 10M blocks
            scan_start = max(0, scan_end - chunk)
            logs = []
            
            # Break chunk into 50-block sub-chunks
            for sub_start in range(scan_start, scan_end, sub_chunk):
                sub_end = min(sub_start + sub_chunk, scan_end)
                batch = get_logs_for_addr(data["token"], addr, sub_start, sub_end)
                logs.extend(batch)
            
            if logs:
                # Find the most recent log (highest block number)
                last = max(logs, key=lambda l: int(l["blockNumber"], 16))
                block_num = int(last["blockNumber"], 16)
                tx_hash = last["transactionHash"]
                topics = last["topics"]
                
                from_a = "0x" + topics[1][26:]
                to_a = "0x" + topics[2][26:]
                direction = "SELL" if from_a.lower() == addr.lower() else "BUY"
                
                ts = get_block_timestamp(block_num)
                date_s = datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d %H:%M UTC") if ts else "?"
                days = (current_block - block_num) * 3 / 86400
                
                print(f"→ {direction} block={block_num} {date_s} (~{days:.0f}d)")
                results[sym]["holders"].append({
                    "address": addr, "block": block_num, "date": date_s,
                    "direction": direction, "tx": tx_hash, "days_ago": round(days, 1)
                })
                found = True
                break
            
            scan_end = scan_start
            if scan_end <= 5000000:  # don't scan before ~2021
                break
        
        if not found:
            bal = get_current_balance(data["token"], addr)
            note = f"zero_balance (scanned to block {scan_end})" if bal == 0 else f"no_trade_found (balance={bal})"
            print(f"→ {note}")
            results[sym]["holders"].append({
                "address": addr, "block": "N/A", "date": "N/A",
                "direction": "N/A", "tx": "", "note": note
            })
        
        time.sleep(0.15)

print("\n\n=== FINAL RESULTS ===")
for sym, d in results.items():
    print(f"\n{sym}:")
    for h in d["holders"]:
        blk = str(h["block"])
        print(f"  {h['address'][:10]}.. {h['direction']:5s} | block {blk[:12]:12s} | {h['date']}")

json.dump(results, open("output/analysis/last_trade_results.json", "w"), indent=2)
print("\nSaved!")
