import base64
import binascii
import hashlib
import json
import logging
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

logger = logging.getLogger(__name__)

class EncryptionService:
    def __init__(self, master_key: str | None = None) -> None:
        """
        Initialize encryption service

        Args:
            master_key: Master encryption key (will be generated if not provided)
        """
        self.master_key = master_key or os.getenv("ENCRYPTION_KEY")

        if not self.master_key:
            # Generate a new master key if none provided
            self.master_key = Fernet.generate_key().decode("utf-8")
            logger.warning("Generated new master key. Store this securely!")
            logger.warning(f"Master Key: {self.master_key}")

        self.cipher_suite = Fernet(self.master_key.encode())


    def encrypt_text(self, plaintext: str) -> str:
        """
        Encrypt text data

        Args:
            plaintext: Text to encrypt

        Returns:
            Base64 encoded encrypted data
        """
        try:
            if not plaintext:
                return ""

            # Convert to bytes and encrypt
            encrypted_data = self.cipher_suite.encrypt(plaintext.encode("utf-8"))

            # Return base64 encoded string
            return base64.urlsafe_b64encode(encrypted_data).decode("utf-8")

        except Exception as e:
            logger.error(f"Error encrypting text: {str(e)}")
            raise e


    def decrypt_text(self, encrypted_text: str) -> str:
        """
        Decrypt text data

        Args:
            encrypted_text: Base64 encoded encrypted text

        Returns:
            Decrypted plaintext
        """
        try:
            if not encrypted_text:
                return ""

            # Decode from base64 and decrypt
            encrypted_data = base64.urlsafe_b64decode(encrypted_text.encode("utf-8"))
            decrypted_data = self.cipher_suite.decrypt(encrypted_data)

            return decrypted_data.decode("utf-8")

        except (InvalidToken, binascii.Error) as e:
            logger.error("Invalid encryption token - data may be corrupted")
            raise ValueError("Unable to decrypt data - invalid token") from e
        except Exception as e:
            logger.error(f"Error decrypting text: {str(e)}")
            raise e


    def encrypt_file(self, file_path: str, output_path: str | None = None) -> str:
        """
        Encrypt a file

        Args:
            file_path: Path to file to encrypt
            output_path: Path to encrypted file (optional)

        Returns:
            Path to encrypted file
        """
        try:
            in_path = Path(file_path)
            if not in_path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")

            # Generate output path if not provided
            if output_path is None:
                out_path = in_path.with_suffix(in_path.suffix + ".encrypted")
            else:
                out_path = Path(output_path)

            # Read and encrypt file
            with open(in_path, 'rb') as infile:
                file_data = infile.read()

            encrypted_data = self.cipher_suite.encrypt(file_data)

            # Write encrypted file
            with open(out_path, "wb") as outfile:
                outfile.write(encrypted_data)

            logger.info(f"File encrypted: {in_path} -> {out_path}")
            return str(out_path)

        except Exception as e:
            logger.error(f"Error encrypting file {file_path}: {str(e)}")
            raise e


    def decrypt_file(self, encrypted_file_path: str, output_path: str | None = None) -> str:
        """
        Decrypt a file

        Args:
            encrypted_file_path: Path to encrypted file
            output_file: Path for decrypted file (optional)

        Returns:
            Path to decrypted file
        """
        try:
            in_path = Path(encrypted_file_path)
            if not in_path.exists():
                raise FileNotFoundError(f"Encrypted file not found: {encrypted_file_path}")

            # Generate output path if not provided
            if output_path is None:
                out_path = in_path.with_suffix('')
                if out_path.suffix == '.encrypted':
                    out_path = out_path.with_suffix('')
            else:
                out_path = Path(output_path)

            # Read and decrypt file
            with open(in_path, "rb") as infile:
                encrypted_data = infile.read()

            decrypted_data = self.cipher_suite.decrypt(encrypted_data)

            # Write decrypted file
            with open(out_path, 'wb') as outfile:
                outfile.write(decrypted_data)

            logger.info(f"File decrypted: {in_path} -> {out_path}")
            return str(out_path)

        except Exception as e:
            logger.error(f"Error decrypting file {encrypted_file_path}: {str(e)}")
            raise e


    def hash_password(self, password: str, salt: bytes | None = None) -> tuple[str, str]:
        """
        Hash password with salt

        Args:
            password: Password to hash
            salt: Salt bytes (will be generated if not provided)

        Returns:
            tuple of (hashed_password, salt_base64)
        """
        try:
            if salt is None:
                salt = secrets.token_bytes(32)

            # Use PBKDF2 for password hashing
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=100000
            )

            key = kdf.derive(password.encode("utf-8"))

            # Return base64 encoded hash and salt
            hashed_password = base64.urlsafe_b64encode(key).decode("utf-8")
            salt_b64 = base64.urlsafe_b64encode(salt).decode("utf-8")

            return hashed_password, salt_b64

        except Exception as e:
            logger.error(f"Error hashing password: {str(e)}")
            raise e


    def verify_password(self, password: str, hashed_password: str, salt_b64: str) -> bool:
        """
        Verify password against hash

        Args:
            password: Password to verify
            hashed_password: Base64 encoded hash
            salt_b64: Base64 encoded salt

        Returns:
            True if password matches
        """
        try:
            salt = base64.urlsafe_b64decode(salt_b64.encode("utf-8"))

            # Hash the provided password with the same salt
            test_hash, _ = self.hash_password(password=password, salt=salt)

            return test_hash == hashed_password

        except Exception as e:
            logger.error(f"Error verifying password: {str(e)}")
            return False

    def generate_user_key(self, user_id: int, user_password: str) -> str:
        """
        Generate encryption key specific to a user

        Args:
            user_id: User ID
            user_password: User's password

        Returns:
            Base64 encoded user-specific key
        """
        try:
            # Combine user ID and password for key derivation
            key_material = f"{user_id}:{user_password}:{self.master_key}".encode()

            # Generate salt from user ID (deterministic but unique)
            salt = hashlib.sha256(f"user_{user_id}".encode()).digest()[:16]

            # Derive key
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=100000
            )

            key = kdf.derive(key_material)
            return base64.urlsafe_b64encode(key).decode("utf-8")

        except Exception as e:
            logger.error(f"Error generating user key: {str(e)}")
            raise e


    def encrypt_with_user_key(self, plaintext: str, user_key: str) -> str:
        """
        Encrypt data with user-specific key

        Args:
            plaintext: Text to encrypt
            user_key: User-specific encryption key

        Returns:
            Encrypted text
        """
        try:
            user_cipher = Fernet(user_key.encode())
            encrypted_data = user_cipher.encrypt(plaintext.encode("utf-8"))
            return base64.urlsafe_b64encode(encrypted_data).decode("utf-8")

        except Exception as e:
            logger.error(f"Error encrypting with user key: {str(e)}")
            raise e


    def decrypt_with_user_key(self, encrypted_text: str, user_key: str) -> str:
        """
        Decrypt data with user-specific key

        Args:
            encrypted_text: Encrypted text
            user_key: User-specific encryption key

        Returns:
            Decrypted text
        """
        try:
            user_cipher = Fernet(user_key.encode("utf-8"))
            encrypted_data = base64.urlsafe_b64decode(encrypted_text.encode("utf-8"))
            decrypted_data = user_cipher.decrypt(encrypted_data)
            return decrypted_data.decode('utf-8')

        except Exception as e:
            logger.error(f"Error decrypting with user key: {str(e)}")
            raise e


    def generate_file_encryption_key(self) -> str:
        """
        Generate a new encryption key for file encryption

        Returns:
            Base64 encoded encryption key
        """
        try:
            key = Fernet.generate_key()
            return base64.urlsafe_b64encode(key).decode("utf-8")

        except Exception as e:
            logger.error(f"Error generating file encryption key: {str(e)}")
            raise e


    def secure_delete_file(self, file_path: str, passes: int = 3) -> bool:
        """
        Securely delete a file by overwriting it multiple times

        Args:
            file_path: Path to file to delete
            passes: Number of overwrite passes

        Returns:
            True if successful
        """
        try:
            path = Path(file_path)
            if not path.exists():
                return True

            file_size = path.stat().st_size

            # Overwrite file multiple times
            with open(path, "r+b") as file:
                for _ in range(passes):
                    file.seek(0)
                    file.write(secrets.token_bytes(file_size))
                    file.flush()
                    os.fsync(file.fileno())

            # Finally delete the file
            path.unlink()

            logger.info(f"Securely deleted file: {file_path}")
            return True

        except Exception as e:
            logger.error(f"Error securely deleting file {file_path}: {str(e)}")
            return False


    def create_encrypted_backup(self, data: dict, backup_path: str) -> bool:
        """
        Create encrypted backup of data

        Args:
            data: Dictionary data to backup
            backup_path: Path for backup file

        Returns:
            True if successful
        """
        try:
            # Convert data to JSON
            json_data = json.dumps(data, indent=2, default=str)

            # Encrypt JSON data
            encrypted_data = self.encrypt_text(json_data)

            # Write to backup file
            with open(backup_path, 'w') as backup_file:
                backup_file.write(encrypted_data)

            logger.info(f"Created encrypted backup: {backup_path}")
            return True

        except Exception as e:
            logger.error(f"Error creating encrypted backup: {str(e)}")
            return False


    def restore_encrypted_backup(self, backup_path: str) -> dict:
        """
        Restore data from encrypted backup

        Args:
            backup_path: Path to backup file

        Returns:
            Restored data dictionary
        """
        try:
            # Read encrypted backup
            # open as read file
            with open(backup_path) as backup_file:
                encrypted_data = backup_file.read()

            # Decrypt data
            json_data = self.decrypt_text(encrypted_data)

            # Parse JSON
            data = json.loads(json_data)

            logger.info(f"Restored encrypted backup: {backup_path}")
            return data

        except Exception as e:
            logger.error(f"Error restoring encrypted backup: {str(e)}")
            raise e


    def get_encryption_info(self) -> dict:
        """
        Get information about encryption configuration

        Returns:
            Dictionary with encryption information
        """
        return {
            "encryption_algorithm": "Fernet (AES 128 in CBC mode)",
            "key_derivation": "PBKDF2HMAC with SHA256",
            "iterations": 100000,
            "salt_length": 32,
            "master_key_configured": bool(self.master_key),
            "version": "1.0"
        }


class FileEncryptionService:
    """
    Specialized service for handling file encryption with metadata
    """

    def __init__(self, encryption_service: EncryptionService, storage_path: str = "storage/encrypted"):
        self.encryption_service = encryption_service
        self.storage_path  = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)


    def encrypt_uploaded_file(self, source_path: str, user_id: int, original_filename: str) -> dict:
        """
        Encrypt uploaded file and return metadata

        Args:
            source_path: Path to source file
            user_id: User ID for file organization
            original_filename: Original filename

        Returns:
            Dictionary with encryption metadata
        """
        try:
            src_path = Path(source_path)

            # Create user-specific directory
            user_dir = self.storage_path / f"user_{user_id}"
            user_dir.mkdir(parents=True, exist_ok=True)

            # Generate unique encrypted filename
            file_id = secrets.token_hex(16)
            encrypted_filename = f"{file_id}.enc"
            encrypted_path = user_dir / encrypted_filename

            # Encrypt file
            final_path = self.encryption_service.encrypt_file(
                str(src_path),
                str(encrypted_path)
            )

            # Create metadata
            metadata = {
                "file_id": file_id,
                "encrypted_path": final_path,
                "original_filename": original_filename,
                "user_id": user_id,
                "encrypted_at": datetime.now(UTC).isoformat(),
                "file_size": src_path.stat().st_size
            }

            logger.info(f"Encrypted file for user {user_id}: {original_filename}")
            return metadata

        except Exception as e:
            logger.error(f"Error encrypting uploaded file: {str(e)}")
            raise e


    def decrypt_user_file(self, encrypted_path: str, output_path: str | None = None) -> str:
        """
        Decrypt user file

        Args:
            encrypted_path: Path to encrypted file
            output_path: Output path for decrypted file

        Returns:
            Path to decrypted file
        """
        try:
            return self.encryption_service.decrypt_file(encrypted_path, output_path)

        except Exception as e:
            logger.error(f"Error decrypting user file: {str(e)}")
            raise e

def get_encryption_service() -> EncryptionService:
    """Get encryption service singleton"""
    return EncryptionService()


def get_file_encryption_service() -> FileEncryptionService:
    """Get file encryption service singleton"""
    encryption_svc = get_encryption_service()
    file_encryption_service = FileEncryptionService(encryption_svc)
    return file_encryption_service
