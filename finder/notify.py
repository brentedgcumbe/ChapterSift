"""One isolated Apprise delivery or configuration check. No external configs."""

import logging
import sys

from .alerts import MESSAGES, SCHEMES, AlertSettings


def run(cfg, event):
    import apprise
    from apprise.plugins.email import NotifyEmail

    asset = apprise.AppriseAsset(
        app_id="ChapterSift",
        app_desc="ChapterSift",
        secure_logging=True,
        allow_templates=False,
        service_timeout=7,
        image_path_mask=False,
        async_mode=False,
        storage_mode="memory",
    )
    if cfg.mode == "url" and cfg.url.partition("://")[0] in SCHEMES:
        service = apprise.Apprise.instantiate(cfg.url, asset=asset)
    elif cfg.mode == "smtp":
        service = NotifyEmail(
            host=cfg.sender.rsplit("@", 1)[1],
            smtp_host=cfg.host,
            user=cfg.username or None,
            password=cfg.password or None,
            from_addr=cfg.sender,
            targets=[cfg.recipient],
            secure=cfg.security != "insecure",
            secure_mode=cfg.security,
            port=cfg.port,
            verify_certificate=True,
            asset=asset,
        )
    else:
        return False
    if service is None or not service.verify_certificate:
        return False
    # Do not forward destination credentials or messages to a redirect target.
    service.redirects = False
    if isinstance(service, NotifyEmail):
        if service.invalid_targets or not service.targets:
            return False
        if cfg.mode == "url" and service.secure_mode not in {"starttls", "ssl"}:
            return False
        if cfg.mode == "smtp" and (
            [address for _, address in service.targets] != [cfg.recipient]
            or service.from_addr[1] != cfg.sender
        ):
            return False
    app = apprise.Apprise(asset=asset)
    if not app.add(service):
        return False
    if event == "validate":
        return True
    title, body, level = MESSAGES[event]
    return bool(app.notify(title="ChapterSift · " + title, body=body, notify_type=level))


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        settings = AlertSettings.model_validate_json(sys.stdin.buffer.read())
        ok = run(settings, sys.argv[1])
    except Exception:
        ok = False
    sys.exit(0 if ok else 1)
