import os
import docker
import tqdm
import requests
import sys
import numpy as np
import threading
import json
import base64
import random
import string
from run import (
    get_host_ip, 
    build_or_use_existing_image,
    check_server_availability, 
    find_server_process, 
    monitor_server_stats
)
from config import *

def create_overload_test_files():
    if not os.path.exists("test_files"): 
        os.makedirs("test_files")
    
    print("Creating test JSON files for overload scenarios...")
    for scenario_name, config in OVERLOAD_SCENARIOS.items():
        for phase in ['spike', 'sustained']:
            size = config[f'{phase}_size']
            file_path = f"test_files/{scenario_name}_{phase}_{size}.json"
            
            if not os.path.exists(file_path):
                content = {}
                if config["type"] == "text":
                    text = ''.join(random.choices(string.ascii_letters + string.digits, k=size))
                    content = {"type": "text", "data": text}
                else:
                    bin_data = base64.b64encode(os.urandom(size)).decode('ascii')
                    content = {"type": "binary", "data": bin_data}
                
                with open(file_path, "w") as f: 
                    json.dump(content, f)
    print("Overload test files are ready.")

def perform_test_run(docker_client, server_url, server_process, base_ram_mb, output_csv, pbar, **kwargs):
    """Выполняет один замер и записывает результат в CSV"""
    alg = kwargs['alg']
    scenario_name = kwargs['scenario_name']
    pool_size = kwargs['pool_size']
    size = kwargs['size']
    run_id = kwargs['run_id']
    test_phase = kwargs['test_phase'] # 'spike' or 'sustained'
    
    alg_type = "sig" if alg in SIG_ALGS else "kem"
    file_path = f"test_files/{scenario_name}_{test_phase}_{size}.json"

    pbar.set_description(f"Testing {alg} (phase: {test_phase}, pool: {pool_size}, run: {run_id})")
    
    cmd = (
        f"--server {server_url} --alg {alg} --type {alg_type} "
        f"--file /data/{os.path.basename(file_path)} "
        f"--requests {pool_size}"
    )
    volumes = {os.path.abspath("./test_files"): {'bind': '/data', 'mode': 'ro'}}

    requests.post(f"{server_url}/memory_profile/start")

    stop_monitoring = threading.Event()
    cpu_stats = {}
    monitor = threading.Thread(target=monitor_server_stats, args=(server_process, stop_monitoring, cpu_stats))
    monitor.start()

    container_output = docker_client.containers.run(
        CLIENT_DOCKER_IMAGE, command=cmd, volumes=volumes,
        detach=False, remove=True
    )
    
    stop_monitoring.set()
    monitor.join()

    ram_response = requests.post(f"{server_url}/memory_profile/stop")
    peak_ram_mb = base_ram_mb + (ram_response.json().get('peak_memory_b', 0.0) / 1024 / 1024)

    logs = container_output.decode('utf-8').strip()
    try:
        reqs, bytes_sent, time_taken = map(float, logs.split(','))
        avg_cpu_percentages = np.max(cpu_stats.get('cpu', [0.0]))

        throughput_bytes = ""
        throughput_symbols = ""
        if time_taken > 0:
            if scenario_name == 'text':
                throughput_symbols = (reqs * size) / time_taken
            else:
                throughput_bytes = bytes_sent / time_taken
        
        with open(output_csv, "a") as f:
            f.write(
                f"{run_id},{test_phase},{scenario_name},{size},{alg_type},{alg},"
                f"{pool_size},{throughput_bytes},{throughput_symbols},"
                f"{avg_cpu_percentages},{peak_ram_mb}\n"
            )
    except ValueError:
        print(f"Warning: Could not parse client output: '{logs}'")

def main():
    create_overload_test_files()
    docker_client = docker.from_env()
    host_ip = get_host_ip()
    server_url = f"http://{host_ip}:8000"

    server_process = find_server_process()
    if not server_process:
        sys.exit("\nServer process 'python server.py' not found")

    if not check_server_availability(server_url):
        sys.exit("\nServer is not available. Exit.")

    build_or_use_existing_image(docker_client, CLIENT_DOCKER_IMAGE, "./client")

    output_file = OVERLOAD_TEST_CONFIG["output_csv"]
    with open(output_file, "w") as f:
        f.write(
            "run_id,test_phase,scenario,payload_size,alg_type,alg_name,request_pool_size,"
            "avg_throughput_bytes_per_sec,avg_throughput_symbols_per_sec,"
            "cpu_percent,ram_mb\n"
        )
    
    tasks = []
    for scenario_name in OVERLOAD_SCENARIOS:
        for alg in ALL_ALGORITHMS:
            tasks.append((scenario_name, alg))

    base_ram_mb = server_process.memory_info().rss / 1024 / 1024
    
    total_runs = len(tasks) * (
        OVERLOAD_TEST_CONFIG['overload_num_runs'] + OVERLOAD_TEST_CONFIG['static_num_runs']
    )

    try:
        with tqdm.tqdm(total=total_runs) as pbar:
            for scenario_name, alg in tasks:
                scenario_config = OVERLOAD_SCENARIOS[scenario_name]
                
                # Пиковая нагрузка
                for run_id in range(1, OVERLOAD_TEST_CONFIG['overload_num_runs'] + 1):
                    params = {
                        'alg': alg, 'scenario_name': scenario_name,
                        'pool_size': scenario_config['spike_pool'],
                        'size': scenario_config['spike_size'],
                        'run_id': run_id, 'test_phase': 'spike'
                    }
                    perform_test_run(docker_client, server_url, server_process, base_ram_mb, output_file, pbar, **params)
                    pbar.update(1)

                # Стабильная нагрузка
                for run_id in range(1, OVERLOAD_TEST_CONFIG['static_num_runs'] + 1):
                    params = {
                        'alg': alg, 'scenario_name': scenario_name,
                        'pool_size': scenario_config['sustained_pool'],
                        'size': scenario_config['sustained_size'],
                        'run_id': run_id, 'test_phase': 'sustained'
                    }
                    perform_test_run(docker_client, server_url, server_process, base_ram_mb, output_file, pbar, **params)
                    pbar.update(1)

    except KeyboardInterrupt:
        print("\nBenchmark interrupted by user.")
    print(f"\nOverload benchmark finished. Results are in '{output_file}'")

if __name__ == "__main__":
    main()