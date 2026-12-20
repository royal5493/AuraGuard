"""
AuraGuard v2.0 — SQLite Vault, Session, Audit Chain & Challenge Store (Issues #5, #6, #7)
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.crypto_utils import compute_audit_entry_hash, verify_audit_chain

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "auraguard.db"


def utc_now_iso(dt: datetime | None = None) -> str:
    now = dt or datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class VaultStore:
    """Thread-safe SQLite repository backing AuraGuard v2.0."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._closed = False
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def ensure_open(self) -> None:
        """Re-open SQLite connection seamlessly if lifespan restarts on an existing FastAPI app."""
        with self._lock:
            if self._closed:
                self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
                self._closed = False

    def _init_schema(self) -> None:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(schema_sql)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True

    # ------------------------------------------------------------------
    # Device Sessions (Monotonic Seq Replay Guard)
    # ------------------------------------------------------------------

    def get_last_seq(self, session_id: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT last_seq FROM device_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return int(row["last_seq"]) if row else -1

    def upsert_session_seq(self, session_id: str, device_id: str, seq: int) -> None:
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO device_sessions (session_id, device_id, last_seq, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    device_id = excluded.device_id,
                    last_seq = excluded.last_seq,
                    updated_at = excluded.updated_at
                """,
                (session_id, device_id, int(seq), now),
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Encrypted Vault Records (AES-256-GCM Dual-Wrapped DEK)
    # ------------------------------------------------------------------

    def next_record_id(self, seq: int) -> str:
        with self._lock:
            count = self._conn.execute("SELECT COUNT(*) AS cnt FROM vault_records").fetchone()["cnt"]
            num = max(int(count) + 1, int(seq))
            candidate = f"rec-{num:04d}"
            exists = self._conn.execute(
                "SELECT 1 FROM vault_records WHERE record_id = ?",
                (candidate,),
            ).fetchone()
            while exists is not None:
                num += 1
                candidate = f"rec-{num:04d}"
                exists = self._conn.execute(
                    "SELECT 1 FROM vault_records WHERE record_id = ?",
                    (candidate,),
                ).fetchone()
            return candidate

    def save_vault_record(
        self,
        *,
        record_id: str,
        device_id: str,
        session_id: str,
        seq: int,
        nonce_gcm: bytes,
        ciphertext: bytes,
        wrapped_dek_patient: bytes,
        wrapped_dek_emergency: bytes,
        receipt: dict[str, Any],
        sd_jwt_vc: str,
        created_at: str | None = None,
    ) -> None:
        created = created_at or utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO vault_records (
                    record_id, device_id, session_id, seq,
                    nonce_gcm, ciphertext, wrapped_dek_patient, wrapped_dek_emergency,
                    receipt_json, sd_jwt_vc, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    device_id,
                    session_id,
                    int(seq),
                    nonce_gcm,
                    ciphertext,
                    wrapped_dek_patient,
                    wrapped_dek_emergency,
                    json.dumps(receipt, separators=(",", ":"), sort_keys=True),
                    sd_jwt_vc,
                    created,
                ),
            )
            self._conn.commit()

    def get_vault_record(self, record_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM vault_records WHERE record_id = ?",
                (record_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_record(row)

    def list_vault_records(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM vault_records ORDER BY rowid DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [self._row_to_record(r) for r in reversed(rows)]

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> dict[str, Any]:
        receipt = json.loads(row["receipt_json"])
        return {
            "record_id": row["record_id"],
            "device_id": row["device_id"],
            "session_id": row["session_id"],
            "seq": int(row["seq"]),
            "nonce_gcm": bytes(row["nonce_gcm"]),
            "ciphertext": bytes(row["ciphertext"]),
            "wrapped_dek_patient": bytes(row["wrapped_dek_patient"]),
            "wrapped_dek_emergency": bytes(row["wrapped_dek_emergency"]),
            "receipt": receipt,
            "sd_jwt_vc": row["sd_jwt_vc"],
            "created_at": row["created_at"],
        }

    # ------------------------------------------------------------------
    # CERT-In 180d SHA-256 Hash-Chained Audit Log
    # ------------------------------------------------------------------

    def append_audit_entry(
        self,
        *,
        record_id: str,
        actor_role: str,
        action: str,
        reason_code: str,
        ttl_sec: int,
        timestamp_utc: str | None = None,
    ) -> dict[str, Any]:
        ts = timestamp_utc or utc_now_iso()
        with self._lock:
            last = self._conn.execute(
                "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
            ).fetchone()
            prev_hash = str(last["entry_hash"]) if last else ("0" * 64)
            entry_hash = compute_audit_entry_hash(
                prev_hash=prev_hash,
                timestamp_utc=ts,
                record_id=record_id,
                actor_role=actor_role,
                action=action,
                reason_code=reason_code,
                ttl_sec=int(ttl_sec),
            )
            cur = self._conn.execute(
                """
                INSERT INTO audit_log (
                    timestamp_utc, record_id, actor_role, action,
                    reason_code, ttl_sec, prev_hash, entry_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ts, record_id, actor_role, action, reason_code, int(ttl_sec), prev_hash, entry_hash),
            )
            self._conn.commit()
            return {
                "id": int(cur.lastrowid),
                "timestamp_utc": ts,
                "record_id": record_id,
                "actor_role": actor_role,
                "action": action,
                "reason_code": reason_code,
                "ttl_sec": int(ttl_sec),
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
            }

    def list_audit_entries(self) -> tuple[list[dict[str, Any]], bool]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM audit_log ORDER BY id ASC").fetchall()
            entries = [
                {
                    "id": int(r["id"]),
                    "timestamp_utc": r["timestamp_utc"],
                    "record_id": r["record_id"],
                    "actor_role": r["actor_role"],
                    "action": r["action"],
                    "reason_code": r["reason_code"],
                    "ttl_sec": int(r["ttl_sec"]),
                    "prev_hash": r["prev_hash"],
                    "entry_hash": r["entry_hash"],
                }
                for r in rows
            ]
            return entries, verify_audit_chain(entries)

    # ------------------------------------------------------------------
    # Single-Use 60s Challenge Nonces (RFC 9901 kb+jwt Replay Guard)
    # ------------------------------------------------------------------

    def create_challenge(self, nonce: str, aud: str, ttl_seconds: int = 60) -> dict[str, Any]:
        expires = utc_now_iso(datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO challenges (nonce, aud, expires_at_utc, used)
                VALUES (?, ?, ?, 0)
                """,
                (nonce, aud, expires),
            )
            self._conn.commit()
        return {"nonce": nonce, "aud": aud, "expires_at_utc": expires}

    def consume_challenge(self, nonce: str, expected_aud: str) -> bool:
        """
        Atomically validate and consume a single-use challenge nonce.
        Returns True only if nonce exists, aud matches, is unexpired, and used == 0.
        """
        now = datetime.now(timezone.utc)
        with self._lock:
            row = self._conn.execute(
                "SELECT aud, expires_at_utc, used FROM challenges WHERE nonce = ?",
                (nonce,),
            ).fetchone()
            if row is None:
                return False
            if int(row["used"]) != 0 or row["aud"] != expected_aud:
                return False
            if parse_utc_iso(row["expires_at_utc"]) < now:
                return False
            cur = self._conn.execute(
                "UPDATE challenges SET used = 1 WHERE nonce = ? AND used = 0",
                (nonce,),
            )
            self._conn.commit()
            return cur.rowcount == 1

    # ------------------------------------------------------------------
    # GENISYS '27 Agentic SOC Investigations Store
    # ------------------------------------------------------------------

    def save_soc_investigation(self, case_dict: dict[str, Any]) -> None:
        raw = json.dumps(case_dict, separators=(",", ":"), sort_keys=True)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO soc_investigations (
                    case_id, scenario_id, status, case_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(case_id) DO UPDATE SET
                    status = excluded.status,
                    case_json = excluded.case_json,
                    updated_at = excluded.updated_at
                """,
                (
                    case_dict["case_id"],
                    case_dict["scenario_id"],
                    case_dict["status"],
                    raw,
                    case_dict["created_at_utc"],
                    case_dict["updated_at_utc"],
                ),
            )
            self._conn.commit()

    def get_soc_investigation(self, case_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT case_json FROM soc_investigations WHERE case_id = ?",
                (case_id,),
            ).fetchone()
            return json.loads(row["case_json"]) if row else None

    def list_soc_investigations(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT case_json FROM soc_investigations ORDER BY rowid DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [json.loads(r["case_json"]) for r in rows]

    def claim_soc_investigation_for_decision(self, case_id: str) -> tuple[str, dict[str, Any] | None]:
        """
        Atomically transition a case from AWAITING_HUMAN_APPROVAL -> INVESTIGATING via SQLite CAS
        to eliminate TOCTOU races on concurrent HITL approval requests.
        Returns ("NOT_FOUND" | "CONFLICT" | "CLAIMED", case_dict_or_none).
        """
        now = utc_now_iso()
        with self._lock:
            row = self._conn.execute(
                "SELECT status, case_json FROM soc_investigations WHERE case_id = ?",
                (case_id,),
            ).fetchone()
            if row is None:
                return "NOT_FOUND", None
            existing = json.loads(row["case_json"])
            if row["status"] != "AWAITING_HUMAN_APPROVAL":
                return "CONFLICT", existing
            cur = self._conn.execute(
                """
                UPDATE soc_investigations
                SET status = 'INVESTIGATING', updated_at = ?
                WHERE case_id = ? AND status = 'AWAITING_HUMAN_APPROVAL'
                """,
                (now, case_id),
            )
            self._conn.commit()
            if cur.rowcount != 1:
                latest = self._conn.execute(
                    "SELECT case_json FROM soc_investigations WHERE case_id = ?",
                    (case_id,),
                ).fetchone()
                return "CONFLICT", (json.loads(latest["case_json"]) if latest else existing)
            return "CLAIMED", existing

    def finalize_soc_decision_with_audit(
        self,
        *,
        case_dict: dict[str, Any],
        actor_role: str,
        action: str,
        reason_code: str,
    ) -> tuple[dict[str, Any], bool]:
        """Atomically append the audit entry and persist finalized SOC case in one transaction."""
        ts = utc_now_iso()
        with self._lock:
            last = self._conn.execute(
                "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
            ).fetchone()
            prev_hash = str(last["entry_hash"]) if last else ("0" * 64)
            entry_hash = compute_audit_entry_hash(
                prev_hash=prev_hash,
                timestamp_utc=ts,
                record_id=case_dict["case_id"],
                actor_role=actor_role,
                action=action,
                reason_code=reason_code,
                ttl_sec=0,
            )
            cur = self._conn.execute(
                """
                INSERT INTO audit_log (
                    timestamp_utc, record_id, actor_role, action,
                    reason_code, ttl_sec, prev_hash, entry_hash
                ) VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (ts, case_dict["case_id"], actor_role, action, reason_code, prev_hash, entry_hash),
            )
            audit_id = int(cur.lastrowid)
            case_dict.setdefault("audit_entry_ids", []).append(audit_id)
            raw = json.dumps(case_dict, separators=(",", ":"), sort_keys=True)
            self._conn.execute(
                """
                UPDATE soc_investigations
                SET status = ?, case_json = ?, updated_at = ?
                WHERE case_id = ?
                """,
                (case_dict["status"], raw, case_dict["updated_at_utc"], case_dict["case_id"]),
            )
            audit_rows = self._conn.execute("SELECT * FROM audit_log ORDER BY id ASC").fetchall()
            self._conn.commit()
            entries = [
                {
                    "id": int(r["id"]),
                    "timestamp_utc": r["timestamp_utc"],
                    "record_id": r["record_id"],
                    "actor_role": r["actor_role"],
                    "action": r["action"],
                    "reason_code": r["reason_code"],
                    "ttl_sec": int(r["ttl_sec"]),
                    "prev_hash": r["prev_hash"],
                    "entry_hash": r["entry_hash"],
                }
                for r in audit_rows
            ]
            return {
                "id": audit_id,
                "timestamp_utc": ts,
                "record_id": case_dict["case_id"],
                "actor_role": actor_role,
                "action": action,
                "reason_code": reason_code,
                "ttl_sec": 0,
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
            }, verify_audit_chain(entries)

    def restore_soc_investigation_status(self, case_dict: dict[str, Any]) -> None:
        """Restore prior status/case_json if mid-decision processing raises before commit."""
        raw = json.dumps(case_dict, separators=(",", ":"), sort_keys=True)
        with self._lock:
            self._conn.execute(
                "UPDATE soc_investigations SET status = ?, case_json = ?, updated_at = ? WHERE case_id = ?",
                (case_dict["status"], raw, case_dict["updated_at_utc"], case_dict["case_id"]),
            )
            self._conn.commit()
