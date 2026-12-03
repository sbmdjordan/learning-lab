"""Generate VAPID key pair for Web Push notifications.

Run once, then add the output to your .env file (and Railway env vars).
"""

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
import base64


def generate():
    private_key = ec.generate_private_key(ec.SECP256R1())

    # Raw private key bytes -> URL-safe base64
    private_bytes = private_key.private_numbers().private_value.to_bytes(32, "big")
    private_b64 = base64.urlsafe_b64encode(private_bytes).decode().rstrip("=")

    # Raw public key (uncompressed point) -> URL-safe base64
    public_bytes = private_key.public_key().public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )
    public_b64 = base64.urlsafe_b64encode(public_bytes).decode().rstrip("=")

    print("Add these to your .env file and Railway environment variables:\n")
    print(f"VAPID_PRIVATE_KEY={private_b64}")
    print(f"VAPID_PUBLIC_KEY={public_b64}")


if __name__ == "__main__":
    generate()
