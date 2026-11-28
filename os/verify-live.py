"""Boot the actual ISO under BIOS and UEFI, offline, with a disposable data image."""

import argparse
import json
import re
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path


def qmp(address, *commands):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(10)
        client.connect(str(address))
        with client.makefile("rwb", buffering=0) as stream:
            greeting = json.loads(stream.readline())
            if "QMP" not in greeting:
                raise RuntimeError("QEMU did not provide a QMP greeting.")
            for command in ({"execute": "qmp_capabilities"}, *commands):
                stream.write(json.dumps(command).encode() + b"\n")
                while True:
                    answer = json.loads(stream.readline())
                    if "error" in answer:
                        raise RuntimeError(f"QEMU rejected {command['execute']}: {answer['error']}")
                    if "return" in answer:
                        break


def verify_guest(mode, arguments, iso, disk, evidence, temporary):
    log_path = evidence / f"{mode}.serial.log"
    stderr_path = evidence / f"{mode}.qemu.log"
    screenshot = evidence / f"{mode}.ppm"
    endpoint = temporary / f"{mode}.sock"
    log_path.write_bytes(b"")
    command = [
        arguments.qemu, "-machine", "q35,accel=kvm:tcg", "-smp", "2", "-m", str(arguments.memory),
        "-smbios", "type=1,manufacturer=PAOS,product=PAOS-acceptance",
        "-nic", "none", "-display", "none", "-vga", "none", "-device", "virtio-vga",
        "-serial", f"file:{log_path}", "-qmp", f"unix:{endpoint},server=on,wait=off",
        "-drive", f"file={disk},format=raw,if=virtio",
        "-cdrom", str(iso), "-boot", "order=d", "-no-reboot",
    ]
    if mode == "uefi":
        variables = temporary / "OVMF_VARS.fd"
        shutil.copyfile(arguments.ovmf_vars, variables)
        command.extend([
            "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={arguments.ovmf_code}",
            "-drive", f"if=pflash,format=raw,unit=1,file={variables}",
        ])

    with stderr_path.open("wb") as stderr:
        guest = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stderr, stderr=stderr)
        try:
            stop = time.monotonic() + arguments.timeout
            while time.monotonic() < stop:
                message = log_path.read_text(encoding="utf-8", errors="replace")
                if f"PAOS-VM PASS {mode}" in message:
                    qmp(endpoint,
                        {"execute": "screendump", "arguments": {"filename": str(screenshot)}},
                        {"execute": "system_powerdown"})
                    guest.wait(timeout=90)
                    if guest.returncode:
                        raise RuntimeError(f"{mode} guest returned {guest.returncode} during shutdown.")
                    return message
                if "PAOS-VM FAIL " in message:
                    reason = next(line for line in message.splitlines() if line.startswith("PAOS-VM FAIL "))
                    raise RuntimeError(f"{mode} acceptance probe failed. {reason}")
                if guest.poll() is not None:
                    raise RuntimeError(f"{mode} exited early. Inspect {stderr_path}.")
                time.sleep(2)
            raise RuntimeError(f"{mode} timed out. Inspect {log_path} and {stderr_path}.")
        finally:
            if guest.poll() is None:
                guest.terminate()
                try:
                    guest.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    guest.kill()
                    guest.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--qemu", default="qemu-system-x86_64")
    parser.add_argument("--ovmf-code", type=Path, default=Path("/usr/share/OVMF/OVMF_CODE_4M.fd"))
    parser.add_argument("--ovmf-vars", type=Path, default=Path("/usr/share/OVMF/OVMF_VARS_4M.fd"))
    parser.add_argument("--memory", type=int, default=4096)
    parser.add_argument("--timeout", type=int, default=1500)
    args = parser.parse_args()
    iso, evidence = args.iso.resolve(), args.evidence.resolve()
    if not all(path.is_file() for path in (iso, args.ovmf_code, args.ovmf_vars)):
        parser.error("Supply a built ISO and matching OVMF code/variables files.")
    if not shutil.which(args.qemu):
        parser.error("Install qemu-system-x86_64.")
    evidence.mkdir(parents=True, exist_ok=True)
    result = dict.fromkeys(("bios", "uefi", "offline_compile", "persistence"), False)
    report = evidence / "result.json"
    with tempfile.TemporaryDirectory(prefix="paos-verify-") as directory:
        temporary = Path(directory)
        disk = temporary / "pa-os-data.img"
        subprocess.run(["sh", str(Path(__file__).with_name("make-persistence-image.sh")), str(disk), "1024"],
                       check=True)
        try:
            bios = verify_guest("bios", args, iso, disk, evidence, temporary)
            result["bios"] = True
            compiled = re.search(r"PAOS-VM offline_compile bytes=(\d+) sha256=([a-f0-9]{64}) elapsed=([0-9.]+)s", bios)
            saved = re.search(r"PAOS-VM saved id=([a-f0-9]{32})", bios)
            if not (compiled and saved):
                raise RuntimeError("The BIOS guest omitted its firmware or saved project evidence.")
            result["offline_compile"] = True
            result["firmware"] = {"bytes": int(compiled[1]), "sha256": compiled[2], "seconds": float(compiled[3])}
            uefi = verify_guest("uefi", args, iso, disk, evidence, temporary)
            result["uefi"] = True
            result["persistence"] = f"PAOS-VM restored id={saved[1]}" in uefi
            if not result["persistence"]:
                raise RuntimeError("The UEFI guest did not restore the same project from the BIOS boot.")
        finally:
            report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(report.read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
