import os
import json
from base64 import b64encode, b64decode
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

class APIKeyVault:
    def __init__(self, vault_file="api_vault.enc", salt_file="vault_salt.bin"):
        self.vault_file = vault_file
        self.salt_file = salt_file
        self._key = None

    def _get_or_create_salt(self):
        if os.path.exists(self.salt_file):
            with open(self.salt_file, "rb") as f:
                return f.read()
        salt = os.urandom(16)
        with open(self.salt_file, "wb") as f:
            f.write(salt)
        return salt

    def unlock(self, master_password: str):
        """Unlock the vault using a master password."""
        salt = self._get_or_create_salt()
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=480000,
        )
        key = b64encode(kdf.derive(master_password.encode()))
        self._key = Fernet(key)
        
        # Immediately verify the password by attempting to decrypt the vault
        try:
            self._read_vault()
        except Exception:
            self._key = None
            raise ValueError("Incorrect Master Password!")
            
        print("Vault unlocked successfully.")

    def add_key(self, model_name: str, api_key: str):
        """Add or update an API key in the vault."""
        if not self._key:
            raise ValueError("Vault is locked. Call unlock() first.")
        
        data = self._read_vault()
        data[model_name] = api_key
        self._write_vault(data)
        print(f"Secured API key for: {model_name}")

    def get_key(self, model_name: str) -> str:
        """Retrieve an API key from the vault."""
        if not self._key:
            raise ValueError("Vault is locked. Call unlock() first.")
            
        data = self._read_vault()
        return data.get(model_name)

    def list_models(self):
        """List all models currently secured in the vault."""
        if not self._key:
            raise ValueError("Vault is locked. Call unlock() first.")
        return list(self._read_vault().keys())

    def _read_vault(self):
        if not os.path.exists(self.vault_file):
            return {}
        with open(self.vault_file, "rb") as f:
            encrypted_data = f.read()
            if not encrypted_data:
                return {}
            decrypted = self._key.decrypt(encrypted_data)
            return json.loads(decrypted.decode('utf-8'))

    def _write_vault(self, data: dict):
        json_data = json.dumps(data).encode('utf-8')
        encrypted_data = self._key.encrypt(json_data)
        with open(self.vault_file, "wb") as f:
            f.write(encrypted_data)


if __name__ == "__main__":
    import getpass
    
    print("=== API Key Encryption Vault ===")
    pwd = getpass.getpass("Enter Master Password to unlock/create vault: ")
    
    vault = APIKeyVault()
    vault.unlock(pwd)

    # The models specified by the user
    target_models = [
        "stepfun-ai/step-3.5-flash",
        "openai/gpt-oss-20b",
        "mistralai/mistral-medium-3.5-128b",
        "nvidia/llama-3.3-nemotron-super-49b-v1.5",
        "nvidia/nemotron-3-ultra-550b-a55b"
    ]

    print("\n--- Enter API Keys (Leave blank to skip) ---")
    for model in target_models:
        key = input(f"API Key for '{model}': ").strip()
        if key:
            vault.add_key(model, key)
            
    print("\nCurrently secured models:")
    for m in vault.list_models():
        print(f" - {m}")
