import subprocess
import os

def run_cmd(cmd: list[str]) -> str:
    """Run a system command and return output."""
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return result.stdout.strip()

def format_luks(partition_path: str, key_file_path: str):
    """Format partition as LUKS2 using key file."""
    if not os.path.exists(key_file_path):
        raise FileNotFoundError(f"Key file {key_file_path} not found.")

    cmd = [
        "cryptsetup", "luksFormat",
        "--type", "luks2",
        "--key-file", key_file_path,
        "-q",  # batch mode
        partition_path
    ]
    run_cmd(cmd)

def open_luks(partition_path: str, mapper_name: str, key_file_path: str):
    """Open LUKS partition with key file."""
    cmd = [
        "cryptsetup", "open",
        "--key-file", key_file_path,
        partition_path, mapper_name
    ]
    run_cmd(cmd)

def close_luks(mapper_name: str):
    """Close opened LUKS partition by mapper name."""
    cmd = ["cryptsetup", "close", mapper_name]
    run_cmd(cmd)

def add_key_slot(partition_path: str, existing_key_file: str, new_key_file: str):
    """Add a new key slot using an existing valid key."""
    cmd = [
        "cryptsetup", "luksAddKey",
        "--key-file", existing_key_file,
        partition_path, new_key_file
    ]
    run_cmd(cmd)
