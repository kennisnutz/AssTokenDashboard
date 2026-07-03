import os
from dataclasses import dataclass


@dataclass
class Config:
    rpc_url: str = os.getenv("BSC_RPC", "https://bsc-dataseed1.binance.org")
    factory_address: str = "0xBCfCcbde45cE874adCB698cC183deBcF17952812"
    wbnb_address: str = "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"
    bscscan_api_key: str = os.getenv("BSCSCAN_API_KEY", "")
    start_block: int = int(os.getenv("START_BLOCK", "0"))
    min_bnb: float = float(os.getenv("MIN_BNB", "500"))
    inactivity_days: int = int(os.getenv("INACTIVITY_DAYS", "365"))
    max_block_range: int = int(os.getenv("MAX_BLOCK_RANGE", "50000"))
    batch_size: int = int(os.getenv("BATCH_SIZE", "50"))
    max_workers: int = int(os.getenv("MAX_WORKERS", "10"))
    output_dir: str = os.getenv("OUTPUT_DIR", "output")
    progress_file: str = os.getenv("PROGRESS_FILE", "output/progress.json")
