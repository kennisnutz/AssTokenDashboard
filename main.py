#!/usr/bin/env python3

import sys
import os

from web3 import Web3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import Config
from scanner.scanner import Scanner

def main():
    config = Config()

    print(f"  RPC:        {config.rpc_url}")
    print(f"  Factory:    {config.factory_address}")
    print(f"  WBNB:       {config.wbnb_address}")
    print(f"  Min BNB:    {config.min_bnb}")
    print(f"  Inactivity: {config.inactivity_days} days")
    print(f"  Workers:    {config.max_workers}")
    print()

    print("Connecting…", end=" ")
    w3 = Web3(Web3.HTTPProvider(config.rpc_url))
    if not w3.is_connected():
        print("FAILED")
        print("Cannot reach BSC node. Check your RPC URL or internet connection.")
        return 1
    print("OK")
    print(f"Current block: {w3.eth.block_number:,}")
    print()

    scanner = Scanner(w3, config)
    results = scanner.run()

    print(f"\n{' Done ':=^62}")
    print(f"  Found {len(results)} abandoned pools with \u2265{config.min_bnb} BNB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
