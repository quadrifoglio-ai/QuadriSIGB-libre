"""
SIP2 TCP Server — asyncio, handles all 16 SIP2 commands.
Listens on plain TCP (SIP2_PORT, default 6001).
TLS is provided by the stunnel sidecar on port 1995.
"""
from __future__ import annotations
import asyncio
import logging
import os
import sys

from db import wait_for_db, get_conn, init_schema
from protocol import parse_message, add_seq_ck
from handlers import dispatch

HOST = os.getenv("SIP2_HOST", "0.0.0.0")
PORT = int(os.getenv("SIP2_PORT", "6001"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    addr = writer.get_extra_info("peername")
    logging.info(f"SIP2 connect from {addr}")

    session: dict = {
        "authenticated": False,
        "terminal_location": "",
        "addr": str(addr),
    }
    last_response = ""

    try:
        while True:
            try:
                data = await asyncio.wait_for(reader.readuntil(b"\r"), timeout=600)
            except asyncio.TimeoutError:
                logging.info(f"Timeout — closing {addr}")
                break
            if not data:
                break

            raw = data.decode("utf-8", errors="replace").rstrip("\r\n")
            if not raw:
                continue
            logging.debug(f"← [{addr}] {raw}")

            if raw.startswith("97"):
                # Resend last response
                response = last_response
            else:
                parsed = parse_message(raw)
                seq = parsed.get("seq", 0)
                body = await asyncio.to_thread(dispatch, parsed, session)
                if body:
                    response = add_seq_ck(body, seq)
                    last_response = response
                else:
                    continue

            if response:
                logging.debug(f"→ [{addr}] {response.rstrip()}")
                writer.write(response.encode("utf-8"))
                await writer.drain()

    except asyncio.CancelledError:
        pass
    except ConnectionResetError:
        pass
    except Exception as e:
        logging.error(f"Error from {addr}: {e}", exc_info=True)
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
        logging.info(f"SIP2 disconnect {addr}")


async def main():
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-8s %(message)s",
        stream=sys.stdout,
    )

    logging.info("Waiting for DB...")
    await asyncio.to_thread(wait_for_db)

    conn = await asyncio.to_thread(get_conn)
    await asyncio.to_thread(init_schema, conn)
    conn.close()

    server = await asyncio.start_server(handle_client, HOST, PORT)
    logging.info(f"SIP2 server listening on {HOST}:{PORT}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
