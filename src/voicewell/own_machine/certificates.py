import ssl
from collections.abc import Collection
from datetime import timedelta
from ipaddress import ip_address
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from voicewell.own_machine.network import HOME_NETWORKS
from voicewell.own_machine.private_files import kept, private_folder, write_privately
from voicewell.shared.clock import Clock

__all__ = ["Certificates"]

_AUTHORITY_LASTS = timedelta(days=3650)
_LASTS = timedelta(days=397)
_REMADE_BEFORE = timedelta(days=30)
_PHONES_CLOCKS_DIFFER = timedelta(days=1)
_VOUCHES_FOR_NO_NAME = x509.DNSName("invalid")
_VOUCHES_FOR = (*map(x509.IPAddress, HOME_NETWORKS), _VOUCHES_FOR_NO_NAME)


class Certificates:
    def __init__(self, folder: Path, clock: Clock) -> None:
        folder = private_folder(folder)
        self._clock = clock
        self._file = folder / "this-machine.pem"
        self._key = _read_key(kept(folder / "authority-key.pem", _new_key))
        self._authority = x509.load_pem_x509_certificate(kept(folder / "authority.pem", self._new_authority))
        self.serves = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        self._served = self._loaded() if self._file.exists() else None

    @property
    def authority(self) -> bytes:
        return self._authority.public_bytes(serialization.Encoding.DER)

    def serve(self, addresses: Collection[str]) -> None:
        if self._served is None or not self._still_good(self._served, addresses):
            write_privately(self._file, self._new_certificate(addresses))
            self._served = self._loaded()

    def _loaded(self) -> x509.Certificate:
        self.serves.load_cert_chain(self._file)
        return x509.load_pem_x509_certificate(self._file.read_bytes())

    def _still_good(self, served: x509.Certificate, addresses: Collection[str]) -> bool:
        names = served.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        return (
            set(names.get_values_for_type(x509.IPAddress)) == {ip_address(address) for address in addresses}
            and served.issuer == self._authority.subject
            and served.not_valid_after_utc > self._clock.now() + _REMADE_BEFORE
        )

    def _new_authority(self) -> bytes:
        public = self._key.public_key()
        itself = x509.SubjectKeyIdentifier.from_public_key(public)
        name = _named(f"Voicewell at home, {itself.digest.hex()[:8]}")
        made = (
            self._beginning(name, _AUTHORITY_LASTS)
            .issuer_name(name)
            .public_key(public)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_may(sign_certificates=True), critical=True)
            .add_extension(x509.NameConstraints(_VOUCHES_FOR, None), critical=True)
            .add_extension(itself, critical=False)
            .sign(self._key, hashes.SHA256())
        )
        return made.public_bytes(serialization.Encoding.PEM)

    def _new_certificate(self, addresses: Collection[str]) -> bytes:
        new = _new_key()
        public = _read_key(new).public_key()
        made = (
            self._beginning(_named("Voicewell at home"), _LASTS)
            .issuer_name(self._authority.subject)
            .public_key(public)
            .add_extension(
                x509.SubjectAlternativeName([x509.IPAddress(ip_address(address)) for address in addresses]),
                critical=False,
            )
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(_may(sign_certificates=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self._key.public_key()), critical=False)
            .sign(self._key, hashes.SHA256())
        )
        return made.public_bytes(serialization.Encoding.PEM) + new

    def _beginning(self, subject: x509.Name, lasts: timedelta) -> x509.CertificateBuilder:
        now = self._clock.now()
        return (
            x509.CertificateBuilder()
            .subject_name(subject)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - _PHONES_CLOCKS_DIFFER)
            .not_valid_after(now + lasts)
        )


def _named(name: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])


def _may(*, sign_certificates: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=not sign_certificates,
        key_cert_sign=sign_certificates,
        crl_sign=sign_certificates,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        encipher_only=False,
        decipher_only=False,
    )


def _new_key() -> bytes:
    return ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )


def _read_key(pem: bytes) -> ec.EllipticCurvePrivateKey:
    key = serialization.load_pem_private_key(pem, password=None)
    assert isinstance(key, ec.EllipticCurvePrivateKey), "Voicewell made another kind of key than it reads"
    return key
