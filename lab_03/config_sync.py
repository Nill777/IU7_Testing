# Исходные ограничения сверху 2 cpu, 2gb ram
CLIENT_DOCKER_IMAGE = "pqc-client"

ALL_ALGORITHMS = ["Dilithium2", "Falcon-512", "Kyber512", "Classic-McEliece-348864"]
SIG_ALGS = ["Dilithium2", "Falcon-512"]
KEM_ALGS = ["Kyber512", "Classic-McEliece-348864"]

TEST_CONFIG = {
    # точка деградации примерно на 2000
    "request_pools": [10, 50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1250, 1500, 1750, 2000, 3000, 4000, 5000],
    "num_runs": 100,
    "output_csv": "benchmark_results.csv"
}

SCENARIOS = {
    "text": {
        "type": "text", "sizes": [10000]
    },
    "binary": {
        # примерно эквивалентно 10000 символам, но есть ещё decode, поэтому меньше на 30% и ровно 10000 символов
        "type": "binary", "sizes": [56000, 80000] # байты
    }
}

STATIC_TEST_CONFIG = {
    "request_pools": [1750],
    "num_runs": 1000,
    "output_csv": "static_benchmark_results.csv"
}

STATIC_SCENARIOS = {
    "text": {
        "type": "text", "sizes": [10000]
    },
    "binary": {
        "type": "binary", "sizes": [56000, 80000]
    }
}

OVERLOAD_TEST_CONFIG = {
    "overload_num_runs": 30,
    "static_num_runs": 30,
    "output_csv": "overload_benchmark_results.csv"
}

OVERLOAD_SCENARIOS = {
    "text": {
        "type": "text",
        "spike_pool": 3000, 
        "spike_size": 10000,
        "sustained_pool": 1750,
        "sustained_size": 10000
    },
    "binary_56000": {
        "type": "binary",
        "spike_pool": 3000,
        "spike_size": 56000,
        "sustained_pool": 1750, 
        "sustained_size": 56000
    },
    "binary_80000": {
        "type": "binary",
        "spike_pool": 3000,
        "spike_size": 80000,
        "sustained_pool": 1750, 
        "sustained_size": 80000
    }
}