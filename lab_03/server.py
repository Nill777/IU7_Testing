import os
import oqs
import uvicorn
import base64
import tracemalloc
from fastapi import FastAPI, Request, HTTPException
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENABLED_SIG_ALGS = ["Dilithium2", "Falcon-512"]
ENABLED_KEM_ALGS = ["Kyber512", "Classic-McEliece-348864"]

def generate_signature_keys(algorithms: list) -> tuple:
    print("Generating SIG keypairs...")
    systems = {alg: oqs.Signature(alg) for alg in algorithms}
    public_keys, secret_keys = {}, {}
    
    for alg, handler in systems.items():
        pk = handler.generate_keypair()
        sk = handler.export_secret_key()
        public_keys[alg] = pk
        secret_keys[alg] = sk
        
    return systems, public_keys, secret_keys

def generate_kem_keys(algorithms: list) -> tuple:
    print("Generating KEM keypairs...")
    systems = {alg: oqs.KeyEncapsulation(alg) for alg in algorithms}
    public_keys, secret_keys = {}, {}
    
    for alg, handler in systems.items():
        pk = handler.generate_keypair()
        sk = handler.export_secret_key()
        public_keys[alg] = pk
        secret_keys[alg] = sk
        
    return systems, public_keys, secret_keys

def create_app(sig_systems: dict, kem_systems: dict, kem_public_keys: dict) -> FastAPI:
    app = FastAPI()

    async def get_payload(request: Request) -> bytes:
        try:
            payload = await request.json()
            data_type = payload.get("type")
            data_content = payload.get("data")

            if data_type == "text":
                return data_content.encode('utf-8')
            elif data_type == "binary":
                return base64.b64decode(data_content)
            else:
                raise HTTPException(status_code=400, detail="Invalid or missing 'type' field in JSON")
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid JSON")
        
    @app.get("/")
    async def health_check():
        return {"status": "ok"}

    @app.post("/memory_profile/start")
    async def start_memory_profile():
        if not tracemalloc.is_tracing():
            tracemalloc.start()
        return {"status": "memory tracing started"}

    @app.post("/memory_profile/stop")
    async def stop_memory_profile():
        if tracemalloc.is_tracing():
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            return {"peak_memory_b": peak}
        return {"peak_memory_b": 0}
    
    @app.post("/sig/{alg_name}")
    async def sign_data(alg_name: str, request: Request):
        if alg_name not in sig_systems:
            raise HTTPException(status_code=404, detail="Algorithm not found")
        
        message = await get_payload(request)
        sig_system = sig_systems[alg_name]
        
        # подписываем сообщение, используя заранее сгенерированный ключ
        signature = sig_system.sign(message)
        return {"signature": signature.hex()}

    @app.post("/kem/{alg_name}")
    async def kem_encrypt_data(alg_name: str, request: Request):
        if alg_name not in kem_systems:
            raise HTTPException(status_code=404, detail="Algorithm not found")
        
        message = await get_payload(request)
        kem_system = kem_systems[alg_name]
        public_key = kem_public_keys[alg_name]

        # инкапсулируем ключ и используем его для симметричного шифрования AES
        ciphertext_kem, shared_secret = kem_system.encap_secret(public_key)
        
        aesgcm = AESGCM(shared_secret)
        nonce = os.urandom(12)
        ciphertext_aes = aesgcm.encrypt(nonce, message, None)
        
        # взвращаем все части, необходимые для расшифровки
        return {
            "kem_ciphertext": ciphertext_kem.hex(),
            "aes_nonce": nonce.hex(),
            "aes_ciphertext": ciphertext_aes.hex()
        }
    return app

if __name__ == "__main__":
    sig_systems, _, _ = generate_signature_keys(ENABLED_SIG_ALGS)
    kem_systems, kem_public_keys, _ = generate_kem_keys(ENABLED_KEM_ALGS)
    print("Key generation complete. Server is ready.")
    
    app = create_app(
        sig_systems=sig_systems,
        kem_systems=kem_systems,
        kem_public_keys=kem_public_keys
    )
    
    uvicorn.run(app, host="0.0.0.0", port=8000)