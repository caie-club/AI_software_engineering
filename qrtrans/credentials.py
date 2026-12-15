"""从 Windows 凭据管理器读取本机 MySQL 凭据。"""
from __future__ import annotations

import keyring

from .protocol import QrTransferError

SERVICE_NAME = "sql-opt-local-mysql"


def read_mysql_credentials() -> tuple[str, str]:
    """读取预置凭据；缺失、为空或读取异常统一映射为 CREDENTIAL_NOT_FOUND。"""
    try:
        credential = keyring.get_credential(SERVICE_NAME, None)
    except Exception:
        raise QrTransferError("CREDENTIAL_NOT_FOUND") from None

    if credential is None:
        raise QrTransferError("CREDENTIAL_NOT_FOUND")

    username = getattr(credential, "username", None)
    password = getattr(credential, "password", None)
    if (
        not isinstance(username, str)
        or not username.strip()
        or not isinstance(password, str)
        or password == ""
    ):
        raise QrTransferError("CREDENTIAL_NOT_FOUND")
    return username, password
