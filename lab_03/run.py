import os
import docker
import socket
import json
import base64
import tqdm
import requests
import sys
import random
import string
import threading
import argparse
import psutil
import numpy as np
import concurrent.futures
from config import *

def get_host_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1)); IP = s.getsockname()[0]
    except Exception: IP = '127.0.0.1'
    finally: s.close()
    return IP

def create_test_files(scenarios_config):
    if not os.path.exists("test_files"): 
        os.makedirs("test_files")
    else: 
        print("Test files already exists.")
        return
    print("Creating test JSON files...")
    for scenario_name, config in scenarios_config.items():
        for size in config["sizes"]:
            file_path = f"test_files/{scenario_name}_{size}.json"
            if not os.path.exists(file_path):
                content = {}
                if config["type"] == "text":
                    text = ''.join(random.choices(string.ascii_letters + string.digits, k=size))
                    content = {"type": "text", "data": text}
                else:
                    bin = base64.b64encode(os.urandom(size)).decode('ascii')
                    content = {"type": "binary", "data": bin}
                with open(file_path, "w") as f: 
                    json.dump(content, f)
    print("Test files are ready.")

def build_or_use_existing_image(client, image_tag, path):
    try:
        client.images.get(image_tag)
        print(f"Docker image '{image_tag}' already exists, using it.")
    except docker.errors.ImageNotFound:
        print(f"Docker image '{image_tag}' not found, building...")
        client.images.build(path=path, tag=image_tag)
        print("Build successful.")

def check_server_availability(url, timeout=5):
    try:
        response = requests.get(url, timeout=timeout)
        if response.status_code == 200 and response.json().get("status") == "ok":
            print("Server is available and responded correctly.")
            return True
        else:
            print(f"Server responded with status {response.status_code}. Check if it's running correctly.")
            return False
    except requests.exceptions.RequestException as e:
        print(f"Failed to connect to the server at {url}. Error: {e}")
        return False
    
def find_server_process():
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        if 'python' in proc.info['name'] and 'server.py' in proc.info['cmdline']:
            print(f"Found server process with PID: {proc.info['pid']}")
            return psutil.Process(proc.info['pid'])
    return None

def monitor_server_stats(server_process, stop_event, results_dict):
    cpu = []
    while not stop_event.is_set():
        try:
            cpu_percent = server_process.cpu_percent(interval=0.1)
            cpu.append(cpu_percent)            
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            break
    results_dict['cpu'] = np.mean(cpu)

def run_client_worker(worker_args):
    command, volumes, image_tag = worker_args
    client = docker.from_env()
    
    try:
        container = client.containers.run(
            image_tag,
            command=command,
            volumes=volumes,
            detach=False,
            remove=True
        )
        logs = container.decode('utf-8').strip()
        reqs, bytes_sent, time_taken = map(float, logs.split(','))
        return reqs, bytes_sent, time_taken
    except (docker.errors.ContainerError, ValueError) as e:
        print(f"Worker failed: {e}", file=sys.stderr)
        return 0, 0, 0
    
def main():
    parser = argparse.ArgumentParser(description="Run PQC benchmark tests.")
    parser.add_argument('--static', action='store_true', help="Run static load tests")
    args = parser.parse_args()

    if args.static:
        print("Running in STATIC mode")
        active_scenarios = STATIC_SCENARIOS
        active_test_config = STATIC_TEST_CONFIG
    else:
        print("Running in DEFAULT mode")
        active_scenarios = SCENARIOS
        active_test_config = TEST_CONFIG

    create_test_files(active_scenarios)
    docker_client = docker.from_env()
    host_ip = get_host_ip()
    server_url = f"http://{host_ip}:8000"

    server_process = find_server_process()
    if not server_process:
        print("\nServer process 'python server.py' not found")
        sys.exit(1)

    print(f"Checking for server at {server_url}...")
    if not check_server_availability(server_url):
        print("\nServer is not available. Exit.")
        sys.exit(2)

    build_or_use_existing_image(docker_client, CLIENT_DOCKER_IMAGE, "./client")

    with open(active_test_config["output_csv"], "w") as f:
        f.write("run_id,scenario,payload_size,alg_type,alg_name,request_pool_size,avg_throughput_bytes_per_sec,avg_throughput_symbols_per_sec,cpu_percent,ram_mb\n")

    tasks = []
    for scenario_name, cfg in active_scenarios.items():
        for alg in ALL_ALGORITHMS:
            for size in cfg["sizes"]:
                for pool_size in active_test_config["request_pools"]:
                    tasks.append((scenario_name, alg, size, pool_size))

    base_ram_mb = server_process.memory_info().rss / 1024 / 1024

    try:
        with tqdm.tqdm(total=len(tasks) * active_test_config["num_runs"]) as pbar:
            for scenario_name, alg, size, pool_size in tasks:
                alg_type = "sig" if alg in SIG_ALGS else "kem"
                file_path = f"test_files/{scenario_name}_{size}.json"

                for run_id in range(1, active_test_config["num_runs"] + 1):
                    pbar.set_description(f"Testing {alg} (pool: {pool_size}, size: {size}, run: {run_id}/{active_test_config['num_runs']})")
                    
                    cmd = (
                        f"--server {server_url} --alg {alg} --type {alg_type} "
                        f"--file /data/{os.path.basename(file_path)} "
                        f"--requests {pool_size}"
                    )
                    volumes = {os.path.abspath("./test_files"): {'bind': '/data', 'mode': 'ro'}}

                    # профилирование памяти на сервере
                    requests.post(f"{server_url}/memory_profile/start")

                    # мониторинг CPU
                    stop_monitoring = threading.Event()
                    cpu_stats = {}
                    monitor = threading.Thread(target=monitor_server_stats, args=(server_process, stop_monitoring, cpu_stats))
                    monitor.start()

                    # Распределяем запросы по воркерам
                    requests_per_worker = pool_size // NUM_CLIENT_WORKERS
                    remainder = pool_size % NUM_CLIENT_WORKERS

                    worker_reqs_list = [requests_per_worker] * NUM_CLIENT_WORKERS
                    for i in range(remainder):
                        worker_reqs_list[i] += 1

                    worker_args_list = []
                    volumes = {os.path.abspath("./test_files"): {'bind': '/data', 'mode': 'ro'}}
                    
                    for req_count in worker_reqs_list:
                        if req_count == 0:
                            continue
                        cmd = (
                            f"--server {server_url} --alg {alg} --type {alg_type} "
                            f"--file /data/{os.path.basename(file_path)} "
                            f"--requests {req_count}"
                        )
                        worker_args_list.append((cmd, volumes, CLIENT_DOCKER_IMAGE))

                    total_reqs = 0
                    total_bytes_sent = 0
                    max_time_taken = 0

                    with concurrent.futures.ProcessPoolExecutor(max_workers=NUM_CLIENT_WORKERS) as executor:
                        futures = [executor.submit(run_client_worker, args) for args in worker_args_list]
                        for future in concurrent.futures.as_completed(futures):
                            reqs, bytes_sent, time_taken = future.result()
                            total_reqs += reqs
                            total_bytes_sent += bytes_sent
                            if time_taken > max_time_taken:
                                max_time_taken = time_taken
                    
                    stop_monitoring.set()
                    monitor.join()

                    # останавливаем профилирование памяти
                    ram_response = requests.post(f"{server_url}/memory_profile/stop")
                    peak_ram_mb = base_ram_mb + (ram_response.json().get('peak_memory_b', 0.0) / 1024 / 1024)
                    avg_cpu_percentages = np.max(cpu_stats.get('cpu', [0.0]))

                    throughput_bytes = ""
                    throughput_symbols = ""
                    if max_time_taken > 0:
                        if scenario_name == 'text':
                            throughput_symbols = (total_reqs * size) / max_time_taken
                        else:
                            throughput_bytes = total_bytes_sent / max_time_taken
                    else:
                        throughput_bytes = 0.0 if scenario_name == 'binary' else ""
                        throughput_symbols = 0.0 if scenario_name == 'text' else ""
                    with open(active_test_config["output_csv"], "a") as f:
                        f.write(f"{run_id},{scenario_name},{size},{alg_type},{alg},{pool_size},{throughput_bytes},{throughput_symbols},{avg_cpu_percentages},{peak_ram_mb}\n")

                    pbar.update(1)
    
    except KeyboardInterrupt:
        print("\nBenchmark interrupted by user.")
    print(f"\nBenchmark finished. Results are in '{active_test_config['output_csv']}'")

if __name__ == "__main__":
    main()
