import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional, Tuple

from tqdm import tqdm
from web3 import Web3

from .abi import ERC20_ABI, MULTICALL3_ABI, MULTICALL3_ADDRESS

WBNB_DECIMALS = 18


def batch_check_reserves(
    w3: Web3,
    pair_addresses: List[str],
    wbnb_address: str,
    batch_size: int = 200,
    max_workers: int = 10,
) -> List[Optional[Tuple[int, int, str]]]:
    """Batch getReserves + identify WBNB pairs via multicall.

    Returns list of (bnb_reserve_raw, block_timestamp_last, other_token) or None.
    """
    multicall = w3.eth.contract(
        address=Web3.to_checksum_address(MULTICALL3_ADDRESS),
        abi=MULTICALL3_ABI,
    )
    get_reserves_sel = Web3.keccak(text="getReserves()")[:4]
    token0_sel = Web3.keccak(text="token0()")[:4]
    token1_sel = Web3.keccak(text="token1()")[:4]
    wbnb_checksum = Web3.to_checksum_address(wbnb_address)

    results = [None] * len(pair_addresses)

    # Process in batches
    for start in tqdm(range(0, len(pair_addresses), batch_size), desc="Batch reserves", unit="batch"):
        batch_addrs = pair_addresses[start : start + batch_size]
        calls = []
        for addr in batch_addrs:
            calls.append((addr, token0_sel))
            calls.append((addr, token1_sel))
            calls.append((addr, get_reserves_sel))

        ret_data = None
        for attempt in range(3):
            try:
                _, ret_data = multicall.functions.aggregate(
                    [(Web3.to_checksum_address(a), bytes(b)) for a, b in calls]
                ).call()
                break
            except Exception:
                if attempt < 2:
                    time.sleep(2 ** attempt)

        if ret_data is None:
            time.sleep(0.5)
            continue

        time.sleep(0.2)

        # Decode triplets
        for j in range(len(batch_addrs)):
            t0_b = ret_data[j * 3]
            t1_b = ret_data[j * 3 + 1]
            res_b = ret_data[j * 3 + 2]

            if not (t0_b and len(t0_b) >= 32 and t1_b and len(t1_b) >= 32 and res_b and len(res_b) >= 96):
                continue

            t0 = Web3.to_checksum_address("0x" + t0_b[-20:].hex())
            t1 = Web3.to_checksum_address("0x" + t1_b[-20:].hex())

            if t0 == wbnb_checksum and t1 != wbnb_checksum:
                r0 = int.from_bytes(res_b[:32], "big")
                ts = int.from_bytes(res_b[64:96], "big")
                results[start + j] = (r0, ts, t1)
            elif t1 == wbnb_checksum and t0 != wbnb_checksum:
                r1 = int.from_bytes(res_b[32:64], "big")
                ts = int.from_bytes(res_b[64:96], "big")
                results[start + j] = (r1, ts, t0)

    return results


def get_token_metadata(w3: Web3, token_addresses: List[str], max_workers=10) -> List[Tuple[str, str, int]]:
    """Fetch name, symbol, decimals for tokens concurrently."""
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        fut_map = {
            pool.submit(_fetch_metadata, w3, addr): i
            for i, addr in enumerate(token_addresses)
        }
        results = [None] * len(token_addresses)
        with tqdm(total=len(fut_map), desc="Token metadata", unit="token") as pbar:
            for fut in as_completed(fut_map):
                idx = fut_map[fut]
                results[idx] = fut.result()
                pbar.update(1)

    return results


def _fetch_metadata(w3: Web3, addr: str) -> Tuple[str, str, int]:
    try:
        token = w3.eth.contract(
            address=Web3.to_checksum_address(addr), abi=ERC20_ABI
        )
        name = token.functions.name().call()
        symbol = token.functions.symbol().call()
        decimals = token.functions.decimals().call()
        return name, symbol, decimals
    except Exception:
        return "Unknown", "UNK", 18
