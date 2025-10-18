import requests
import time
import argparse
import os

def run_test(server_url, alg_name, alg_type, file_path, num_requests):
    endpoint = f"{server_url}/{alg_type}/{alg_name}"
    
    try:
        with open(file_path, "rb") as f:
            data = f.read()
        file_size = len(data)
    except FileNotFoundError:
        print("Error: File not found")
        return

    success_count = 0
    total_bytes = 0
    
    start_time = time.monotonic()
    
    for _ in range(num_requests):
        try:
            response = requests.post(endpoint, data=data, timeout=10)
            if response.status_code == 200:
                success_count += 1
                total_bytes += file_size
        except requests.exceptions.RequestException:
            pass
            
    end_time = time.monotonic()
    total_time_sec = end_time - start_time
    
    # кол-во успешных запросов, всего байт, затраченное время
    print(f"{success_count},{total_bytes},{total_time_sec}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PQC Benchmark Client")
    parser.add_argument("--server", required=True, help="Server URL")
    parser.add_argument("--alg", required=True, help="Algorithm name")
    parser.add_argument("--type", required=True, choices=["sig", "kem"], help="Algorithm type")
    parser.add_argument("--file", required=True, help="Path to file to send")
    parser.add_argument("--requests", type=int, required=True, help="Number of requests to send")
    args = parser.parse_args()

    run_test(args.server, args.alg, args.type, args.file, args.requests)