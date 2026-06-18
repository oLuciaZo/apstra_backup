#!/usr/bin/env python3
import os
import sys
from pathlib import Path

import paramiko
from dotenv import load_dotenv

SNAPSHOT_DIR = "/var/lib/aos/snapshot"


def load_config():
    load_dotenv()
    host = os.getenv("APSTRA_HOST")
    user = os.getenv("APSTRA_USER")
    password = os.getenv("APSTRA_PASSWORD")
    missing = [k for k, v in {"APSTRA_HOST": host, "APSTRA_USER": user, "APSTRA_PASSWORD": password}.items() if not v]
    if missing:
        print(f"[ERROR] Missing required env vars: {', '.join(missing)}")
        sys.exit(1)
    return host, user, password


def ssh_exec(client: paramiko.SSHClient, command: str, sudo_password: str | None = None,
             use_sudo: bool = False) -> tuple[str, str, int]:
    """Run a command over SSH. Pass use_sudo=True to run under sudo."""
    if use_sudo and sudo_password:
        # Wrap the whole command (including any pipes) inside a sudo bash -c
        command = f"echo {sudo_password!r} | sudo -S bash -c {command!r}"
    stdin, stdout, stderr = client.exec_command(command)
    out = stdout.read().decode(errors="replace")
    err = stderr.read().decode(errors="replace")
    code = stdout.channel.recv_exit_status()
    return out, err, code


def trigger_backup(client: paramiko.SSHClient, password: str) -> None:
    print("[*] Running aos_backup on Apstra …")
    out, err, code = ssh_exec(client, "aos_backup", sudo_password=password, use_sudo=True)
    combined = (out + err).strip()
    if code != 0:
        print(f"[ERROR] aos_backup failed (exit {code}):\n{combined}")
        sys.exit(1)
    print(combined or "[*] aos_backup completed.")


def latest_snapshot(client: paramiko.SSHClient, password: str) -> str:
    """Return the filename of the newest file in SNAPSHOT_DIR."""
    cmd = f"ls -t {SNAPSHOT_DIR} | head -1"
    out, err, code = ssh_exec(client, cmd, sudo_password=password, use_sudo=True)

    if code != 0:
        print(f"[ERROR] Could not list {SNAPSHOT_DIR}:\n{err.strip()}")
        sys.exit(1)

    # Filter out any residual sudo stderr lines (e.g. "[sudo] password for ...")
    filename = ""
    for line in out.splitlines():
        line = line.strip()
        if line and not line.startswith("[sudo]"):
            filename = line
            break

    if not filename:
        # Show the full listing to aid debugging
        list_out, _, _ = ssh_exec(client, f"ls -lah {SNAPSHOT_DIR}", sudo_password=password, use_sudo=True)
        print(f"[ERROR] No snapshot files found in {SNAPSHOT_DIR}")
        print(f"        Directory contents:\n{list_out or '(empty)'}")
        sys.exit(1)

    print(f"[*] Latest snapshot: {filename}")
    return filename


def scp_to_local(client: paramiko.SSHClient, host: str, user: str, password: str,
                 remote_filename: str, local_dir: Path) -> Path:
    local_dir.mkdir(parents=True, exist_ok=True)
    remote_path = f"{SNAPSHOT_DIR}/{remote_filename}"

    # Tar the snapshot directory into a single transferable file on the remote side
    tarball_name = f"{remote_filename}.tar.gz"
    tmp_path = f"/tmp/{tarball_name}"
    local_path = local_dir / tarball_name

    print(f"[*] Archiving {remote_path} → {tmp_path} …")
    _, err, code = ssh_exec(
        client,
        f"tar -czf {tmp_path} -C {SNAPSHOT_DIR} {remote_filename} && chmod 644 {tmp_path}",
        sudo_password=password,
        use_sudo=True,
    )
    if code != 0:
        print(f"[ERROR] Could not archive snapshot:\n{err.strip()}")
        sys.exit(1)

    print(f"[*] Downloading {tmp_path} → {local_path} …")
    transport = paramiko.Transport((host, 22))
    transport.connect(username=user, password=password)
    sftp = paramiko.SFTPClient.from_transport(transport)
    try:
        sftp.get(tmp_path, str(local_path))
    finally:
        sftp.close()
        transport.close()

    # Clean up the temp copy
    ssh_exec(client, f"rm -f {tmp_path}", sudo_password=password, use_sudo=True)

    size = local_path.stat().st_size
    print(f"[*] Downloaded {size:,} bytes → {local_path}")
    return local_path


def main():
    host, user, password = load_config()
    local_backup_dir = Path("backups")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    print(f"[*] Connecting to {host} as {user} …")
    try:
        client.connect(host, username=user, password=password, timeout=30)
    except Exception as exc:
        print(f"[ERROR] SSH connection failed: {exc}")
        sys.exit(1)

    try:
        trigger_backup(client, password)
        filename = latest_snapshot(client, password)
        local_path = scp_to_local(client, host, user, password, filename, local_backup_dir)
    finally:
        client.close()

    print(f"\n[OK] Backup complete: {local_path}")


if __name__ == "__main__":
    main()
