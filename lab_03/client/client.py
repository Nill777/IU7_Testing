import httpx
import time
import argparse
import asyncio

async def send_request(client, endpoint, data):
    try:
        response = await client.post(endpoint, data=data, timeout=10)
        if response.status_code == 200:
            return len(data)
    except httpx.RequestError:
        pass
    return 0

async def run_test(server_url, alg_name, alg_type, file_path, num_requests):
    endpoint = f"{server_url}/{alg_type}/{alg_name}"
    
    try:
        with open(file_path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        print("Error: File not found")
        return

    start_time = time.monotonic()
    
    async with httpx.AsyncClient() as client:
        # Создаем список задач
        tasks = [send_request(client, endpoint, data) for _ in range(num_requests)]
        # Запускаем все задачи одновременно и ждем их завершения
        results = await asyncio.gather(*tasks)

    end_time = time.monotonic()
    total_time_sec = end_time - start_time
    
    success_count = sum(1 for r in results if r > 0)
    total_bytes = sum(results)

    print(f"{success_count},{total_bytes},{total_time_sec}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PQC Benchmark Client")
    parser.add_argument("--server", required=True, help="Server URL")
    parser.add_argument("--alg", required=True, help="Algorithm name")
    parser.add_argument("--type", required=True, choices=["sig", "kem"], help="Algorithm type")
    parser.add_argument("--file", required=True, help="Path to file to send")
    parser.add_argument("--requests", type=int, required=True, help="Number of concurrent requests")
    args = parser.parse_args()

    asyncio.run(run_test(args.server, args.alg, args.type, args.file, args.requests))