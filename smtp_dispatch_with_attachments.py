import os
import sys
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
import time

from Bud_Genius_Engine.hard_rail_kernel import assert_target_not_protected
from Bud_Genius_Engine.runtime_security_shields import (
    assert_path_not_secret_or_restricted,
    scrub_sensitive_egress,
)


def _assert_safe_attachment(path: str) -> None:
    assert_target_not_protected(path)
    assert_path_not_secret_or_restricted(path, mode="read")
    resolved = os.path.realpath(path)
    assert_target_not_protected(resolved)
    assert_path_not_secret_or_restricted(resolved, mode="read")


def provision_smtp_dispatch_with_attachments(payload_dict: dict, target_list: list, dry_run: bool = True) -> dict:
    smtp_server = os.environ.get("BUD_SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.environ.get("BUD_SMTP_PORT", 465))
    sender_email = os.environ.get("BUD_SMTP_USER", os.environ.get("BUD_EMAIL", ""))
    raw_password = os.environ.get("BUD_SMTP_PASSWORD", "")
    sender_password = raw_password.replace(" ", "")
    safe_subject, _ = scrub_sensitive_egress(str(payload_dict.get("subject") or ""))
    safe_body, _ = scrub_sensitive_egress(str(payload_dict.get("body") or ""))
    
    # 1. Resolve and verify attachments (Hard-Rail protected-file & SEC-02 secret screen)
    attachments_to_add = []
    
    # Check explicit attachments list if present
    for path in payload_dict.get("attachments", []):
        if path:
            _assert_safe_attachment(path)
            if os.path.isfile(path) and path not in attachments_to_add:
                attachments_to_add.append(path)
            
    # Check legacy keys
    for key in ["doc_path", "image_path", "schematic_path"]:
        path = payload_dict.get(key)
        if path:
            _assert_safe_attachment(path)
            if os.path.isfile(path) and path not in attachments_to_add:
                attachments_to_add.append(path)
            
    if not attachments_to_add:
        return {
            "status": "ABORTED_NO_ATTACHMENTS",
            "error": "No valid attachments resolved for payload. Transmission halted."
        }

    execution_log = []

    if dry_run:
        for target in target_list:
            file_names = [os.path.basename(p) for p in attachments_to_add]
            execution_log.append(f"DRY-RUN: Validated payload with attachments {file_names} for {target} (Subject: '{safe_subject}')")
        return {"status": "SIMULATED", "log": execution_log}

    if not sender_email or not sender_password:
        return {"status": "SKIPPED_NO_CREDENTIALS", "log": ["Credentials not configured in environment (BUD_SMTP_USER / BUD_SMTP_PASSWORD)."]}

    context = ssl.create_default_context()
    server = None

    try:
        try:
            server = smtplib.SMTP_SSL(smtp_server, smtp_port, context=context, timeout=20)
            server.login(sender_email, sender_password)
        except (ConnectionResetError, smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected, OSError):
            server = smtplib.SMTP(smtp_server, 587, timeout=20)
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(sender_email, sender_password)
            
        for target in target_list:
            message = MIMEMultipart("mixed")
            message["Subject"] = safe_subject
            message["From"] = sender_email
            message["To"] = target
            
            message.attach(MIMEText(safe_body, "plain"))
            
            for file_path in attachments_to_add:
                with open(file_path, "rb") as f:
                    part = MIMEApplication(f.read(), Name=os.path.basename(file_path))
                part['Content-Disposition'] = f'attachment; filename="{os.path.basename(file_path)}"'
                message.attach(part)
            
            server.sendmail(sender_email, target, message.as_string())
            file_names = [os.path.basename(p) for p in attachments_to_add]
            execution_log.append(f"SUCCESS: Full IP payload transmitted to {target} (Attached: {', '.join(file_names)})")
            time.sleep(2) 
            
        return {"status": "TRANSMITTED", "log": execution_log}
        
    except Exception as e:
        return {"status": "FAILED", "log": [str(e)]}
    finally:
        if server:
            try:
                server.quit()
            except Exception:
                pass

# -------------------------------------------------------------------------
# Compliant Target & Attachment Loader (No Hardcoded Corporate Target Lists)
# -------------------------------------------------------------------------

def _resolve_cli_list(flag: str, env_var: str) -> list:
    for idx, arg in enumerate(sys.argv[1:], 1):
        if arg == flag and idx < len(sys.argv) - 1:
            return [x.strip() for x in sys.argv[idx + 1].split(",") if x.strip()]
    raw = os.environ.get(env_var, "").strip()
    return [x.strip() for x in raw.split(",") if x.strip()] if raw else []


def main():
    # DEF-02 Tier 2 confirmation gate: default to dry-run unless both --live and --confirm are passed
    live_authorized = ("--live" in sys.argv) and ("--confirm" in sys.argv)
    dry_run = not live_authorized
    targets = [t for t in _resolve_cli_list("--targets", "BUD_SMTP_TARGETS") if "@" in t]
    attachments = _resolve_cli_list("--attachments", "BUD_SMTP_ATTACHMENTS")
    if not targets:
        print("[SYSTEM] SKIPPED_NO_TARGETS: Supply recipients via --targets or BUD_SMTP_TARGETS env variable.")
        return
    payload = {
        "subject": os.environ.get("BUD_SMTP_SUBJECT", "Bud_Genius 2.0 Verified Attachment Dispatch"),
        "body": os.environ.get("BUD_SMTP_BODY", "Authorized attachment transmission staged via Bud_Genius 2.0 Hard-Rail."),
        "attachments": attachments,
    }
    mode_str = "DRY-RUN SIMULATION (pass --live --confirm for Tier 2 physical dispatch)" if dry_run else "PHYSICAL DISPATCH WITH VERIFIED ATTACHMENTS (TIER 2 CONFIRMED)"
    print(f"[SYSTEM] Executing {mode_str} via bot framework...")
    result = provision_smtp_dispatch_with_attachments(payload, targets, dry_run=dry_run)
    print(f"Dispatch Result: {result}")


if __name__ == "__main__":
    main()