import os
import sys
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import time

from Bud_Genius_Engine.runtime_security_shields import scrub_sensitive_egress

def provision_smtp_dispatch(payload_dict: dict, target_list: list, dry_run: bool = True) -> dict:
    """
    Executes automated SMTP transmissions for the bot framework.
    Uses Google App Password with dual SSL (465) / STARTTLS (587) fallback.
    """
    smtp_server = os.environ.get("BUD_SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.environ.get("BUD_SMTP_PORT", 465))
    sender_email = os.environ.get("BUD_SMTP_USER", os.environ.get("BUD_EMAIL", ""))
    raw_password = os.environ.get("BUD_SMTP_PASSWORD", "")
    sender_password = raw_password.replace(" ", "")
    safe_subject, _ = scrub_sensitive_egress(str(payload_dict.get("subject") or ""))
    safe_body, _ = scrub_sensitive_egress(str(payload_dict.get("body") or ""))
    
    execution_log = []

    if dry_run:
        for target in target_list:
            execution_log.append(f"DRY-RUN (SIMULATED): Would transmit to {target} with Subject: '{safe_subject}'")
        return {"status": "SIMULATED", "log": execution_log}

    if not sender_email or not sender_password:
        return {"status": "SKIPPED_NO_CREDENTIALS", "log": ["Credentials not configured in environment (BUD_SMTP_USER / BUD_SMTP_PASSWORD)."]}

    context = ssl.create_default_context()
    server = None

    try:
        # Attempt connection via SSL (port 465) first, with fallback to STARTTLS (port 587)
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
            message = MIMEMultipart("alternative")
            message["Subject"] = safe_subject
            message["From"] = sender_email
            message["To"] = target
            
            text_body = MIMEText(safe_body, "plain")
            message.attach(text_body)
            
            server.sendmail(sender_email, target, message.as_string())
            execution_log.append(f"SUCCESS: Transmitted to {target}")
            time.sleep(2) 
            
        return {"status": "TRANSMITTED", "log": execution_log}
        
    except Exception as e:
        return {"status": "FAILED", "log": [str(e)]}
    finally:
        if server is not None:
            try:
                server.quit()
            except Exception:
                pass

# -------------------------------------------------------------------------
# Compliant Target Loader (No Hardcoded Third-Party Recipient Lists)
# -------------------------------------------------------------------------

def _resolve_targets_from_cli_or_env() -> list:
    for idx, arg in enumerate(sys.argv[1:], 1):
        if arg == "--targets" and idx < len(sys.argv) - 1:
            return [t.strip() for t in sys.argv[idx + 1].split(",") if t.strip() and "@" in t]
    env_targets = os.environ.get("BUD_SMTP_TARGETS", "").strip()
    if env_targets:
        return [t.strip() for t in env_targets.split(",") if t.strip() and "@" in t]
    return []


def main():
    # DEF-02 Tier 2 confirmation gate: default to dry-run unless both --live and --confirm are passed
    live_authorized = ("--live" in sys.argv) and ("--confirm" in sys.argv)
    dry_run = not live_authorized
    targets = _resolve_targets_from_cli_or_env()
    if not targets:
        print("[SYSTEM] SKIPPED_NO_TARGETS: Supply recipients via --targets or BUD_SMTP_TARGETS env variable.")
        return
    payload = {
        "subject": os.environ.get("BUD_SMTP_SUBJECT", "Bud_Genius 2.0 Verified Dispatch"),
        "body": os.environ.get("BUD_SMTP_BODY", "Authorized transmission staged via Bud_Genius 2.0 Hard-Rail."),
    }
    mode_str = "DRY-RUN SIMULATION (pass --live --confirm for Tier 2 physical dispatch)" if dry_run else "PHYSICAL LIVE DISPATCH (TIER 2 CONFIRMED)"
    print(f"[SYSTEM] Executing {mode_str} via bot framework...")
    result = provision_smtp_dispatch(payload, targets, dry_run=dry_run)
    print(f"Dispatch Result: {result}")


if __name__ == "__main__":
    main()