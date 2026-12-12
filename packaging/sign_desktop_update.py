"""Sign a release ZIP with the desktop update key kept outside the repository."""
import argparse
import base64
import hashlib
import os
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from nutaflow_desktop.desktop_update import signature_message
from nutaflow_desktop.updates import version_key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("target", choices=("macOS-arm64", "macOS-x64", "Windows-x64"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("--private-key", required=True, type=Path)
    args = parser.parse_args()
    version_key(args.tag)
    if args.archive.name != f"NutaStack-{args.tag[1:]}-{args.target}.zip":
        parser.error("Archive name does not match the release tag and target")
    key = load_pem_private_key(args.private_key.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        parser.error("Expected an Ed25519 PEM key")
    trusted_key = base64.b64decode(os.environ["NUTASTACK_UPDATE_PUBLIC_KEY"], validate=True)
    if key.public_key().public_bytes_raw() != trusted_key:
        parser.error("Key does not match the public key in the desktop builds")
    with args.archive.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    signature = key.sign(signature_message(args.tag, args.target, checksum))
    args.archive.with_suffix(".zip.sig").write_bytes(base64.b64encode(signature) + b"\n")


if __name__ == "__main__":
    main()
