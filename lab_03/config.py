# Исходные ограничения сверху 2 cpu, 2gb ram
CLIENT_DOCKER_IMAGE = "pqc-client"
# поднимаем 4 docker контейнера с клиентами, которые ddos-ят сервер
NUM_CLIENT_WORKERS = 4

ALL_ALGORITHMS = ["Dilithium2", "Falcon-512", "Kyber512", "Classic-McEliece-348864"]
SIG_ALGS = ["Dilithium2", "Falcon-512"]
KEM_ALGS = ["Kyber512", "Classic-McEliece-348864"]

TEST_CONFIG = {
    # точка деградации в вилке 100-200
    # один клиентский контейнер деградирует после пула в 100 запросов, поэтому с 4-мя тестим до 400
    "request_pools": [10, 30, 50, 70, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180, 190, 200, 210, 230, 250, 300, 350, 400],
    "num_runs": 100,
    "output_csv": "benchmark_results.csv"
}

SCENARIOS = {
    "text": {
        "type": "text", "sizes": [10000]
    },
    "binary": {
        # примерно эквивалентно 10000 символам, но есть ещё decode, поэтому меньше на 30% и ровно 10000 символов
        "type": "binary", "sizes": [56000, 80000]
    }
}

STATIC_TEST_CONFIG = {
    "request_pools": [90],
    "num_runs": 800,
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
    "overload_num_runs": 50,
    "static_num_runs": 50,
    "output_csv": "overload_benchmark_results.csv"
}

OVERLOAD_SCENARIOS = {
    "text": {
        "type": "text",
        "spike_pool": 300, 
        "spike_size": 10000,
        "sustained_pool": 90,
        "sustained_size": 10000
    },
    "binary_56000": {
        "type": "binary",
        "spike_pool": 300,
        "spike_size": 56000,
        "sustained_pool": 90, 
        "sustained_size": 56000
    },
    "binary_80000": {
        "type": "binary",
        "spike_pool": 300,
        "spike_size": 80000,
        "sustained_pool": 130, 
        "sustained_size": 80000
    }
}