"""
Bud_Genius - Autonomous Communications Daemon Subsystem
Handles queued SMTP outbound transmissions and IMAP inbound telemetry monitoring.
"""

from __future__ import annotations

import email
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import imaplib
import json
import os
import re
import smtplib
import ssl
import sys
import threading
import time
from typing import List, Optional

_COMMS_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _COMMS_ROOT_DIR not in sys.path:
    sys.path.insert(0, _COMMS_ROOT_DIR)

try:
    import schedule
    SCHEDULE_AVAILABLE = True
except ImportError:
    schedule = None  # type: ignore[assignment]
    SCHEDULE_AVAILABLE = False

# Fail-closed security & Hard-Rail imports
from Bud_Genius_Engine.hard_rail_kernel import assert_target_not_protected
from Bud_Genius_Engine.runtime_security_shields import (
    assert_path_not_secret_or_restricted,
    decode_and_sanitize_email_header,
    enforce_owner_only_file_permissions,
    get_budgenius_logger,
    resolve_budgenius_appdata_root,
    scrub_sensitive_egress,
)
from Bud_Genius_Engine.untrusted_ingress_guard import inspect_and_frame_untrusted_input

_COMMS_LOGGER = get_budgenius_logger("comms_daemon")

try:
    from Bud_Genius_Engine.sqlite_state_store import SQLITE_STATE_STORE
except ImportError as _sq_err:
    _COMMS_LOGGER.warning("SQLITE_STATE_STORE unavailable in comms_daemon: %s", _sq_err)
    SQLITE_STATE_STORE = None  # type: ignore[assignment]

_APPDATA_ROOT = resolve_budgenius_appdata_root()
DEFAULT_QUEUE_DIR = os.path.join(_APPDATA_ROOT, "payload_queue")
DEFAULT_LOG_FILE = os.path.join(_APPDATA_ROOT, "logs", "comms_execution.log")
STOP_SIGNAL_FILE = os.path.join(_APPDATA_ROOT, "comms_daemon_stop.signal")

_CREDENTIAL_PLACEHOLDERS = (
    "your_email", "your_app_password", "your_smtp", "example.com", "changeme", "placeholder", "here"
)


def _load_env_map() -> dict:
    """Loads key/value settings from <AppData>/BudGenius/.env and workspace .env cleanly."""
    merged = {}
    for candidate in (os.path.join(_COMMS_ROOT_DIR, ".env"), os.path.join(_APPDATA_ROOT, ".env")):
        if os.path.isfile(candidate):
            try:
                with open(candidate, "r", encoding="utf-8", errors="ignore") as ef:
                    for raw_line in ef:
                        line = raw_line.strip()
                        if not line or line.startswith("#") or "=" not in line:
                            continue
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip("\"'")
                        if k:
                            merged[k] = v
            except OSError as exc:
                _COMMS_LOGGER.warning("Could not read env file %s: %s", candidate, exc)
    return merged


def _resolve_comms_setting(key: str, default: str = "", reject_placeholder: bool = False) -> str:
    env_val = os.environ.get(key, "").strip()
    val = env_val or _load_env_map().get(key, "").strip() or default
    if reject_placeholder:
        low = val.lower()
        if not val or any(ph in low for ph in _CREDENTIAL_PLACEHOLDERS):
            return ""
    return val


def save_comms_credentials(
    email_address: str,
    app_password: str,
    smtp_server: str = "smtp.gmail.com",
    imap_server: str = "imap.gmail.com",
    smtp_port: int = 465,
) -> bool:
    """Persists BUD_EMAIL / BUD_SMTP_PASSWORD cleanly into workspace and AppData .env files."""
    updates = {
        "BUD_EMAIL": (email_address or "").strip(),
        "BUD_SMTP_PASSWORD": (app_password or "").replace(" ", "").strip(),
        "BUD_SMTP_SERVER": (smtp_server or "smtp.gmail.com").strip(),
        "BUD_IMAP_SERVER": (imap_server or "imap.gmail.com").strip(),
        "BUD_SMTP_PORT": str(int(smtp_port or 465)),
    }
    for k, v in updates.items():
        if v:
            os.environ[k] = v
    wrote_any = False
    for path in (os.path.join(_COMMS_ROOT_DIR, ".env"), os.path.join(_APPDATA_ROOT, ".env")):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            lines = []
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    for ln in f:
                        key_prefix = ln.split("=", 1)[0].strip() if "=" in ln else ""
                        if key_prefix not in updates:
                            lines.append(ln)
            for k, v in updates.items():
                if v:
                    lines.append(f"{k}={v}\n")
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(lines)
            enforce_owner_only_file_permissions(path)
            wrote_any = True
        except OSError as exc:
            _COMMS_LOGGER.warning("Failed writing comms credentials to %s: %s", path, exc)
    return wrote_any


class CommsConfig:
    SMTP_SERVER: str = _resolve_comms_setting("BUD_SMTP_SERVER", "smtp.gmail.com")
    IMAP_SERVER: str = _resolve_comms_setting("BUD_IMAP_SERVER", "imap.gmail.com")
    PORT: int = int(_resolve_comms_setting("BUD_SMTP_PORT", "465") or 465)
    EMAIL: str = _resolve_comms_setting("BUD_EMAIL", "", reject_placeholder=True) or _resolve_comms_setting("BUD_SMTP_USER", "", reject_placeholder=True)
    APP_PASSWORD: str = _resolve_comms_setting("BUD_SMTP_PASSWORD", "", reject_placeholder=True).replace(" ", "")
    QUEUE_DIR: str = _resolve_comms_setting("BUD_QUEUE_DIR", DEFAULT_QUEUE_DIR)
    LOG_FILE: str = _resolve_comms_setting("BUD_LOG_FILE", DEFAULT_LOG_FILE)
    STOP_SIGNAL_FILE: str = STOP_SIGNAL_FILE
    MONITORED_DOMAINS: List[str] = [
        "samsung.com", "byd.com", "motorola.com", "garmin.com", "bosch.com", "zf.com", "magna.com"
    ]


class AutonomousCommsDaemon:
    def __init__(self, config=CommsConfig):
        self.config = config
        self.smtp_server = _resolve_comms_setting("BUD_SMTP_SERVER", getattr(config, "SMTP_SERVER", "smtp.gmail.com"))
        self.imap_server = _resolve_comms_setting("BUD_IMAP_SERVER", getattr(config, "IMAP_SERVER", "imap.gmail.com"))
        self.port = int(_resolve_comms_setting("BUD_SMTP_PORT", str(getattr(config, "PORT", 465))) or 465)
        self.email = _resolve_comms_setting("BUD_EMAIL", getattr(config, "EMAIL", ""), reject_placeholder=True) or _resolve_comms_setting("BUD_SMTP_USER", "", reject_placeholder=True)
        self.password = _resolve_comms_setting("BUD_SMTP_PASSWORD", getattr(config, "APP_PASSWORD", ""), reject_placeholder=True).replace(" ", "")
        self.queue_dir = getattr(config, "QUEUE_DIR", None) or _resolve_comms_setting("BUD_QUEUE_DIR", DEFAULT_QUEUE_DIR)
        self.log_file = getattr(config, "LOG_FILE", None) or _resolve_comms_setting("BUD_LOG_FILE", DEFAULT_LOG_FILE)
        self.stop_signal_file = getattr(config, "STOP_SIGNAL_FILE", STOP_SIGNAL_FILE)
        self.monitored_domains = list(getattr(config, "MONITORED_DOMAINS", CommsConfig.MONITORED_DOMAINS))

        os.makedirs(self.queue_dir, exist_ok=True)
        log_dir = os.path.dirname(os.path.abspath(self.log_file))
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

    def _should_stop(self, stop_event: Optional[threading.Event] = None) -> bool:
        if stop_event is not None and stop_event.is_set():
            return True
        return bool(self.stop_signal_file and os.path.exists(self.stop_signal_file))

    def _connect_and_login_smtp(self, context: ssl.SSLContext):
        """Connects via SMTP_SSL (port 465) and falls back to STARTTLS (587) strictly on
        transport/socket/TLS errors—NEVER on SMTPAuthenticationError."""
        try:
            server = smtplib.SMTP_SSL(self.smtp_server, self.port, context=context, timeout=20)
            server.login(self.email, self.password)
            return server
        except smtplib.SMTPAuthenticationError:
            raise
        except (OSError, smtplib.SMTPConnectError, ssl.SSLError) as conn_err:
            _COMMS_LOGGER.info("SMTP_SSL:%s transport fallback to STARTTLS:587 (%s)", self.port, conn_err)
            server = smtplib.SMTP(self.smtp_server, 587, timeout=20)
            try:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(self.email, self.password)
                return server
            except Exception:
                try:
                    server.quit()
                except Exception:
                    pass
                raise

    def log_event(self, event_string: str):
        safe_event, _ = scrub_sensitive_egress(str(event_string))
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
        log_line = f"[{timestamp}] {safe_event}\n"
        _COMMS_LOGGER.info("%s", safe_event)
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(log_line)
        except OSError as exc:
            _COMMS_LOGGER.warning("Could not append to %s: %s", self.log_file, exc)
        if SQLITE_STATE_STORE is not None:
            try:
                ev_type = safe_event.split(":", 1)[0].strip()[:40] if ":" in safe_event else "INFO"
                SQLITE_STATE_STORE.log_comms_event(ev_type, safe_event)
                SQLITE_STATE_STORE.set_runtime_state("comms", "last_event", {
                    "event": safe_event,
                    "timestamp": timestamp,
                    "pid": os.getpid(),
                })
            except Exception as sq_exc:
                _COMMS_LOGGER.warning("SQLite comms event persistence error: %s", sq_exc)
        print(f"[COMMS DAEMON] {log_line.strip()}")

    def enqueue_payload(self, subject: str, targets: List[str], body: str, attachments: Optional[List[str]] = None) -> str:
        safe_att_list = list(attachments or [])
        for doc in safe_att_list:
            if doc:
                assert_target_not_protected(doc)
                assert_path_not_secret_or_restricted(doc, mode="read")

        safe_subject, _ = scrub_sensitive_egress(decode_and_sanitize_email_header(subject, max_len=300))
        safe_body, _ = scrub_sensitive_egress(body)

        if SQLITE_STATE_STORE is not None:
            payload_id = SQLITE_STATE_STORE.enqueue_comms_outbox(
                subject=safe_subject,
                targets=list(targets or []),
                body=safe_body,
                attachments=safe_att_list,
            )
            self.log_event(f"ENQUEUED (SQLITE_OUTBOX): '{safe_subject}' for {len(targets)} recipient(s) ({payload_id})")
            return f"sqlite://comms_outbox/{payload_id}"

        payload = {
            "subject": safe_subject,
            "targets": targets,
            "body": safe_body,
            "attachments": safe_att_list,
            "created_at": time.strftime('%Y-%m-%d %H:%M:%S')
        }
        filename = f"payload_{int(time.time() * 1000)}.json"
        filepath = os.path.join(self.queue_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        self.log_event(f"ENQUEUED: '{safe_subject}' for {len(targets)} recipient(s) ({filename})")
        return filepath

    def _ingest_legacy_json_queue_into_sqlite(self) -> int:
        """Atomically imports any legacy drop-in JSON queue payloads into SQLite `comms_outbox` with SEC-02/05 guards."""
        if SQLITE_STATE_STORE is None or not os.path.exists(self.queue_dir):
            return 0
        imported = 0
        for filename in sorted(f for f in os.listdir(self.queue_dir) if f.endswith(".json")):
            filepath = os.path.join(self.queue_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    payload = json.load(f)
                if not isinstance(payload, dict):
                    continue
                attachments = list(payload.get("attachments") or [])
                for doc in attachments:
                    if doc:
                        assert_target_not_protected(doc)
                        assert_path_not_secret_or_restricted(doc, mode="read")
                safe_subj, _ = scrub_sensitive_egress(
                    decode_and_sanitize_email_header(str(payload.get("subject", "Automated Dispatch")), max_len=300)
                )
                safe_body, _ = scrub_sensitive_egress(str(payload.get("body", "")))
                SQLITE_STATE_STORE.enqueue_comms_outbox(
                    subject=safe_subj,
                    targets=list(payload.get("targets") or []),
                    body=safe_body,
                    attachments=attachments,
                    payload_id=os.path.splitext(filename)[0],
                )
                os.remove(filepath)
                imported += 1
            except Exception as exc:
                self.log_event(f"OUTBOX INGEST ERROR ({filename}): {exc}")
        return imported

    def process_outbound_queue(self) -> List[str]:
        results: List[str] = []

        # Phase 3 GEAR: Primary transactional SQLite WAL outbox path
        if SQLITE_STATE_STORE is not None:
            self._ingest_legacy_json_queue_into_sqlite()
            pending_rows = SQLITE_STATE_STORE.list_comms_outbox(status="PENDING", limit=1)
            if not pending_rows:
                return results
            if not self.email or not self.password:
                msg = "SMTP SKIPPED: Credentials not configured in environment (BUD_EMAIL / BUD_SMTP_PASSWORD)."
                self.log_event(msg)
                return [msg]

            claimed_jobs = SQLITE_STATE_STORE.claim_pending_comms_outbox(limit=25)
            context = ssl.create_default_context()
            for job in claimed_jobs:
                pid = job["payload_id"]
                targets = list(job.get("targets") or [])
                subject, _ = scrub_sensitive_egress(
                    decode_and_sanitize_email_header(job.get("subject", "Automated Dispatch"), max_len=300)
                )
                body, _ = scrub_sensitive_egress(job.get("body", ""))
                attachments = list(job.get("attachments") or [])
                remaining_targets = list(targets)
                server = None
                try:
                    safe_attachments = []
                    for doc in attachments:
                        if not doc or not os.path.isfile(doc):
                            continue
                        assert_target_not_protected(doc)
                        assert_path_not_secret_or_restricted(doc, mode="read")
                        safe_attachments.append(doc)

                    server = self._connect_and_login_smtp(context)

                    for target in list(targets):
                        msg = MIMEMultipart("mixed")
                        msg["Subject"] = subject
                        msg["From"] = self.email
                        msg["To"] = target
                        msg.attach(MIMEText(body, "plain"))
                        for doc in safe_attachments:
                            with open(doc, "rb") as df:
                                part = MIMEApplication(df.read(), Name=os.path.basename(doc))
                            part["Content-Disposition"] = f'attachment; filename="{os.path.basename(doc)}"'
                            msg.attach(part)
                        server.sendmail(self.email, target, msg.as_string())
                        remaining_targets.remove(target)
                        msg_log = f"DISPATCHED: {subject} -> {target}"
                        self.log_event(msg_log)
                        results.append(msg_log)
                        time.sleep(2)

                    SQLITE_STATE_STORE.update_comms_outbox_status(pid, "SENT", remaining_targets=[])
                except smtplib.SMTPAuthenticationError as auth_err:
                    err_log = f"SMTP AUTH ERROR processing {pid}: {auth_err}"
                    self.log_event(err_log)
                    results.append(err_log)
                    SQLITE_STATE_STORE.update_comms_outbox_status(
                        pid, "FAILED", remaining_targets=remaining_targets, last_error=str(auth_err)
                    )
                except Exception as e:
                    err_log = f"SMTP ERROR processing {pid}: {e}"
                    self.log_event(err_log)
                    results.append(err_log)
                    next_status = "PENDING" if remaining_targets and job.get("attempts", 1) < 3 else "FAILED"
                    SQLITE_STATE_STORE.update_comms_outbox_status(
                        pid,
                        next_status,
                        remaining_targets=remaining_targets,
                        last_error=str(e),
                    )
                finally:
                    if server is not None:
                        try:
                            server.quit()
                        except Exception:
                            pass
            return results

        # Standalone file-queue fallback when SQLITE_STATE_STORE is explicitly disabled/mocked None
        if not os.path.exists(self.queue_dir):
            return results

        queue_files = [f for f in os.listdir(self.queue_dir) if f.endswith(".json")]
        if not queue_files:
            return results
        if not self.email or not self.password:
            msg = "SMTP SKIPPED: Credentials not configured in environment (BUD_EMAIL / BUD_SMTP_PASSWORD)."
            self.log_event(msg)
            return [msg]

        context = ssl.create_default_context()
        for filename in queue_files:
            filepath = os.path.join(self.queue_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    payload = json.load(f)

                targets = payload.get("targets", [])
                subject, _ = scrub_sensitive_egress(
                    decode_and_sanitize_email_header(payload.get("subject", "Automated Dispatch"), max_len=300)
                )
                body, _ = scrub_sensitive_egress(payload.get("body", ""))
                attachments = payload.get("attachments", [])

                server = None
                try:
                    safe_attachments = []
                    for doc in attachments:
                        if not doc or not os.path.isfile(doc):
                            continue
                        assert_target_not_protected(doc)
                        assert_path_not_secret_or_restricted(doc, mode="read")
                        safe_attachments.append(doc)

                    server = self._connect_and_login_smtp(context)

                    remaining_targets = list(targets)
                    for target in list(targets):
                        msg = MIMEMultipart("mixed")
                        msg["Subject"] = subject
                        msg["From"] = self.email
                        msg["To"] = target
                        msg.attach(MIMEText(body, "plain"))

                        for doc in safe_attachments:
                            with open(doc, "rb") as df:
                                part = MIMEApplication(df.read(), Name=os.path.basename(doc))
                            part["Content-Disposition"] = f'attachment; filename="{os.path.basename(doc)}"'
                            msg.attach(part)

                        try:
                            server.sendmail(self.email, target, msg.as_string())
                            remaining_targets.remove(target)
                            msg_log = f"DISPATCHED: {subject} -> {target}"
                            self.log_event(msg_log)
                            results.append(msg_log)
                            time.sleep(2)
                        except Exception as send_exc:
                            payload["targets"] = remaining_targets
                            with open(filepath, "w", encoding="utf-8") as qf:
                                json.dump(payload, qf, indent=2)
                            raise send_exc
                finally:
                    if server is not None:
                        try:
                            server.quit()
                        except Exception:
                            pass

                if not remaining_targets and os.path.exists(filepath):
                    os.remove(filepath)
            except Exception as e:
                err_log = f"SMTP ERROR processing {filename}: {e}"
                self.log_event(err_log)
                results.append(err_log)

        return results

    def process_inbound_telemetry(self) -> List[str]:
        results: List[str] = []
        if not self.email or not self.password:
            msg = "IMAP TELEMETRY SKIPPED: Credentials not configured in environment (BUD_EMAIL / BUD_SMTP_PASSWORD)."
            self.log_event(msg)
            results.append(msg)
            return results

        mail = None
        selected = False
        try:
            mail = imaplib.IMAP4_SSL(self.imap_server, timeout=20)
            mail.login(self.email, self.password)
            sel_res = mail.select("inbox")
            selected = not (isinstance(sel_res, tuple) and len(sel_res) >= 1 and sel_res[0] != "OK")

            for domain in self.monitored_domains:
                safe_domain = re.sub(r"[^a-zA-Z0-9.\-]", "", str(domain or ""))
                if not safe_domain:
                    continue
                status, messages = mail.search(None, f'(UNSEEN FROM "{safe_domain}")')
                if status == "OK" and messages and messages[0]:
                    for num in messages[0].split():
                        _, msg_data = mail.fetch(num, "(RFC822)")
                        for response_part in msg_data:
                            if not isinstance(response_part, tuple):
                                continue
                            msg = email.message_from_bytes(response_part[1])
                            raw_sender = decode_and_sanitize_email_header(msg.get("From"), max_len=160)
                            raw_subject = decode_and_sanitize_email_header(msg.get("Subject"), max_len=240)
                            body_excerpt = ""
                            try:
                                if msg.is_multipart():
                                    for part in msg.walk():
                                        if part.get_content_type() == "text/plain":
                                            raw_b = part.get_payload(decode=True) or b""
                                            body_excerpt = raw_b.decode(
                                                part.get_content_charset() or "utf-8", errors="ignore"
                                            )[:1000]
                                            break
                                else:
                                    raw_b = msg.get_payload(decode=True) or b""
                                    body_excerpt = raw_b.decode(
                                        msg.get_content_charset() or "utf-8", errors="ignore"
                                    )[:1000]
                            except Exception as parse_err:
                                _COMMS_LOGGER.warning("IMAP MIME body decode warning: %s", parse_err)
                                body_excerpt = ""

                            sender_chk = inspect_and_frame_untrusted_input(
                                raw_sender, source="imap_from", block_on_hijack=False
                            )
                            subj_chk = inspect_and_frame_untrusted_input(
                                raw_subject, source="imap_subject", block_on_hijack=False
                            )
                            body_chk = inspect_and_frame_untrusted_input(
                                body_excerpt, source="imap_body", block_on_hijack=False
                            )

                            clean_sender = decode_and_sanitize_email_header(sender_chk["sanitized_text"], max_len=160)
                            clean_subject = decode_and_sanitize_email_header(subj_chk["sanitized_text"], max_len=240)
                            matched_rules = list(dict.fromkeys(
                                list(sender_chk.get("matched_rules", []))
                                + list(subj_chk.get("matched_rules", []))
                                + list(body_chk.get("matched_rules", []))
                            ))

                            def03_tag = ""
                            if matched_rules:
                                def03_tag = f" [DEF-03 QUARANTINED INJECTION: {','.join(matched_rules)}]"
                                if SQLITE_STATE_STORE is not None:
                                    try:
                                        quarantine_rec = {
                                            "sender": clean_sender,
                                            "subject": clean_subject,
                                            "matched_rules": matched_rules,
                                            "framed_body": str(body_chk.get("framed_payload", ""))[:1200],
                                            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                                        }
                                        SQLITE_STATE_STORE.log_comms_event(
                                            "DEF03_IMAP_QUARANTINE", json.dumps(quarantine_rec, ensure_ascii=False)
                                        )
                                        SQLITE_STATE_STORE.set_runtime_state("comms", "last_quarantine", quarantine_rec)
                                    except Exception as q_err:
                                        _COMMS_LOGGER.warning("Failed persisting DEF-03 IMAP quarantine alert: %s", q_err)

                            inbound_log = f"INBOUND TELEMETRY{def03_tag}: Reply detected from {clean_sender} | Subject: {clean_subject}"
                            self.log_event(inbound_log)
                            results.append(inbound_log)
        except Exception as e:
            err_log = f"IMAP ERROR: {e}"
            self.log_event(err_log)
            results.append(err_log)
        finally:
            if mail is not None:
                if selected:
                    try:
                        mail.close()
                    except Exception:
                        pass
                try:
                    mail.logout()
                except Exception:
                    pass
        return results

    def daemon_loop(self, stop_event: Optional[threading.Event] = None):
        if self._should_stop(stop_event):
            self.log_event("COMMS HALTED: Stop signal active prior to daemon loop startup.")
            return

        self.log_event("SYSTEM ONLINE: Autonomous Master Comms Daemon Initialized.")
        self.process_outbound_queue()
        if self._should_stop(stop_event):
            self.log_event("COMMS HALTED: Stop signal detected; exiting cleanly.")
            return
        self.process_inbound_telemetry()

        if SCHEDULE_AVAILABLE and schedule is not None:
            isolated_scheduler = schedule.Scheduler()
            isolated_scheduler.every(5).minutes.do(self.process_outbound_queue)
            isolated_scheduler.every(15).minutes.do(self.process_inbound_telemetry)

            while not self._should_stop(stop_event):
                isolated_scheduler.run_pending()
                if stop_event is not None:
                    stop_event.wait(0.5)
                else:
                    time.sleep(0.5)
        else:
            last_outbound = time.time()
            last_inbound = time.time()
            while not self._should_stop(stop_event):
                now = time.time()
                if now - last_outbound >= 300:
                    self.process_outbound_queue()
                    last_outbound = now
                if self._should_stop(stop_event):
                    break
                if now - last_inbound >= 900:
                    self.process_inbound_telemetry()
                    last_inbound = now
                if stop_event is not None:
                    stop_event.wait(0.5)
                else:
                    time.sleep(0.5)

        self.log_event("COMMS HALTED: Stop signal acknowledged; exiting daemon loop.")


def log_event(event_string: str):
    AutonomousCommsDaemon().log_event(event_string)


def process_outbound_queue():
    return AutonomousCommsDaemon().process_outbound_queue()


def process_inbound_telemetry():
    return AutonomousCommsDaemon().process_inbound_telemetry()


def daemon_loop():
    AutonomousCommsDaemon().daemon_loop()


if __name__ == "__main__":
    daemon_loop()
