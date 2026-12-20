#!/usr/bin/env python3
"""Sealed-box envelopes for SlipCode.

A prompt is sealed to the runner's public key before it leaves the browser.
The transcript is sealed to the user's public key before it leaves the runner.
Neither side needs the other's private key, and the sender stays anonymous.

Keys are raw X25519 public keys, 32 bytes, base64 in a text file. Keygen can
write the private half to a file or copy it straight to the clipboard.
Payloads are libsodium sealed boxes: 48 bytes of overhead, authenticated.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import os
import shutil
import subprocess
import sys
from pathlib import Path

from nacl.exceptions import CryptoError
from nacl.public import PrivateKey, PublicKey, SealedBox

KEY_BYTES = 32
SEAL_BYTES = 48
MAX_PAYLOAD = 64 * 1024 * 1024


class SealError(Exception):
    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise SealError(f"{path}: {exc.strerror}", code=1) from exc


def _b64decode(data: bytes, path: Path) -> bytes:
    try:
        return base64.b64decode(b"".join(data.split()), validate=True)
    except (binascii.Error, ValueError):
        raise SealError(f"{path}: not base64") from None


def _key(path: Path) -> bytes:
    raw = _b64decode(_read(path), path)
    if len(raw) != KEY_BYTES:
        raise SealError(f"{path}: expected {KEY_BYTES} bytes, got {len(raw)}")
    return raw


def _payload(path: Path, base64_input: bool) -> bytes:
    data = _read(path)
    if base64_input:
        data = _b64decode(data, path)
    if len(data) > MAX_PAYLOAD:
        raise SealError(f"{path}: payload over {MAX_PAYLOAD} bytes")
    return data


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise SealError(f"{path}: {exc.strerror}", code=1) from exc


def _absent(path: Path, force: bool) -> None:
    if path.exists() and not force:
        raise SealError(f"{path}: exists (use --force to overwrite)")


def _clipboard_command() -> list[str] | None:
    if sys.platform == "win32":
        return ["clip"]
    if sys.platform == "darwin":
        return ["pbcopy"]
    candidates = (
        ("wl-copy", []),
        ("xclip", ["-selection", "clipboard"]),
        ("xsel", ["--clipboard", "--input"]),
        # WSL can reach the Windows clipboard through clip.exe.
        ("clip.exe", []),
    )
    for name, args in candidates:
        if shutil.which(name):
            return [name, *args]
    return None


def _copy_to_clipboard(text: str) -> bool:
    command = _clipboard_command()
    if command is None:
        return False
    try:
        subprocess.run(
            command,
            input=text.encode("ascii"),
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def cmd_keygen(args: argparse.Namespace) -> int:
    public_path = Path(args.public)
    private_path = Path(args.private) if args.private else None
    _absent(public_path, args.force)
    if private_path is not None:
        _absent(private_path, args.force)
    private = PrivateKey.generate()
    private_b64 = base64.b64encode(private.encode())
    public_b64 = base64.b64encode(private.public_key.encode())
    _write(public_path, public_b64 + b"\n")
    if args.clipboard:
        if _copy_to_clipboard(private_b64.decode("ascii")):
            print(f"public  {public_path}")
            print("private copied to clipboard, not written to disk; clear it after pasting")
            return 0
        print("clipboard copy failed; copy the private key below", file=sys.stderr)
        print(private_b64.decode("ascii"))
        print(f"public  {public_path}")
        return 0
    if private_path is None:
        raise SealError("missing private key path")
    _write(private_path, private_b64 + b"\n")
    if os.name == "posix":
        os.chmod(private_path, 0o600)
    print(f"private {private_path}")
    print(f"public  {public_path}")
    return 0


def cmd_seal(args: argparse.Namespace) -> int:
    public = PublicKey(_key(Path(args.key)))
    payload = _payload(Path(args.infile), base64_input=False)
    sealed = SealedBox(public).encrypt(payload)
    if args.base64:
        _write(Path(args.out), base64.b64encode(sealed) + b"\n")
    else:
        _write(Path(args.out), sealed)
    return 0


def cmd_open(args: argparse.Namespace) -> int:
    private = PrivateKey(_key(Path(args.key)))
    sealed = _payload(Path(args.infile), base64_input=args.base64)
    if len(sealed) < SEAL_BYTES:
        raise SealError(f"{args.infile}: shorter than a sealed box")
    try:
        payload = SealedBox(private).decrypt(sealed)
    except CryptoError:
        raise SealError("authentication failed", code=3) from None
    _write(Path(args.out), payload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="slipcode_seal.py", description="Sealed-box envelopes for SlipCode.")
    sub = parser.add_subparsers(dest="command", required=True)

    keygen = sub.add_parser("keygen", help="generate an X25519 keypair")
    output = keygen.add_mutually_exclusive_group(required=True)
    output.add_argument("--private", help="private key output path")
    output.add_argument(
        "--clipboard",
        action="store_true",
        help="copy the private key to the clipboard instead of writing it",
    )
    keygen.add_argument("--public", required=True, help="public key output path")
    keygen.add_argument("--force", action="store_true", help="overwrite existing keys")
    keygen.set_defaults(func=cmd_keygen)

    seal_cmd = sub.add_parser("seal", help="encrypt a file to a public key")
    seal_cmd.add_argument("--key", required=True, help="public key file")
    seal_cmd.add_argument("--in", dest="infile", required=True, help="plaintext input")
    seal_cmd.add_argument("--out", required=True, help="sealed output")
    seal_cmd.add_argument("--base64", action="store_true", help="write base64 text instead of binary")
    seal_cmd.set_defaults(func=cmd_seal)

    open_cmd = sub.add_parser("open", help="decrypt a file with a private key")
    open_cmd.add_argument("--key", required=True, help="private key file")
    open_cmd.add_argument("--in", dest="infile", required=True, help="sealed input")
    open_cmd.add_argument("--out", required=True, help="plaintext output")
    open_cmd.add_argument("--base64", action="store_true", help="read base64 text instead of binary")
    open_cmd.set_defaults(func=cmd_open)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except SealError as exc:
        print(f"seal: {exc}", file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    raise SystemExit(main())
