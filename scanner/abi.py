FACTORY_ABI = [
    {"constant": True, "inputs": [], "name": "allPairsLength", "outputs": [{"type": "uint256"}], "type": "function"},
    {"constant": True, "inputs": [{"type": "uint256"}], "name": "allPairs", "outputs": [{"type": "address"}], "type": "function"},
]

PAIR_ABI = [
    {"constant": True, "inputs": [], "name": "token0", "outputs": [{"type": "address"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "token1", "outputs": [{"type": "address"}], "type": "function"},
    {
        "constant": True, "inputs": [], "name": "getReserves",
        "outputs": [
            {"type": "uint112"}, {"type": "uint112"}, {"type": "uint32"},
        ],
        "type": "function",
    },
]

ERC20_ABI = [
    {"constant": True, "inputs": [], "name": "name", "outputs": [{"type": "string"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "symbol", "outputs": [{"type": "string"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"type": "uint8"}], "type": "function"},
]

MULTICALL3_ABI = [
    {
        "inputs": [
            {
                "components": [
                    {"name": "target", "type": "address"},
                    {"name": "callData", "type": "bytes"},
                ],
                "name": "calls",
                "type": "tuple[]",
            }
        ],
        "name": "aggregate",
        "outputs": [
            {"name": "blockNumber", "type": "uint256"},
            {"name": "returnData", "type": "bytes[]"},
        ],
        "stateMutability": "payable",
        "type": "function",
    },
    {
        "inputs": [
            {
                "components": [
                    {"name": "target", "type": "address"},
                    {"name": "callData", "type": "bytes"},
                ],
                "name": "calls",
                "type": "tuple[]",
            }
        ],
        "name": "tryAggregate",
        "outputs": [
            {"name": "returnData", "type": "tuple[]", "components": [
                {"name": "success", "type": "bool"},
                {"name": "returnData", "type": "bytes"},
            ]},
        ],
        "stateMutability": "payable",
        "type": "function",
    },
]

MULTICALL3_ADDRESS = "0xcA11bde05977b3631167028862bE2a173976CA11"
