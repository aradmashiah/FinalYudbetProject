import base64
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.fernet import Fernet


class Protocol:
    # ==========================================
    # ASYMMETRIC ENCRYPTION (RSA - Slow but Secure)
    # ==========================================
    @staticmethod
    def generate_rsa_keypair():
        """Generates a fresh RSA Private/Public key pair for a client."""
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_key = private_key.public_key()

        # Serialize the public key so it can be sent over the network
        pub_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return private_key, pub_bytes

    @staticmethod
    def load_public_key(pem_bytes):
        """Converts received bytes back into a usable RSA Public Key."""
        return serialization.load_pem_public_key(pem_bytes)

    @staticmethod
    def encrypt_rsa(public_key, plaintext_bytes):
        """Encrypts data using an RSA Public Key."""
        return public_key.encrypt(
            plaintext_bytes,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )

    @staticmethod
    def decrypt_rsa(private_key, ciphertext_bytes):
        """Decrypts data using an RSA Private Key."""
        return private_key.decrypt(
            ciphertext_bytes,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )

    # ==========================================
    # SYMMETRIC ENCRYPTION (Fernet - Fast for Data)
    # ==========================================
    @staticmethod
    def encrypt_symmetric(plain_text, cipher_suite):
        """Encrypts TCP/UDP text using the shared Room Key."""
        if not cipher_suite: return b""
        if isinstance(plain_text, str): plain_text = plain_text.encode('utf-8')
        try:
            # We add \n so the TCP receiver knows where the packet ends
            return cipher_suite.encrypt(plain_text) + b"\n"
        except:
            return b""

    @staticmethod
    def decrypt_symmetric(encrypted_bytes, cipher_suite):
        """Decrypts TCP/UDP data safely."""
        if not cipher_suite: return None
        try:
            return cipher_suite.decrypt(encrypted_bytes).decode('utf-8')
        except:
            return None