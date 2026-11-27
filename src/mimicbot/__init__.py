import asyncio
import logging
import sys


def main() -> None:
    """Entry point of the `mimicbot` script: run the Telegram bot."""
    from mimicbot.bot import app
    from mimicbot.config import ConfigError

    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(app.run())
    except ConfigError as exc:
        sys.exit(f"mimicbot: {exc}")
    except KeyboardInterrupt:
        pass
