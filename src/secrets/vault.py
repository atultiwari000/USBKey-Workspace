import os
import subprocess
import json

class Vault:
    """Manages age-encrypted secrets."""
    VAULT_PATH = "/mnt/usbkey/secrets/vault.age"
    ID_PATH = "/mnt/usbkey/secrets/identity.txt"

    @classmethod
    def initialize(cls):
        """Generate age identity if it doesn't exist."""
        os.makedirs(os.path.dirname(cls.ID_PATH), exist_ok=True)
        if not os.path.exists(cls.ID_PATH):
            print("Generating new age identity...")
            with open(cls.ID_PATH, "w") as f:
                subprocess.run(["age-keygen"], stdout=f, check=True)
            os.chmod(cls.ID_PATH, 0o600)

            # Create empty vault
            cls.save({})

    @classmethod
    def _get_pubkey(cls) -> str:
        with open(cls.ID_PATH, "r") as f:
            for line in f:
                if line.startswith("# public key:"):
                    return line.split(":")[1].strip()
        raise ValueError("Could not find public key in identity file")

    @classmethod
    def load(cls) -> dict:
        """Load secrets from encrypted vault to dict in memory."""
        if not os.path.exists(cls.VAULT_PATH):
            return {}

        res = subprocess.run(
            ["age", "-d", "-i", cls.ID_PATH, cls.VAULT_PATH],
            capture_output=True, text=True, check=True
        )
        return json.loads(res.stdout)

    @classmethod
    def save(cls, data: dict):
        """Encrypt dict and store in vault."""
        pubkey = cls._get_pubkey()

        # Input to age via stdin
        val = json.dumps(data)

        subprocess.run(
            ["age", "-r", pubkey, "-o", cls.VAULT_PATH],
            input=val, text=True, check=True
        )
        os.chmod(cls.VAULT_PATH, 0o600)

    @classmethod
    def resolve_secrets(cls, secrets_config: dict) -> dict:
        """
        Given a configuration dict of 'env_var: secret_key',
        resolves them by loading from vault.
        """
        if not secrets_config:
            return {}

        vault = cls.load()
        resolved = {}
        for env_var, secret_key in secrets_config.items():
            if secret_key.startswith("vault:"):
                key = secret_key[6:]
                if key in vault:
                    resolved[env_var] = vault[key]
            else:
                resolved[env_var] = secret_key
        return resolved
